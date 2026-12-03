"""Strict declarative project parsing and canonical design identity."""
import json
import hashlib
import re
from pathlib import Path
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

def loads(s):
    if len(s.encode("utf-8"))>MAX_BYTES:
        raise ValueError("project too large")
    return json.loads(s,object_pairs_hook=_pairs,parse_constant=_constant)

def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")

def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()

def validate_project(p):
    keys(p,("schema_version","project_id","name","top_module","modules","layout","simulation","testbenches"),("metadata","presentation","assets"))
    integer(p["schema_version"],1,1,"schema_version")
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
                    ports(inst["kind"],inst["params"])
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
        keys(layout,("positions",),("routes","rotation","groups"))
        if not isinstance(layout["positions"],dict):
            raise ValueError("positions must be object")
        for iid,xy in layout["positions"].items():
            if iid not in indexed(mods[mid]["instances"]) or not isinstance(xy,list) or len(xy)!=2:
                raise ValueError("invalid layout position")
            for n in xy:
                integer(n,-1000000,1000000,"coordinate")
    for b in indexed(p["testbenches"]).values():
        keys(b,("id","stimuli","expect","until"))
        integer(b["until"],0,MAX_TICK,"until")
        for e in seq(b["stimuli"]):
            keys(e,("tick","driver","value"))
            integer(e["tick"],0,b["until"],"stimulus tick")
            if not isinstance(e["driver"],str) or not isinstance(e["value"],str):
                raise ValueError("invalid stimulus")
        for e in seq(b["expect"]):
            keys(e,("tick","signal","value"),("delta","mask"))
            integer(e["tick"],0,b["until"],"expect tick")
            if "delta" in e:
                integer(e["delta"],0,100000,"expect delta")
            if not isinstance(e["signal"],str) or not isinstance(e["value"],str):
                raise ValueError("invalid expectation")
    canonical(p)
    return p

def load_project(path):
    path=Path(path)
    if path.stat().st_size>MAX_BYTES:
        raise ValueError("project too large")
    return validate_project(loads(path.read_text(encoding="utf-8")))

def design_hash(p):
    mods=[]
    for m in sorted(p["modules"],key=lambda x:x["id"]):
        mods.append({"id":m["id"],"ports":sorted(m["ports"],key=lambda x:x["id"]),
            "instances":sorted(m["instances"],key=lambda x:x["id"]),
            "nets":[{**n,"endpoints":sorted(n["endpoints"])} for n in sorted(m["nets"],key=lambda x:x["id"])]})
    return digest({"schema_version":p["schema_version"],"top_module":p["top_module"],"modules":mods})
