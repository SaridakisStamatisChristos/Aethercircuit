"""Immutable digest cache and independent bounded process experiments."""
from collections import OrderedDict
from copy import deepcopy
import multiprocessing as mp
import time
from .compiler import compile_design
from .model import canonical,digest,design_hash,validate_project,keys,seq,indexed
from .logic import integer
from .lab import run_testbench,AssertionFailure

REGISTRY_VERSION="aether-core-1"

class DesignCache:
    def __init__(self,limit=8):
        self.limit=integer(limit,1,32,"cache capacity");self.entries=OrderedDict();self.hits=self.misses=0
    def compile(self,project):
        validate_project(project)
        key=digest({"design":design_hash(project),"simulation":project["simulation"],"registry":REGISTRY_VERSION})
        if key in self.entries:
            self.hits+=1;self.entries.move_to_end(key);return self.entries[key]
        self.misses+=1;d=compile_design(project)
        self.entries[key]=d
        while len(self.entries)>self.limit:self.entries.popitem(last=False)
        return d
    def clear(self):self.entries.clear()

def _job(args):
    p,bid,overrides,backend=args
    p=deepcopy(p)
    for o in overrides:
        keys(o,("module","instance","params"))
        m=indexed(p["modules"])[o["module"]];i=indexed(m["instances"])[o["instance"]]
        if not isinstance(o["params"],dict):raise ValueError("override params")
        i["params"].update(o["params"])
    d=compile_design(p);b=indexed(p["testbenches"])[bid]
    try:
        s=run_testbench(d,b,backend=backend);return {"status":"PASS","design_hash":d.hash,"trace_hash":s.trace_hash(),"snapshot":s.snapshot(),"events":s.events}
    except AssertionFailure as e:return {"status":"FAIL","design_hash":d.hash,"trace_hash":e.sim.trace_hash(),"failures":e.failures}
    except (ValueError,RuntimeError,KeyError) as e:return {"status":"ERROR","error":str(e)}

def run_jobs(document,*,workers=1,timeout=60,cancel=None):
    keys(document,("schema_version","jobs"))
    if document["schema_version"]!=1:raise ValueError("experiment version")
    workers=integer(workers,1,8,"workers");integer(timeout,1,600,"timeout")
    jobs=seq(document["jobs"],128);ids=set();args=[]
    if len(canonical(document))>16*1024*1024:raise ValueError("experiment input budget")
    for j in jobs:
        keys(j,("id","project","bench"),("overrides","backend"))
        if not isinstance(j["id"],str) or not j["id"] or j["id"] in ids:raise ValueError("job id")
        ids.add(j["id"]);p=j["project"];validate_project(p)
        if any(i["kind"].startswith("ext_") for m in p["modules"] for i in m["instances"]):raise ValueError("remote/process extensions are not implicitly loaded")
        args.append((p,j["bench"],seq(j.get("overrides",[]),64),j.get("backend","reference")))
    if not args:return []
    start=time.monotonic();pool=mp.get_context("spawn").Pool(min(workers,len(args)))
    try:
        result=pool.map_async(_job,args)
        while not result.ready():
            if cancel and cancel():raise RuntimeError("CANCELLED")
            if time.monotonic()-start>timeout:raise TimeoutError("experiment deadline")
            time.sleep(.025)
        rows=result.get();pool.close()
        return [{"id":j["id"],**r} for j,r in zip(jobs,rows)]
    finally:
        pool.terminate();pool.join()
