"""Shared deterministic vector scene with SVG/Pillow backends."""
from dataclasses import dataclass
from html import escape
import math
from .components import ports,Port
from .model import indexed

THEMES={
    "dark":("#101820","#1B2A38","#E6F0F6","#39D6BA","#6995CC","#FFBC62","#C7A1FF"),
    "light":("#F2F5F7","#FFFFFF","#183347","#007E72","#34649C","#965100","#7246A5"),
    "textbook":("#FFFFFF","#FFFFFF","#161616","#101010","#656565","#101010","#656565"),
    "cinematic":("#0B101B","#15253B","#E3F3FF","#64FFD8","#6686B5","#FFC36B","#C6A7FF"),
}

@dataclass
class Scene:
    width:int
    height:int
    background:str
    items:list
    def line(self,x,y,x2,y2,stroke,width=2,dash=False):
        self.items.append(("line",x,y,x2,y2,stroke,width,dash))
    def rect(self,x,y,w,h,fill,stroke,width=1):
        self.items.append(("rect",x,y,w,h,fill,stroke,width))
    def text(self,x,y,text,fill,size=14):
        self.items.append(("text",x,y,str(text),fill,size))
    def circle(self,x,y,r,fill):
        self.items.append(("circle",x,y,r,fill))

def pin_layout(project,module):
    m=indexed(project["modules"])[module]
    layout=project["layout"].get(module,{}).get("positions",{})
    mods=indexed(project["modules"])
    boxes={}; anchors={}
    for i,inst in enumerate(sorted(m["instances"],key=lambda x:x["id"])):
        iid=inst["id"]; x,y=layout.get(iid,[(i%5)*220,(i//5)*160])
        ps=ports(inst["kind"],inst["params"]) if inst["kind"]!="module" else {p["id"]:Port(p["direction"],p["width"]) for p in mods[inst["params"]["module"]]["ports"]}
        ins=[(p,v) for p,v in ps.items() if v.direction!="out"]
        outs=[(p,v) for p,v in ps.items() if v.direction=="out"]
        h=max(78,36+24*max(len(ins),len(outs)))
        w=max(144,8*max([len(iid),len(inst["kind"])]+[len(p) for p in ps])+54)
        boxes[iid]=(x,y,w,h,inst)
        for side,group in ((0,ins),(1,outs)):
            for j,(p,v) in enumerate(group):
                anchors[(iid,p)]=(x+w*side,y+42+24*j,v.width,side)
    # Boundary pins belong to the module, not to an electrical primitive.
    left=min((b[0] for b in boxes.values()),default=0)-70
    right=max((b[0]+b[2] for b in boxes.values()),default=200)+70
    top=min((b[1] for b in boxes.values()),default=0)
    counts={"in":0,"out":0,"inout":0}
    for p in sorted(m["ports"],key=lambda p:p["id"]):
        direction=p["direction"];j=counts[direction];counts[direction]+=1
        side=1 if direction in ("in","inout") else 0
        anchors[("@",p["id"])]=(left if side else right,top+42+32*j,p["width"],side)
    return boxes,anchors

def scene(project,values=None,module=None,theme="dark",width=1280,height=720,caption="",camera=None):
    if theme not in THEMES:raise ValueError("unknown theme")
    if type(width) is not int or type(height) is not int or not 320<=width<=3840 or not 240<=height<=2160:raise ValueError("invalid render dimensions")
    bg,panel,ink,hi,lo,xcol,zcol=THEMES[theme];values=values or {}
    module=module or project["top_module"]
    m=indexed(project["modules"])[module]
    boxes,anchors=pin_layout(project,module)
    s=Scene(width,height,bg,[])
    s.text(30,24,project["name"][:110],ink,24)
    s.text(30,55,"DIGITAL LAB  /  "+module.upper(),hi,13)
    # Reserve bottom margin for legend/captions. Common coordinates are used for both backends.
    if boxes or anchors:
        x0=min([b[0] for b in boxes.values()]+[a[0] for a in anchors.values()])-45;y0=min([b[1] for b in boxes.values()]+[a[1] for a in anchors.values()])-30
        x1=max([b[0]+b[2] for b in boxes.values()]+[a[0] for a in anchors.values()])+45;y1=max([b[1]+b[3] for b in boxes.values()]+[a[1] for a in anchors.values()])+30
    else:x0=y0=0;x1=y1=100
    scale=min((width-60)/(x1-x0),(height-155)/(y1-y0))
    scale=min(scale,2.0)
    if camera:
        scale*=camera.get("zoom",1);x0+=camera.get("x",0);y0+=camera.get("y",0)
    def xy(x,y):return round(30+(x-x0)*scale,3),round(85+(y-y0)*scale,3)
    def line(a,b,col,w=2,dash=False):
        s.line(*xy(*a),*xy(*b),col,max(1,w*scale),dash)
    def label(x,y,t,col=ink,size=12):s.text(*xy(x,y),t,col,max(7,size*scale))
    # Select a unique module instance path; never display another module's state by suffix.
    modules=indexed(project["modules"]);paths=[]
    def walk(mid,path,depth=0):
        if depth>64:return
        if mid==module:paths.append(path)
        for i in modules[mid]["instances"]:
            if i["kind"]=="module":walk(i["params"]["module"],path+"/"+i["id"],depth+1)
    if values:walk(project["top_module"],project["top_module"])
    prefix=paths[0] if len(paths)==1 else None
    routes=project["layout"].get(module,{}).get("routes",{})
    for n in sorted(m["nets"],key=lambda x:x["id"]):
        value=values.get(prefix+"/"+n["id"],"Z"*n["width"]) if prefix else "Z"*n["width"]
        color=xcol if "X" in value else zcol if "Z" in value else hi if "1" in value else lo
        pts=[anchors[tuple(e)] for e in n["endpoints"] if tuple(e) in anchors]
        if len(pts)<2:continue
        if len(pts)==2 and routes.get(n["id"]):
            points=[pts[0][:2],*routes[n["id"]],pts[1][:2]]
            for a,b in zip(points,points[1:]):line(a,b,color,3 if n["width"]>1 else 2,"X" in value or "Z" in value)
            label(points[1][0]+5,points[1][1]-15,n["id"]+" "+value[:20],color,10)
            continue
        # A trunk is electrical only for this explicit net; crossings never merge.
        trunk=round(sum(p[0]+(20 if p[3] else -20) for p in pts)/len(pts))
        ys=[p[1] for p in pts]
        dash="X" in value or "Z" in value
        line((trunk,min(ys)),(trunk,max(ys)),color,3 if n["width"]>1 else 2,dash)
        for px,py,pw,side in pts:
            line((px,py),(trunk,py),color,3 if pw>1 else 2,dash)
            if len(pts)>2:s.circle(*xy(trunk,py),max(2,3*scale),color)
        label(trunk+5,min(ys)-15,n["id"]+"  "+(value if len(value)<=16 else value[:8]+"…"),color,10)
    for iid,(x,y,w,h,inst) in boxes.items():
        px,py=xy(x,y);s.rect(px,py,w*scale,h*scale,panel,ink,max(1,1.4*scale))
        label(x+9,y+8,iid,ink,15);label(x+9,y+25,inst["kind"].upper(),hi,11)
        for (nid,pin),(ax,ay,pw,side) in anchors.items():
            if nid!=iid:continue
            s.circle(*xy(ax,ay),max(2,3*scale),ink)
            txt=pin+(f"[{pw}]" if pw>1 else "")
            label(ax-len(txt)*6-8 if side else ax+8,ay-8,txt,ink,10)
    for (iid,pin),(ax,ay,pw,side) in anchors.items():
        if iid=="@":
            s.circle(*xy(ax,ay),max(3,5*scale),hi)
            label(ax-12 if side else ax+8,ay-18,pin+" ["+str(pw)+"]",ink,11)
    legend=[("1 HIGH",hi),("0 LOW",lo),("X UNKNOWN",xcol),("Z HIGH-Z",zcol)]
    for j,(t,c) in enumerate(legend):s.text(30+j*(width-60)/4,height-38,t,c,13)
    if caption:s.text(30,height-63,caption[:160],ink,15)
    return s

def svg(scene):
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{scene.width}" height="{scene.height}" viewBox="0 0 {scene.width} {scene.height}">',
         f'<rect width="100%" height="100%" fill="{scene.background}"/>']
    for item in scene.items:
        kind,*v=item
        if kind=="line":
            x,y,x2,y2,col,w,dash=v
            out.append(f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="{w}"'+(' stroke-dasharray="5 4"' if dash else '')+'/>')
        elif kind=="rect":
            x,y,w,h,fill,stroke,sw=v
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
        elif kind=="circle":
            x,y,r,fill=v;out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>')
        elif kind=="text":
            x,y,t,col,size=v
            out.append(f'<text x="{x}" y="{y+size}" fill="{col}" font-family="sans-serif" font-size="{size}">{escape(t)}</text>')
    return "\n".join(out)+"\n</svg>\n"

def raster(scene):
    from PIL import Image,ImageDraw,ImageFont
    im=Image.new("RGB",(scene.width,scene.height),scene.background);d=ImageDraw.Draw(im)
    fonts={}
    for item in scene.items:
        kind,*v=item
        if kind=="line":
            x,y,x2,y2,col,w,dash=v;w=max(1,round(w))
            if dash:
                length=math.hypot(x2-x,y2-y)
                if length:
                    for k in range(0,math.ceil(length),9):
                        a=k/length;b=min(k+5,length)/length
                        d.line((x+(x2-x)*a,y+(y2-y)*a,x+(x2-x)*b,y+(y2-y)*b),fill=col,width=w)
            else:d.line((x,y,x2,y2),fill=col,width=w)
        elif kind=="rect":
            x,y,w,h,fill,stroke,sw=v;d.rounded_rectangle((x,y,x+w,y+h),radius=5,fill=fill,outline=stroke,width=max(1,round(sw)))
        elif kind=="circle":
            x,y,r,fill=v;d.ellipse((x-r,y-r,x+r,y+r),fill=fill)
        elif kind=="text":
            x,y,t,col,size=v;size=max(7,round(size))
            if size not in fonts:fonts[size]=ImageFont.load_default(size=size)
            d.text((x,y),t,fill=col,font=fonts[size])
    return im

def waveform(sim,signals=None,width=1280,height=720,theme="dark",start=0,end=None):
    bg,panel,ink,hi,lo,xcol,zcol=THEMES[theme]
    end=sim.tick if end is None else end
    if type(start) is not int or type(end) is not int or not 0<=start<=end<=sim.tick:raise ValueError("invalid trace window")
    signals=signals or sorted(sim.design.aliases)[:12]
    if len(signals)>32:raise ValueError("maximum 32 displayed traces")
    s=Scene(width,height,bg,[]);s.text(25,20,"WAVEFORM  /  "+sim.design.config.get("tick_unit","ns"),ink,22)
    x0=240;x1=width-35;row=(height-110)/max(1,len(signals))
    def xp(t):return x0+(x1-x0)*(t-start)/max(1,end-start)
    for k in range(6):
        t=start+(end-start)*k//5;x=xp(t);s.line(x,60,x,height-35,panel);s.text(x,42,str(t),ink,11)
    for j,signal in enumerate(signals):
        y=75+j*row;s.text(20,y,signal[-30:],ink,12)
        base,bit=(signal.rsplit("[",1)[0],int(signal.rsplit("[",1)[1][:-1])) if signal.endswith("]") else (signal,None)
        net=sim.design.aliases[base]
        if bit is not None and not 0<=bit<sim.design.widths[net]:raise ValueError("bit outside signal")
        select=lambda v:v if bit is None else v[-1-bit]
        v=select(sim.value_at(base,start));last=start
        def segment(t1,t2,val):
            col=xcol if "X" in val else zcol if "Z" in val else hi if "1" in val else lo
            yy=y+5 if val=="1" else y+row*.65 if val=="0" else y+row*.35
            s.line(xp(t1),yy,xp(t2),yy,col,2,"X" in val or "Z" in val)
            if len(val)>1 or val in ("X","Z"):
                if xp(t2)-xp(t1)>18:s.text(xp(t1)+3,yy-14,val[:20],col,10)
            return yy
        for c in sim.trace_window(base,start,end):
            if c.tick<=start:continue
            new=select(c.new)
            if new==v:continue
            a=segment(last,c.tick,v);b=y+5 if new=="1" else y+row*.65 if new=="0" else y+row*.35
            s.line(xp(c.tick),a,xp(c.tick),b,ink,1);last=c.tick;v=new
        segment(last,end,v)
    return s

def render_frame(project,sim,tick,**kwargs):
    if not 0<=tick<=sim.tick:raise ValueError("frame outside trace")
    values={s:sim.value_at(s,tick) for s in sim.design.aliases}
    return scene(project,values,**kwargs)
