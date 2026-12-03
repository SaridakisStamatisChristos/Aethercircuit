"""Reproducible disclosed baseline; no timing threshold on shared CI runners."""
import json
import os
import platform
import statistics
import time
import tracemalloc
from pathlib import Path
from aethercircuit import Simulator,compile_design

def project(n):
    nodes=[{"id":"s","kind":"switch","params":{"initial":"0"}}]+[{"id":f"g{i:05}","kind":"not","params":{}} for i in range(n)]
    nets=[{"id":"source","width":1,"endpoints":[["s","out"]]+[[f"g{i:05}","a"] for i in range(n)]}]+[{"id":f"n{i:05}","width":1,"endpoints":[[f"g{i:05}","out"]]} for i in range(n)]
    return {"schema_version":1,"project_id":"benchmark","name":"Fanout benchmark","top_module":"main","modules":[{"id":"main","ports":[],"instances":nodes,"nets":nets}],"layout":{},"simulation":{"max_events":100000},"testbenches":[]}

def trial(p):
    t=time.perf_counter();d=compile_design(p);compile_seconds=time.perf_counter()-t
    t=time.perf_counter();s=Simulator(d,[{"tick":1,"driver":"main/s","value":"1"},{"tick":1000000,"driver":"main/s","value":"0"}]).run(1000000)
    return compile_seconds,time.perf_counter()-t,s

def main():
    report={"platform":platform.platform(),"processor":platform.processor(),"machine":platform.machine(),"cpu_count":os.cpu_count(),"python":platform.python_version(),"sha":os.getenv("CANDIDATE_SHA",os.getenv("GITHUB_SHA")),"memory_note":"tracemalloc peak Python allocations, not RSS","workloads":[]}
    if hasattr(os,"sysconf"):
        try:report["physical_ram_bytes"]=os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE")
        except (ValueError,OSError):pass
    if os.name=="nt":
        import ctypes
        class Memory(ctypes.Structure):
            _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong)]+[(k,ctypes.c_ulonglong) for k in ("physical","avail_physical","page","avail_page","virtual","avail_virtual","extended")]
        m=Memory();m.length=ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):report["physical_ram_bytes"]=m.physical
    for n in (1000,10000):
        p=project(n);trial(p);times=[];hashes=set()
        for _ in range(3):
            c,s,sim=trial(p);times.append({"compile_seconds":c,"simulate_seconds":s});hashes.add(sim.trace_hash())
        tracemalloc.start();_,_,sim=trial(p);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
        assert len(hashes)==1 and sim.trace_hash() in hashes
        assert sim.snapshot()["main/n00000"]=="1"
        report["workloads"].append({"gates":n,"repeats":times,"median_compile_seconds":statistics.median(x["compile_seconds"] for x in times),"median_simulate_seconds":statistics.median(x["simulate_seconds"] for x in times),"peak_python_bytes":peak,"events":sim.events,"transitions":len(sim.trace),"trace_hash":sim.trace_hash()})
    from aethercircuit.geometry import geometry,auto_layout
    from aethercircuit.render import waveform
    p=project(499);p["layout"]={"main":{"positions":auto_layout(p,"main")}}
    t=time.perf_counter();g=geometry(p,"main");report["geometry_500"]={"seconds":time.perf_counter()-t,"components":len(g["boxes"]),"diagnostics":len(g["diagnostics"])}
    p=project(1);p["simulation"]["max_events"]=400000
    stimuli=[{"tick":i,"driver":"main/s","value":str(i%2)} for i in range(1,100001)]
    sim=Simulator(compile_design(p),stimuli).run(100000)
    t=time.perf_counter();window=sim.trace_window("main/n00000",99000,100000);report["trace_window_100k"]={"seconds":time.perf_counter()-t,"total_transitions":len(sim.trace),"window_transitions":len(window)}
    out=Path("out");out.mkdir(exist_ok=True);(out/"benchmark.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
