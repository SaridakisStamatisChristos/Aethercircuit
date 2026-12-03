"""Hierarchical elaboration with explicit net aliases, independent drivers and fanout."""
from dataclasses import dataclass
from types import MappingProxyType
from collections import defaultdict
from copy import deepcopy
from .components import ports,Port
from .model import validate_project,indexed,design_hash

@dataclass(frozen=True)
class Node:
    id:str
    kind:str
    params:dict
    inputs:dict
    outputs:dict

@dataclass(frozen=True)
class Design:
    nodes:dict
    widths:dict
    aliases:dict
    drivers:dict
    fanout:dict
    hash:str
    config:dict
    diagnostics:tuple
    scc:tuple
    execution_contract:str|None=None
    top_module:str='main'

def strongly_connected(graph):
    """Iterative Kosaraju: no Python recursion proportional to graph size."""
    visited=set(); order=[]
    for root in sorted(graph):
        if root in visited: continue
        visited.add(root); stack=[(root,iter(sorted(graph[root])))]
        while stack:
            v,it=stack[-1]
            try: nxt=next(it)
            except StopIteration:
                order.append(v); stack.pop(); continue
            if nxt not in visited:
                visited.add(nxt); stack.append((nxt,iter(sorted(graph[nxt]))))
    reverse={v:[] for v in graph}
    for v,edges in graph.items():
        for u in edges: reverse[u].append(v)
    seen=set(); result=[]
    for root in reversed(order):
        if root in seen: continue
        group=[]; stack=[root]; seen.add(root)
        while stack:
            v=stack.pop(); group.append(v)
            for u in reverse[v]:
                if u not in seen: seen.add(u); stack.append(u)
        if len(group)>1 or root in graph[root]: result.append(tuple(sorted(group)))
    return tuple(sorted(result))

def _freeze(value):
    if isinstance(value,dict):return MappingProxyType({k:_freeze(v) for k,v in value.items()})
    if isinstance(value,list):return tuple(_freeze(v) for v in value)
    return value


def compile_design(p):
    validate_project(p)
    mods=indexed(p["modules"])
    # Validate connectivity for every module, including unused definitions.
    for mid,m in sorted(mods.items()):
        insts=indexed(m["instances"]);declared=indexed(m["ports"])
        specs={}
        for iid,i in insts.items():
            specs[iid]=({k:Port(v["direction"],v["width"]) for k,v in indexed(mods[i["params"]["module"]]["ports"]).items()} if i["kind"]=="module" else ports(i["kind"],i["params"]))
        seen=set()
        for n in m["nets"]:
            boundary=[];internal_drivers=[]
            for iid,pin in n["endpoints"]:
                ps=({k:Port(v["direction"],v["width"]) for k,v in declared.items()} if iid=="@" else specs.get(iid,{}))
                key=(iid,pin)
                if key in seen:raise ValueError(f"{mid}: double-connected port {key}")
                seen.add(key)
                if pin not in ps:raise ValueError(f"{mid}: unknown endpoint {key}")
                if ps[pin].width!=n["width"]:raise ValueError(f"{mid}: width mismatch {key}")
                if iid=="@":boundary.append(ps[pin].direction)
                elif ps[pin].direction in ("out","inout"):internal_drivers.append(key)
            if "in" in boundary and internal_drivers:
                raise ValueError(f"{mid}/{n['id']}: input port driven internally")
    # Check every module, even unused definitions, before expansion.
    graph={mid:{i["params"]["module"] for i in m["instances"] if i["kind"]=="module"} for mid,m in mods.items()}
    cycles=strongly_connected(graph)
    if cycles: raise ValueError(f"recursive module cycle: {cycles[0]}")
    widths={}; parent={}; raw={}; diag=[]; count=0; cells=0
    config=deepcopy(p["simulation"]); cap=config.get("max_nodes",100000)
    def net(name,w):
        if name in widths:
            raise ValueError(f"duplicate expanded net {name}")
        widths[name]=w; parent[name]=name; return name
    def find(n):
        while parent[n]!=n:
            parent[n]=parent[parent[n]]; n=parent[n]
        return n
    def union(a,b):
        if widths[a]!=widths[b]: raise ValueError(f"alias width mismatch {a} {b}")
        a,b=find(a),find(b)
        if a!=b: parent[max(a,b)]=min(a,b)
    def elaborate(mid,path,depth):
        nonlocal count,cells
        if depth>64: raise ValueError("hierarchy depth exceeds 64")
        m=mods[mid]; insts=indexed(m["instances"]); declared=indexed(m["ports"])
        count+=len(insts)+len(m["nets"])+len(declared)
        if count>cap: raise ValueError("expanded node/net cap")
        child_ports={}
        for iid,i in sorted(insts.items()):
            if i["kind"]=="module":
                child_ports[iid]={k:Port(v["direction"],v["width"]) for k,v in indexed(mods[i["params"]["module"]]["ports"]).items()}
            else: child_ports[iid]=ports(i["kind"],i["params"])
        mapping={}
        for n in sorted(m["nets"],key=lambda x:x["id"]):
            name=net(path+"/"+n["id"],n["width"])
            for iid,pin in sorted(n["endpoints"]):
                key=(iid,pin)
                if key in mapping: raise ValueError(f"{path}: double-connected port {key}")
                ps={k:Port(v["direction"],v["width"]) for k,v in declared.items()} if iid=="@" else child_ports.get(iid,{})
                if pin not in ps: raise ValueError(f"{path}: unknown endpoint {key}")
                if ps[pin].width!=n["width"]: raise ValueError(f"{path}: width mismatch {key}")
                mapping[key]=name
        external={}
        for pin,v in sorted(declared.items()):
            if ("@",pin) not in mapping: diag.append(("UNCONNECTED_PORT",path+"/@"+pin))
            external[pin]=mapping.get(("@",pin))
        for iid,i in sorted(insts.items()):
            ip=path+"/"+iid
            if i["kind"]=="module":
                exported=elaborate(i["params"]["module"],ip,depth+1)
                for pin,inner in exported.items():
                    outer=mapping.get((iid,pin))
                    if outer is not None and inner is not None: union(outer,inner)
                    elif outer is not None: diag.append(("UNCONNECTED_MODULE_PIN",ip+"."+pin))
            else:
                ins={}; outs={}
                for pin,v in child_ports[iid].items():
                    name=mapping.get((iid,pin))
                    if name is None:
                        name=net(ip+"/@"+pin,v.width)
                        diag.append(("UNCONNECTED_PORT",ip+"."+pin))
                    (ins if v.direction=="in" else outs)[pin]=name
                if i["kind"] in ("ram","rom"):
                    cells+=i["params"].get("depth",1<<i["params"].get("addr_width",8))
                    if cells>config.get("max_cells",1000000): raise ValueError("memory cell cap")
                raw[ip]=Node(ip,i["kind"],deepcopy(i["params"]),ins,outs)
        return external
    top=p["top_module"]
    external=elaborate(top,top,0)
    # Top-level named input ports are ordinary external driver slots, default Z.
    # A boundary alias exists even when the port is intentionally unconnected.
    for pin,spec in sorted(indexed(mods[top]["ports"]).items()):
        name=net(top+"/@"+pin,spec["width"])
        if external[pin] is not None:union(name,external[pin])
        if spec["direction"] in ("in","inout"):
            raw[name]=Node(name,"switch",{"width":spec["width"],"initial":"Z"*spec["width"]},{},{"out":name})
    # Canonical representative can never depend on input ordering.
    aliases={k:find(k) for k in sorted(widths)}
    nodes={}; drivers=defaultdict(list); fanout=defaultdict(set)
    for k,n in sorted(raw.items()):
        ins={pin:aliases[v] for pin,v in n.inputs.items()}
        outs={pin:aliases[v] for pin,v in n.outputs.items()}
        nodes[k]=Node(k,n.kind,_freeze(n.params),_freeze(ins),_freeze(outs))
        for pin,v in outs.items(): drivers[v].append(k+"."+pin)
        for v in ins.values(): fanout[v].add(k)
    for v,d in sorted(drivers.items()):
        if len(d)>1: diag.append(("MULTIPLE_DRIVERS",v))
    deps={k:set().union(*(fanout[v] for v in n.outputs.values())) for k,n in nodes.items()}
    contract=p.get('metadata',{}).get('execution_contract')
    if contract=='cpu8-v1':
        required={'clk':1,'rst':1,'pc':8,'opcode':8,'operand':8,'z':1,'valid':1,'halted':1,'active':1,'write':1}
        for name,w in required.items():
            alias=p['top_module']+'/'+name
            if alias not in aliases or widths[aliases[alias]]!=w:
                raise ValueError(f'CPU8 execution contract missing signal {alias} width {w}')
    if contract in ("ac8-v2","ac16-v1"):
        w=8 if contract=="ac8-v2" else 16
        required={"clk":1,"rst":1,"phase":1,"pc":8,"sp":9,"instruction":w+8,"rom_word":w+8,"opcode":4,"ra":2,"rb":2,"imm":w,"a":w,"b":w,"z":1,"halted":1,"active":1,"execute":1,"mem_write":1,"stack_write":1,"reg_write":1,"data_read":w,"stack_read":w,"retired":1,**{"r"+str(i):w for i in range(4)}}
        for name,width in required.items():
            alias=top+"/"+name
            if alias not in aliases or widths[aliases[alias]]!=width:raise ValueError(f"extended CPU missing signal {alias}")
    return Design(_freeze(nodes),_freeze({k:widths[k] for k in sorted(set(aliases.values()))}),_freeze(aliases),
        _freeze({k:tuple(v) for k,v in drivers.items()}),_freeze({k:tuple(sorted(v)) for k,v in fanout.items()}),
        design_hash(p),_freeze(config),tuple(sorted(diag)),strongly_connected(deps),contract,top)
