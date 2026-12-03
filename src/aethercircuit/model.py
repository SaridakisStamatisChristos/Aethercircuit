"""Strict declarative project parsing and canonical design identity."""
import json
import hashlib
import re
import math
from pathlib import Path,PureWindowsPath
from copy import deepcopy
from .logic import integer
from .components import ports

MAX_TICK=2**53-1
MAX_BYTES=16*1024*1024
ID=re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,127}\Z")

def ident(v):
    if not isinstance(v,str) or not ID.fullmatch(v):
        raise ValueError(f"invalid ID: {v!r}")
    return v

def keys(obj, required, optional=()):
    if not isinstance(obj,dict):
        raise ValueError("expected object")
    missing=set(required)-obj.keys()
    extra=obj.keys()-set(required)-set(optional)
    if missing or extra:
        raise ValueError(f"missing keys {sorted(missing)}, unexpected keys {sorted(extra)}")

def seq(v,limit=100000):
    if not isinstance(v,list) or len(v)>limit:
        raise ValueError("expected bounded array")
    return v

def indexed(items):
    result={}
    for item in seq(items):
        if not isinstance(item,dict):
            raise ValueError("expected object in indexed array")
        k=ident(item.get("id"))
        if k in result:
            raise ValueError(f"duplicate ID {k}")
        result[k]=item
    return result

def _pairs(items):
    d={}
    for k,v in items:
        if k in d:
            raise ValueError(f"duplicate JSON key {k}")
        d[k]=v
    return d

def _constant(v):
    raise ValueError(f"non-finite JSON value {v}")

class ProjectFormatError(ValueError):
    """Invalid declarative project input with a stable diagnostic category."""


def _float(v):
    n=float(v)
    if not math.isfinite(n):raise ProjectFormatError('non-finite JSON number')
    return n


def loads(s):
    if len(s.encode('utf-8'))>MAX_BYTES:raise ProjectFormatError('project too large')
    try:
        value=json.loads(s,object_pairs_hook=_pairs,parse_constant=_constant,parse_float=_float)
    except (RecursionError,ValueError) as e:
        raise ProjectFormatError(f'invalid JSON: {e}') from e
    stack=[(value,0)]
    while stack:
        item,depth=stack.pop()
        if depth>64:raise ProjectFormatError('JSON nesting exceeds 64')
        if isinstance(item,dict):stack.extend((v,depth+1) for v in item.values())
        elif isinstance(item,list):stack.extend((v,depth+1) for v in item)
    return value

def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")

def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()

def validate_project(p):
    keys(p,("schema_version","project_id","name","top_module","modules","layout","simulation","testbenches"),("metadata","presentation","assets"))
    if type(p["schema_version"]) is not int or p["schema_version"]!=1:
        raise ProjectFormatError(f"unsupported schema_version {p['schema_version']!r}; supported: 1")
    ident(p["project_id"]); ident(p["top_module"])
    if not isinstance(p["name"],str) or not 1<=len(p["name"])<=256:
        raise ValueError("invalid project name")
    mods=indexed(p["modules"])
    if p["top_module"] not in mods:
        raise ValueError("missing top module")
    for mid,m in mods.items():
        try:
            keys(m,("id","ports","instances","nets"))
            declared=indexed(m["ports"])
            for port in declared.values():
                keys(port,("id","direction","width"))
                if port["direction"] not in ("in","out","inout"):
                    raise ValueError("invalid port direction")
                integer(port["width"],1,4096,"port width")
            for inst in indexed(m["instances"]).values():
                keys(inst,("id","kind","params"))
                ident(inst["kind"])
                if inst["kind"]=="module":
                    keys(inst["params"],("module",))
                    if inst["params"]["module"] not in mods:
                        raise ValueError("unknown module")
                else:
                    try:ports(inst["kind"],inst["params"])
                    except (ValueError,TypeError,KeyError) as e:
                        raise ValueError(f"instance {inst['id']}: {e}") from e
            for net in indexed(m["nets"]).values():
                keys(net,("id","width","endpoints"))
                integer(net["width"],1,4096,"net width")
                for ep in seq(net["endpoints"]):
                    if not isinstance(ep,list) or len(ep)!=2:
                        raise ValueError("endpoint must be [instance,port]")
                    if ep[0]!="@":
                        ident(ep[0])
                    ident(ep[1])
        except (ValueError,TypeError,KeyError) as e:
            raise ValueError(f"module {mid}: {e}") from e
    keys(p["simulation"],(),("tick_unit","max_events","max_delta","max_trace_bytes","max_nodes","max_cells","max_tick"))
    s=p["simulation"]
    if s.get("tick_unit","ns") not in ("s","ms","us","ns","ps","fs"):
        raise ValueError("invalid tick unit")
    for k,upper in (("max_events",10000000),("max_delta",100000),("max_trace_bytes",256*1024*1024),("max_nodes",100000),("max_cells",1000000),("max_tick",MAX_TICK)):
        integer(s.get(k,1),1,upper,k)
    if not isinstance(p["layout"],dict):
        raise ValueError("layout must be object")
    for mid,layout in p["layout"].items():
        if mid not in mods:
            raise ValueError("layout references unknown module")
        keys(layout,("positions",),("routes","rotation","groups","z_order"))
        if not isinstance(layout["positions"],dict):
            raise ValueError("positions must be object")
        instances=indexed(mods[mid]["instances"])
        for iid,xy in layout["positions"].items():
            if iid not in instances or not isinstance(xy,list) or len(xy)!=2:
                raise ValueError("invalid layout position")
            for n in xy:
                integer(n,-1000000,1000000,"coordinate")
        routes=layout.get("routes",{})
        if not isinstance(routes,dict):raise ValueError("routes must be object")
        net_ids=indexed(mods[mid]["nets"])
        for nid,points in routes.items():
            if nid not in net_ids:raise ValueError("unknown routed net")
            for point in seq(points,256):
                if not isinstance(point,list) or len(point)!=2:raise ValueError("invalid waypoint")
                for n in point:integer(n,-1000000,1000000,"waypoint")
        rotation=layout.get("rotation",{})
        if not isinstance(rotation,dict) or any(k not in instances or type(v) is not int or v not in (0,90,180,270) for k,v in rotation.items()):
            raise ValueError("invalid rotation")
        z=layout.get("z_order",[])
        if not isinstance(z,list) or any(not isinstance(k,str) or k not in instances for k in z) or len(set(z))!=len(z):raise ValueError("invalid z order")
        groups=layout.get("groups",{})
        if not isinstance(groups,dict) or any(not isinstance(v,list) or any(k not in instances for k in v) for v in groups.values()):
            raise ValueError("invalid layout groups")
    if "metadata" in p and not isinstance(p["metadata"],dict):raise ValueError("metadata must be object")
    if p.get("metadata",{}).get("execution_contract") not in (None,"cpu8-v1","ac8-v2","ac16-v1"):
        raise ValueError("unsupported execution contract")
    if "assets" in p:
        paths=set()
        for a in seq(p["assets"],128):
            keys(a,("path","sha256"))
            if not isinstance(a["path"],str) or not re.fullmatch(r"[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*",a["path"]) or any(part in (".","..") for part in a["path"].split("/")):raise ValueError("invalid asset path")
            if any(PureWindowsPath(part).is_reserved() or part.endswith(".") for part in a["path"].split("/")):raise ValueError("nonportable asset path")
            folded=a["path"].casefold()
            if folded in paths:raise ValueError("duplicate or case-colliding asset path")
            paths.add(folded)
            if not isinstance(a["sha256"],str) or not re.fullmatch(r"[a-f0-9]{64}",a["sha256"]):raise ValueError("invalid asset digest")
    if "presentation" in p:
        from .presentation import validate_presentation
        validate_presentation(p["presentation"])
        nets={m["id"]+"/"+n["id"] for m in p["modules"] for n in m["nets"]}
        if any(k["net"] not in nets for track in ("highlights","labels") for k in p["presentation"].get(track,[])):raise ValueError("presentation references unknown net")
    for b in indexed(p["testbenches"]).values():
        keys(b,("id","stimuli","expect","until"),("seed",))
        integer(b["until"],0,MAX_TICK,"until")
        integer(b.get("seed",0),0,MAX_TICK,"seed")
        expand_stimuli(b["stimuli"],b["until"])
        for e in seq(b["expect"]):
            keys(e,("tick","signal","value"),("delta","mask"))
            integer(e["tick"],0,b["until"],"expect tick")
            if "delta" in e:
                integer(e["delta"],0,100000,"expect delta")
            if not isinstance(e["signal"],str) or not isinstance(e["value"],str):
                raise ValueError("invalid expectation")
    try:
        if len(canonical(p))>MAX_BYTES:raise ProjectFormatError("project too large")
    except RecursionError as e:raise ProjectFormatError("project nesting exceeds supported depth") from e
    return p

def expand_stimuli(events,until,limit=100000):
    result=[]
    def add(t,driver,value):
        integer(t,0,until,"stimulus tick")
        if not isinstance(driver,str) or not isinstance(value,str):raise ValueError("invalid stimulus")
        if len(result)>=limit:raise ValueError("stimulus expansion cap")
        result.append({"tick":t,"driver":driver,"value":value})
    for e in seq(events,limit):
        if not isinstance(e,dict):raise ValueError("invalid stimulus event")
        op=e.get("op","set")
        if op=="set":
            keys(e,("tick","driver","value"),("op",));add(e["tick"],e["driver"],e["value"])
        elif op=="pulse":
            keys(e,("op","tick","driver","value","duration","restore"))
            integer(e["duration"],1,MAX_TICK,"pulse duration")
            add(e["tick"],e["driver"],e["value"]);add(e["tick"]+e["duration"],e["driver"],e["restore"])
        elif op=="clock":
            keys(e,("op","tick","driver","initial","high","low","cycles"))
            t=integer(e["tick"],0,until,"clock tick")
            high=integer(e["high"],1,MAX_TICK,"high");low=integer(e["low"],1,MAX_TICK,"low")
            cycles=integer(e["cycles"],1,limit//2,"cycles");v=e["initial"]
            if v not in ("0","1"):raise ValueError("clock initial must be known")
            add(t,e["driver"],v)
            for _ in range(2*cycles):
                t+=high if v=="1" else low;v="1" if v=="0" else "0";add(t,e["driver"],v)
        else:raise ValueError("unknown stimulus operation")
    return result

def load_project(path):
    path=Path(path)
    if path.stat().st_size>MAX_BYTES:
        raise ValueError("project too large")
    p=validate_project(loads(path.read_text(encoding="utf-8")))
    return loads(canonical_project(p).decode("utf-8"))

def design_hash(p):
    mods=[]
    for m in sorted(p["modules"],key=lambda x:x["id"]):
        mods.append({"id":m["id"],"ports":sorted(m["ports"],key=lambda x:x["id"]),
            "instances":sorted(m["instances"],key=lambda x:x["id"]),
            "nets":[{**n,"endpoints":sorted(n["endpoints"])} for n in sorted(m["nets"],key=lambda x:x["id"])]})
    data={"schema_version":p["schema_version"],"top_module":p["top_module"],"modules":mods}
    contract=p.get("metadata",{}).get("execution_contract")
    if contract is not None:data["execution_contract"]=contract
    return digest(data)

def canonical_project(project):
    """Normalize unordered electrical collections; preserve default bench and track order."""
    p=deepcopy(project)
    p["modules"].sort(key=lambda m:m["id"])
    for mod in p["modules"]:
        for key in ("ports","instances","nets"):mod[key].sort(key=lambda x:x["id"])
        for n in mod["nets"]:n["endpoints"].sort()
    for b in p["testbenches"]:
        b["stimuli"].sort(key=canonical)
        b["expect"].sort(key=canonical)
    for layout in p["layout"].values():
        for group in layout.get("groups",{}).values():group.sort()
    if "assets" in p:p["assets"].sort(key=lambda a:a["path"])
    return canonical(p)


def project_hash(p):
    return hashlib.sha256(canonical_project(p)).hexdigest()


def layout_hash(p):
    return digest({"layout":p["layout"],"presentation":p.get("presentation",{}),
                   "name":p["name"],"assets":sorted(p.get("assets",[]),key=lambda a:a["path"])})


def execution_hash(p,bench=None):
    data={"design":design_hash(p),"simulation":p["simulation"]}
    if bench is not None:
        data["until"]=bench["until"]
        rows=expand_stimuli(bench["stimuli"],bench["until"])
        data["stimuli"]=sorted({(x["tick"],x["driver"],x["value"]) for x in rows})
    return digest(data)


def migrate_project(p):
    """Version dispatcher. V1 is the only published format; do not guess older formats."""
    validate_project(p)
    return loads(canonical_project(p))
