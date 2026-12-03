"""Optional Icarus adapter for regenerated, constrained structural inputs.
Linux resource-limited processes; no project-controlled commands or directives.
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import itertools
from pathlib import Path
from .hdl import export_verilog
from .compiler import compile_design
from .formal import _scope
from .logic import integer
from .model import digest,indexed
from .sim import Simulator

# Only this constant program is executed as a launcher, never user text.
_LIMITER="import os,resource,sys; resource.setrlimit(resource.RLIMIT_AS,(536870912,536870912)); resource.setrlimit(resource.RLIMIT_FSIZE,(2097152,2097152)); resource.setrlimit(resource.RLIMIT_CPU,(20,20)); os.execv(sys.argv[1],sys.argv[1:])"
def capabilities():
    return {"icarus":shutil.which("iverilog"),"vvp":shutil.which("vvp"),"resource_limiter":sys.platform.startswith("linux")}

def _run(args,cwd,timeout,cancel=None):
    if not sys.platform.startswith("linux"):raise OSError("external adapter resource limits currently supported on Linux only")
    with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
        p=subprocess.Popen([sys.executable,"-c",_LIMITER,*args],cwd=cwd,stdout=out,stderr=err,start_new_session=True,
                           env={"PATH":os.environ.get("PATH",""),"LANG":"C","LC_ALL":"C","HOME":str(cwd)})
        start=time.monotonic()
        try:
            while p.poll() is None:
                if cancel and cancel():raise TimeoutError("external adapter cancelled")
                if time.monotonic()-start>=timeout:raise TimeoutError("external adapter timeout")
                time.sleep(.02)
        finally:
            # Kill lingering descendants as well as a blocked compiler leader.
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            p.wait()
        out.seek(0);err.seek(0);a=out.read(2097153);b=err.read(2097153)
        if len(a)>2097152 or len(b)>2097152:raise OSError("external output cap")
        if p.returncode:raise OSError(f"external exit {p.returncode}: {b.decode(errors='replace')[:2000]}")
        return a.decode("utf-8",errors="strict")

def compare_icarus(project,*,max_rows=256,timeout=10.0,cancel=None):
    integer(max_rows,1,4096,"external row cap")
    if type(timeout) not in (int,float) or not 0<timeout<=60:raise ValueError("invalid external timeout")
    caps=capabilities()
    if not caps["icarus"] or not caps["vvp"] or not caps["resource_limiter"]:return {"status":"UNAVAILABLE","capabilities":caps}
    d=compile_design(project);_scope(d)
    top=indexed(project["modules"])[project["top_module"]];ports=sorted(top["ports"],key=lambda p:p["id"])
    inputs=[p for p in ports if p["direction"]=="in"];outputs=[p for p in ports if p["direction"]=="out"]
    if not outputs:raise ValueError("external comparison requires output ports")
    if sum(p["width"] for p in inputs)>12 or 1<<sum(p["width"] for p in inputs)>max_rows:raise ValueError("external exhaustive row cap")
    exp=export_verilog(project);mapping=exp["ports"];rows=list(itertools.product(*(range(1<<p["width"]) for p in inputs)))
    lines=["module ac_test;"]
    for p in ports:
        lines.append(("reg" if p["direction"]=="in" else "wire")+" "+(f"[{p['width']-1}:0] " if p["width"]>1 else "")+mapping[p["id"]]+";")
    lines.append(exp["top"]+" dut("+", ".join(f".{mapping[p['id']]}({mapping[p['id']]})" for p in ports)+");")
    lines.append("initial begin")
    for j,row in enumerate(rows):
        for p,v in zip(inputs,row):lines.append(f"{mapping[p['id']]} = {p['width']}'b{v:0{p['width']}b};")
        lines.append("#1;")
        lines.append('$display("ROW '+str(j)+" "+" ".join("%b" for _ in outputs)+'", '+", ".join(mapping[p["id"]] for p in outputs)+");")
    lines+=["$finish;","end","endmodule"]
    bench="\n".join(lines)+"\n"
    try:
        with tempfile.TemporaryDirectory(prefix="aether-icarus-") as tmp:
            root=Path(tmp);(root/"design.v").write_text(exp["source"],encoding="ascii");(root/"bench.v").write_text(bench,encoding="ascii")
            tool=str(Path(caps["icarus"]).resolve());vvp=str(Path(caps["vvp"]).resolve())
            version=_run([tool,"-V"],root,timeout,cancel).splitlines()[0]
            _run([tool,"-g2005","-s","ac_test","-o","sim.vvp","design.v","bench.v"],root,timeout,cancel)
            raw=_run([vvp,"-n","sim.vvp"],root,timeout,cancel)
            data=[line.split() for line in raw.splitlines() if line.startswith("ROW ")]
            if len(data)!=len(rows):raise OSError("external row count mismatch")
            mismatches=[]
            for j,(row,actual) in enumerate(zip(rows,data)):
                if len(actual)!=2+len(outputs) or actual[1]!=str(j):raise OSError("malformed external observation")
                stimuli=[{"tick":0,"driver":d.top_module+"/@"+p["id"],"value":format(v,f"0{p['width']}b")} for p,v in zip(inputs,row)]
                sim=Simulator(d,stimuli).run(0)
                expected=[sim.value_at(d.top_module+"/@"+p["id"],0) for p in outputs]
                if expected!=[v.upper() for v in actual[2:]]:mismatches.append({"row":j,"stimuli":stimuli,"expected":expected,"actual":actual[2:]})
            return {"status":"MISMATCH" if mismatches else "MATCH","rows":len(rows),"mismatches":mismatches,"tool_version":version,
                    "source_hash":digest(exp["source"]),"bench_hash":digest(bench),"invocation":[[tool,"-g2005","-s","ac_test","-o","sim.vvp","design.v","bench.v"],[vvp,"-n","sim.vvp"]],"raw_output":raw}
    except TimeoutError as e:return {"status":"TIMEOUT","reason":str(e)}
