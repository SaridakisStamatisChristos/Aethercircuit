"""Shared orthogonal schematic geometry. Geometry never changes electrical nets."""
from bisect import bisect_left,bisect_right
from collections import defaultdict
from functools import lru_cache
import heapq
import json
from .components import ports,Port,STATEFUL
from .model import canonical,indexed
from .compiler import strongly_connected

CLEARANCE=10
STUB=22
GRID_CAP=180000
SEARCH_CAP=24000

def _ports(inst,modules):
    return ports(inst["kind"],inst["params"]) if inst["kind"]!="module" else {
        p["id"]:Port(p["direction"],p["width"]) for p in modules[inst["params"]["module"]]}

def _dimensions(inst,spec):
    ins=[k for k,p in spec.items() if p.direction!="out"]
    outs=[k for k,p in spec.items() if p.direction=="out"]
    a=max((len(k)+len(str(spec[k].width))+2 for k in ins),default=0)
    b=max((len(k)+len(str(spec[k].width))+2 for k in outs),default=0)
    return max(164,7*(a+b)+48,8*len(inst["id"])+24),max(88,42+24*max(len(ins),len(outs)))

def _rotate(x,y,w,h,rotation):
    return ((x,y) if rotation==0 else (h-y,x) if rotation==90 else (w-x,h-y) if rotation==180 else (y,w-x))

def _direction(side,rotation):
    dx=1 if side else -1
    return ((dx,0) if rotation==0 else (0,dx) if rotation==90 else (-dx,0) if rotation==180 else (0,-dx))

def _layout(m,layout,modules):
    boxes={};pins=[];positions=layout.get("positions",{});rotations=layout.get("rotation",{})
    for i,inst in enumerate(sorted(m["instances"],key=lambda x:x["id"])):
        iid=inst["id"];x,y=positions.get(iid,[(i%5)*260,(i//5)*190])
        spec=_ports(inst,modules);w,h=_dimensions(inst,spec);rot=rotations.get(iid,0)
        bw,bh=(h,w) if rot in (90,270) else (w,h)
        boxes[iid]=[x,y,bw,bh]
        for side,group in ((0,[(k,v) for k,v in spec.items() if v.direction!="out"]),(1,[(k,v) for k,v in spec.items() if v.direction=="out"])):
            for j,(k,p) in enumerate(group):
                ax,ay=_rotate(w*side,42+24*j,w,h,rot)
                dx,dy=_direction(side,rot)
                pins.append({"instance":iid,"pin":k,"x":x+ax,"y":y+ay,"width":p.width,"direction":p.direction,"dx":dx,"dy":dy})
    left=min((b[0] for b in boxes.values()),default=0)-85
    right=max((b[0]+b[2] for b in boxes.values()),default=200)+85
    top=min((b[1] for b in boxes.values()),default=0)
    counts={True:0,False:0}
    for p in sorted(m["ports"],key=lambda p:p["id"]):
        source=p["direction"] in ("in","inout");j=counts[source];counts[source]+=1
        pins.append({"instance":"@","pin":p["id"],"x":left if source else right,"y":top+42+32*j,"width":p["width"],
                     "direction":"out" if source else "in","dx":1 if source else -1,"dy":0})
    return boxes,pins

def _overlap(a,b):
    return a[0]<b[0]+b[2] and b[0]<a[0]+a[2] and a[1]<b[1]+b[3] and b[1]<a[1]+a[3]

def _edge(a,b):
    return (a,b) if a<b else (b,a)

def _segments(edges):
    """Merge collinear elementary edges only through degree-two vertices."""
    graph=defaultdict(set)
    for a,b in edges:graph[a].add(b);graph[b].add(a)
    def split(v):
        ns=sorted(graph[v])
        return len(ns)!=2 or (ns[0][0]!=ns[1][0] and ns[0][1]!=ns[1][1])
    unused=set(edges);result=[]
    for a in sorted(v for v in graph if split(v)):
        for b in sorted(graph[a]):
            if _edge(a,b) not in unused:continue
            unused.remove(_edge(a,b));prev,cur=a,b
            while not split(cur):
                nxt=next(iter(graph[cur]-{prev}))
                e=_edge(cur,nxt)
                if e not in unused:break
                unused.remove(e);prev,cur=cur,nxt
            if a!=cur:result.append([list(a),list(cur)])
    result.extend([[list(a),list(b)] for a,b in sorted(unused)])
    return result,[list(v) for v in sorted(graph) if len(graph[v])>=3]

class Router:
    def __init__(self,boxes,pins,manual):
        self.boxes=boxes;self.occupied=set();self.reserved=set()
        obstacles=[(x-CLEARANCE,y-CLEARANCE,x+w+CLEARANCE,y+h+CLEARANCE) for x,y,w,h in boxes.values()]
        points=[(p["x"],p["y"]) for p in pins]+[(p["x"]+STUB*p["dx"],p["y"]+STUB*p["dy"]) for p in pins]
        points.extend(tuple(pt) for path in manual.values() for pt in path)
        xs={x for x,y in points};ys={y for x,y in points}
        for l,t,r,b in obstacles:xs.update((l,r));ys.update((t,b))
        if not xs:xs={0,100}
        if not ys:ys={0,100}
        # Extra escape lanes for dense or feedback-heavy schematics.
        lo,hi=min(xs),max(xs);xs.update(lo-i*22 for i in range(1,9));xs.update(hi+i*22 for i in range(1,9))
        lo,hi=min(ys),max(ys);ys.update(lo-i*22 for i in range(1,9));ys.update(hi+i*22 for i in range(1,9))
        # Supply interior channels for small, densely connected schematics.
        # Large layouts keep the original bounded compressed-grid budget.
        if len(boxes)<=100:
            for coords in (xs,ys):
                base=sorted(coords)
                for a,b in zip(base,base[1:]):
                    if b-a>=18:coords.update((a+(b-a)//3,a+2*(b-a)//3))
        self.x=sorted(xs);self.y=sorted(ys);self.xi={v:i for i,v in enumerate(self.x)};self.yi={v:i for i,v in enumerate(self.y)}
        self.bounded=len(xs)*len(ys)<=GRID_CAP
        self.blocked=set()
        if self.bounded:
            for l,t,r,b in obstacles:
                x0=bisect_left(self.x,l);x1=bisect_left(self.x,r)
                y0=bisect_left(self.y,t);y1=bisect_left(self.y,b)
                for yi in range(y0+1,y1):
                    for xi in range(x0,x1):
                        self.blocked.add(_edge((self.x[xi],self.y[yi]),(self.x[xi+1],self.y[yi])))
                for xi in range(x0+1,x1):
                    for yi in range(y0,y1):
                        self.blocked.add(_edge((self.x[xi],self.y[yi]),(self.x[xi],self.y[yi+1])))

    def elementary(self,a,b):
        if a==b:return []
        if not self.bounded:return [_edge(a,b)]
        if a[0]==b[0]:
            coords=[(a[0],y) for y in self.y[bisect_left(self.y,min(a[1],b[1])):bisect_right(self.y,max(a[1],b[1]))]]
        elif a[1]==b[1]:
            coords=[(x,a[1]) for x in self.x[bisect_left(self.x,min(a[0],b[0])):bisect_right(self.x,max(a[0],b[0]))]]
        else:raise ValueError("nonorthogonal segment")
        if coords and coords[0]!=a:coords.reverse()
        return [_edge(p,q) for p,q in zip(coords,coords[1:])]

    def orthogonal(self,a,b):
        # Both endpoints lie on the compressed coordinate grid.
        elbow=(b[0],a[1])
        return self.elementary(a,elbow)+self.elementary(elbow,b)

    def find(self,start,tree):
        if start in tree:return []
        if not self.bounded:return None
        # A* to a deterministic nearest existing tree vertex. Other tree
        # vertices are also valid terminating points; no optimality claim.
        target=min(tree,key=lambda p:(abs(start[0]-p[0])+abs(start[1]-p[1]),p))
        def heuristic(p):return abs(p[0]-target[0])+abs(p[1]-target[1])
        first=(start,2);cost={first:0};parent={};queue=[(heuristic(start),0,start,2)]
        expansions=0
        while queue and expansions<SEARCH_CAP:
            _,g,p,d=heapq.heappop(queue);state=(p,d)
            if g!=cost.get(state):continue
            expansions+=1
            if p in tree:
                path=[]
                while state!=first:
                    prev=parent[state];path.append(_edge(prev[0],state[0]));state=prev
                return path
            xi=self.xi[p[0]];yi=self.yi[p[1]]
            neighbors=[]
            if xi:neighbors.append(((self.x[xi-1],p[1]),0))
            if xi+1<len(self.x):neighbors.append(((self.x[xi+1],p[1]),0))
            if yi:neighbors.append(((p[0],self.y[yi-1]),1))
            if yi+1<len(self.y):neighbors.append(((p[0],self.y[yi+1]),1))
            for q,nd in neighbors:
                edge=_edge(p,q)
                if edge in self.blocked or edge in self.occupied or edge in self.reserved:continue
                ng=g+abs(p[0]-q[0])+abs(p[1]-q[1])+(14 if d!=2 and d!=nd else 0)
                ns=(q,nd)
                if ng<cost.get(ns,float("inf")):
                    cost[ns]=ng;parent[ns]=state;heapq.heappush(queue,(ng+heuristic(q),ng,q,nd))
        return None

    def reserve_pins(self,pins):
        for p in pins:
            a=(p["x"],p["y"]);b=(a[0]+STUB*p["dx"],a[1]+STUB*p["dy"])
            self.reserved.update(self.elementary(a,b))

    def route(self,pins,waypoints):
        ordered=sorted(pins,key=lambda p:(p["direction"]!="out",p["instance"],p["pin"]))
        if not ordered:return [],[],[]
        # Other nets cannot take a later pin escape lane. Current-net stubs
        # are available at their own endpoint and reserved when committed.
        edges=set();tree=set();diagnostics=[]
        def point(p):return (p["x"],p["y"])
        def stub(p):return (p["x"]+STUB*p["dx"],p["y"]+STUB*p["dy"])
        root=stub(ordered[0]);tree.add(root)
        # Pin stubs cross only their own box clearance; reserve distinct net edges.
        for p in ordered:
            for edge in self.elementary(point(p),stub(p)):
                if edge in self.occupied:diagnostics.append("SHARED_PIN_STUB")
                edges.add(edge)
        cur=root
        for waypoint in waypoints:
            path=self.orthogonal(cur,tuple(waypoint))
            if any(e in self.blocked or e in self.occupied for e in path):diagnostics.append("MANUAL_ROUTE_COLLISION")
            for edge in path:edges.add(edge);tree.update(edge)
            cur=tuple(waypoint);tree.add(cur)
        for p in ordered[1:]:
            a=stub(p);path=self.find(a,tree)
            if path is None:
                target=min(tree,key=lambda q:(abs(a[0]-q[0])+abs(a[1]-q[1]),q))
                path=self.orthogonal(a,target);diagnostics.append("ROUTE_SEARCH_LIMIT_OR_COLLISION")
            for edge in path:edges.add(edge);tree.update(edge)
            tree.add(a)
        self.occupied.update(edges)
        segments,junctions=_segments(edges)
        return segments,junctions,sorted(set(diagnostics))

def _label(segments,boxes,previous,text):
    # World-space approximate text box. Skip impossible labels with a diagnostic.
    size=max(32,6*len(text))
    candidates=sorted(segments,key=lambda e:(e[0][1]!=e[1][1],-abs(e[0][0]-e[1][0])-abs(e[0][1]-e[1][1]),e))
    for a,b in candidates:
        if a[1]!=b[1] or abs(a[0]-b[0])<size:continue
        x=min(a[0],b[0])+4;y=a[1]-16;rect=[x,y,size,14]
        if not any(_overlap(rect,q) for q in (*boxes.values(),*previous)):
            previous.append(rect);return [x,y]
    return None

@lru_cache(maxsize=24)
def _geometry(serialized):
    data=json.loads(serialized);m=data["module"];layout=data["layout"];modules=data["ports"]
    if len(m["instances"])>1000 or len(m["nets"])>4000:raise ValueError("schematic viewport cap; split into smaller modules")
    boxes,pins=_layout(m,layout,modules);manual=layout.get("routes",{})
    if len(pins)>12000:raise ValueError("schematic pin cap")
    lookup={(p["instance"],p["pin"]):p for p in pins}
    router=Router(boxes,pins,manual)
    router.reserve_pins(pins)
    diagnostics=[]
    ordered=sorted(boxes)
    # Bounded overlap diagnostic for large graphs.
    active=[]
    for k in sorted(ordered,key=lambda k:(boxes[k][0],k)):
        b=boxes[k];active=[j for j in active if boxes[j][0]+boxes[j][2]>b[0]]
        for j in active:
            if _overlap(b,boxes[j]):
                diagnostics.append({"code":"COMPONENT_OVERLAP","objects":[j,k]})
                if len(diagnostics)>=200:break
        if len(diagnostics)>=200:break
        active.append(k)
    routes={};labels=[]
    for n in sorted(m["nets"],key=lambda n:(-len(n["endpoints"]),n["id"])):
        pts=[lookup[tuple(e)] for e in n["endpoints"] if tuple(e) in lookup]
        for i,pin in n["endpoints"]:
            p=lookup.get((i,pin))
            if p is None:diagnostics.append({"code":"UNKNOWN_ENDPOINT","objects":[n["id"],i,pin]})
            elif p["width"]!=n["width"]:diagnostics.append({"code":"WIDTH_MISMATCH","objects":[n["id"],i,pin]})
        segments,junctions,warnings=router.route(pts,manual.get(n["id"],[]))
        label=_label(segments,boxes,labels,n["id"]+" "+("0"*min(n["width"],16))) if segments else None
        routes[n["id"]]={"segments":segments,"junctions":junctions,"label":label,"warnings":warnings}
        diagnostics.extend({"code":w,"objects":[n["id"]]} for w in warnings)
    symbols={i["id"]:symbol_geometry(i,boxes[i["id"]],layout.get("rotation",{}).get(i["id"],0)) for i in m["instances"]}
    return {"boxes":boxes,"pins":pins,"routes":routes,"symbols":symbols,"diagnostics":diagnostics[:500]}

def geometry(project,module):
    m=indexed(project["modules"])[module]
    data={"module":m,"layout":project["layout"].get(module,{}),"ports":{x["id"]:x["ports"] for x in project["modules"]}}
    return _geometry(canonical(data))

def pin_layout(project,module):
    m=indexed(project["modules"])[module]
    boxes,pins=_layout(m,project["layout"].get(module,{}),{x["id"]:x["ports"] for x in project["modules"]})
    instances=indexed(m["instances"])
    return {i:(*b,instances[i]) for i,b in boxes.items()},{(p["instance"],p["pin"]):(p["x"],p["y"],p["width"],int(p["direction"]=="out")) for p in pins}

def auto_layout(project,module):
    """Layer dependencies; treat storage outputs as source boundaries."""
    m=indexed(project["modules"])[module];instances=indexed(m["instances"])
    if len(instances)>500:raise ValueError("automatic layout limited to 500 components")
    modules={x["id"]:x["ports"] for x in project["modules"]}
    specs={k:_ports(v,modules) for k,v in instances.items()}
    graph={k:set() for k in instances}
    for n in m["nets"]:
        drivers=[i for i,p in n["endpoints"] if i in specs and p in specs[i] and specs[i][p].direction=="out"]
        readers=[i for i,p in n["endpoints"] if i in specs and p in specs[i] and specs[i][p].direction!="out" and instances[i]["kind"] not in STATEFUL]
        for d in drivers:graph[d].update(x for x in readers if x!=d)
    groups=list(strongly_connected(graph));members={x for g in groups for x in g}
    groups.extend((x,) for x in sorted(graph) if x not in members)
    owner={x:g[0] for g in groups for x in g};dag={g[0]:set() for g in groups}
    for x,ys in graph.items():dag[owner[x]].update(owner[y] for y in ys if owner[y]!=owner[x])
    indegree={x:0 for x in dag}
    for ys in dag.values():
        for y in ys:indegree[y]+=1
    queue=[x for x in dag if indegree[x]==0];heapq.heapify(queue);layer={x:0 for x in dag}
    while queue:
        x=heapq.heappop(queue)
        for y in sorted(dag[x]):
            layer[y]=max(layer[y],layer[x]+1);indegree[y]-=1
            if indegree[y]==0:heapq.heappush(queue,y)
    columns=defaultdict(list)
    for g in groups:columns[layer[g[0]]].extend(g)
    positions={};x=40;rotations=project["layout"].get(module,{}).get("rotation",{})
    for col in sorted(columns):
        y=40;maxw=0
        for k in sorted(columns[col]):
            w,h=_dimensions(instances[k],specs[k])
            if rotations.get(k,0) in (90,270):w,h=h,w
            positions[k]=[x,y];y+=h+70;maxw=max(maxw,w)
        x+=maxw+125
    return positions

def instance_paths(project,module,limit=1000):
    """Bounded qualified hierarchy contexts; safe even while editing an invalid graph."""
    mods=indexed(project["modules"]);top=project["top_module"];result=[]
    stack=[(top,top,())];visited=0
    while stack:
        mid,path,ancestry=stack.pop()
        visited+=1
        if visited>10000 or len(result)>=limit:break
        if mid in ancestry or mid not in mods:continue
        if mid==module:result.append(path)
        for i in reversed(sorted(mods[mid]["instances"],key=lambda i:i["id"])):
            if i["kind"]=="module":stack.append((i["params"]["module"],path+"/"+i["id"],(*ancestry,mid)))
    return sorted(result)


def symbol_geometry(inst,box,rotation=0):
    """Recognizable gate glyphs inside the labelled component envelope.
    Symbols are annotations; ports and connectivity are never inferred from them.
    """
    k=inst["kind"];x,y,bw,bh=box
    w,h=(bh,bw) if rotation in (90,270) else (bw,bh)
    # Keep header and pin labels clear; compact central glyph.
    sx=min(44,w*.27);sy=min(30,h*.32)
    ox=w/2-sx/2;oy=max(40,h/2-sy/2+8)
    if oy+sy>h-5:oy=h-sy-5
    paths=[]
    bubbles=[]
    if k in ("and","nand"):
        paths=[[(0,0),(.48,0),(.72,.07),(.90,.23),(1,.5),(.90,.77),(.72,.93),(.48,1),(0,1),(0,0)]]
    elif k in ("or","nor","xor","xnor"):
        paths=[[(0,0),(.38,.04),(.70,.17),(1,.5),(.70,.83),(.38,.96),(0,1),(.24,.75),(.33,.5),(.24,.25),(0,0)]]
        if k in ("xor","xnor"):paths.append([(-.15,0),(.09,.25),(.18,.5),(.09,.75),(-.15,1)])
    elif k in ("not","buf","tri"):paths=[[(0,0),(1,.5),(0,1),(0,0)]]
    elif k=="mux":paths=[[(0,0),(1,.25),(1,.75),(0,1),(0,0)],[(.5,1.15),(.5,.875)]]
    elif k=="clock":paths=[[(0,.8),(.22,.8),(.22,.2),(.55,.2),(.55,.8),(.8,.8),(.8,.2),(1,.2)]]
    elif k=="switch":
        paths=[[(0,.7),(.22,.7)],[(.22,.7),(.75,.2)],[(.78,.7),(1,.7)]]
        bubbles=[(.22,.7),(.78,.7)]
    elif k in ("register","dff","counter","latch"):paths=[[(0,0),(1,0),(1,1),(0,1),(0,0)],[(0,.65),(.2,.8),(0,.95)]]
    elif k in ("ram","rom"):paths=[[(0,0),(1,0),(1,1),(0,1),(0,0)],[(0,.33),(1,.33)],[(0,.66),(1,.66)],[(.5,0),(.5,1)]]
    elif k in ("led","probe"):paths=[[(.1,.5),(.5,0),(.9,.5),(.5,1),(.1,.5)]]
    elif k in ("alu","add","sub","increment","half_adder","full_adder"):paths=[[(0,0),(.35,.25),(0,.5),(.35,.75),(0,1),(1,.75),(1,.25),(0,0)]]
    else:paths=[[(0,.15),(1,.15),(1,.85),(0,.85),(0,.15)],[(0,.5),(1,.5)]]
    if k in ("nand","nor","xnor","not"):bubbles.append((1.08,.5))
    def point(a,b):
        u,v=_rotate(ox+a*sx,oy+b*sy,w,h,rotation)
        return [round(x+u,2),round(y+v,2)]
    return {"paths":[[point(*q) for q in path] for path in paths],
            "rings":[[*point(a,b),3] for a,b in bubbles]}
