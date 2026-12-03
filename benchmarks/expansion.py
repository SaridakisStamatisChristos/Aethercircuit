"""Paired backend timings; identical semantic hash required, no speed assertion."""
import cProfile,io,json,os,platform,pstats,random,statistics,time
from pathlib import Path
from aethercircuit import compile_design,Simulator
from aethercircuit.model import load_project
from aethercircuit.lab import export_trace
from aethercircuit.logic import Bits,gate
from aethercircuit.packed import gate as packed
from aethercircuit.gpu import capabilities

ROOT=Path(__file__).resolve().parents[1]/"examples"
def main():
    report={"schema_version":1,"seed":9001,"head_sha":os.getenv("CANDIDATE_SHA",os.getenv("GITHUB_SHA")),"python":platform.python_version(),"platform":platform.platform(),"cpu_count":os.cpu_count(),"workloads":[],"gpu":capabilities()}
    for name in ("arithmetic/half-adder.acircuit.json","stories/ripple.acircuit.json","sequential/counter.acircuit.json","sequential/ram-lab.acircuit.json","gates/bus-join.acircuit.json"):
        p=load_project(ROOT/name);b=p["testbenches"][0];times=[];hashes=set()
        for backend in ("reference","packed"):
            rows=[]
            for _ in range(3):
                t=time.perf_counter();d=compile_design(p);c=time.perf_counter()-t
                t=time.perf_counter();s=Simulator(d,b["stimuli"],backend=backend).run(b["until"]);sim=time.perf_counter()-t
                t=time.perf_counter();data=export_trace(s,"json");export=time.perf_counter()-t
                hashes.add(s.trace_hash());rows.append({"compile":c,"simulate":sim,"export":export})
            times.append({"backend":backend,"raw_seconds":rows,"median":{k:statistics.median(r[k] for r in rows) for k in rows[0]},"range":{k:max(r[k] for r in rows)-min(r[k] for r in rows) for k in rows[0]}})
        assert len(hashes)==1
        report["workloads"].append({"project":name,"trace_hash":next(iter(hashes)),"repeats":times,"events":s.events,"trace_bytes":len(data)})
    rng=random.Random(9001);rows=[(Bits("".join(rng.choices("01XZ",k=256))),Bits("".join(rng.choices("01XZ",k=256)))) for _ in range(1000)]
    profile=cProfile.Profile();profile.enable();expected=[gate("and",*row) for row in rows];profile.disable()
    stream=io.StringIO();pstats.Stats(profile,stream=stream).sort_stats("cumulative").print_stats(12)
    report["primitive_profile"]=stream.getvalue();results={}
    for name,fn in (("reference",gate),("packed",packed)):
        times=[]
        for _ in range(3):
            t=time.perf_counter();actual=[fn("and",*row) for row in rows];times.append(time.perf_counter()-t);assert actual==expected
        results[name]={"raw_seconds":times,"median_seconds":statistics.median(times)}
    report["wide_gate_1000"]=results
    Path("out").mkdir(exist_ok=True);Path("out/expansion-benchmark.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
if __name__=="__main__":main()
