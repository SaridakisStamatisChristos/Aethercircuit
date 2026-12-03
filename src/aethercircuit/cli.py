"""Headless authoring, experiment, export and studio commands."""
import argparse
import json
import platform
import shutil
import sys
import subprocess
from pathlib import Path
from .model import load_project,indexed
from .compiler import compile_design
from .sim import Simulator,SimulationError
from .lab import run_testbench,truth_table,export_trace,AssertionFailure
from .render import scene,svg,raster,waveform,render_frame
from .storage import atomic_write

def doctor():
    return {"python":platform.python_version(),"platform":platform.platform(),"ffmpeg":shutil.which("ffmpeg"),"ffprobe":shutil.which("ffprobe"),"workspace_writable":__import__("os").access(Path.cwd(),__import__("os").W_OK)}

def main(argv=None):
    p=argparse.ArgumentParser(prog="aethercircuit")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("doctor")
    st=sub.add_parser("studio");st.add_argument("--workspace",default="./workspace");st.add_argument("--port",type=int,default=8765)
    v=sub.add_parser("validate"); v.add_argument("project")
    s=sub.add_parser("simulate");s.add_argument("project");s.add_argument("--until",type=int,required=True);s.add_argument("--trace");s.add_argument("--bench")
    t=sub.add_parser("test");t.add_argument("project");t.add_argument("--bench",required=True)
    tt=sub.add_parser("truth-table");tt.add_argument("project");tt.add_argument("--inputs",required=True);tt.add_argument("--outputs",required=True);tt.add_argument("--until",type=int,default=0)
    for name,formats in (("export",["svg","png"]),("waveform",["svg","png","vcd","csv","json"]),("render",["mp4"])):
        e=sub.add_parser(name);e.add_argument("project");e.add_argument("--format",choices=formats,default=formats[0]);e.add_argument("--output",required=True);e.add_argument("--until",type=int,default=None);e.add_argument("--bench");e.add_argument("--module");e.add_argument("--theme",choices=["dark","light","textbook","cinematic"],default="dark");e.add_argument("--width",type=int,default=1280);e.add_argument("--height",type=int,default=720);e.add_argument("--overwrite",action="store_true")
        if name=="render":e.add_argument("--fps",type=int,default=24);e.add_argument("--frames",type=int,default=48);e.add_argument("--presentation");e.add_argument("--audio")
    cpu=sub.add_parser("cpu8-run");cpu.add_argument("project");cpu.add_argument("--limit",type=int,default=256)
    ex=sub.add_parser("examples");ex.add_argument("action",choices=["list"]);ex.add_argument("--root",default="examples")
    args=p.parse_args(argv)
    try:
        if args.command=="doctor":
            print(json.dumps(doctor(),indent=2));return 0
        if args.command=="studio":
            from .studio import serve
            serve(args.workspace,args.port);return 0
        if args.command=="examples":
            print("\n".join(str(x) for x in sorted(Path(args.root).rglob("*.acircuit.json"))));return 0
        project=load_project(args.project);design=compile_design(project)
        if args.command=="cpu8-run":
            from .cpu8 import retirements
            print(json.dumps(list(retirements(project,args.limit)),indent=2));return 0
        if args.command=="validate":
            print(json.dumps({"design_hash":design.hash,"nodes":len(design.nodes),"diagnostics":design.diagnostics}));return 0
        if args.command=="truth-table":
            qualify=lambda s:[x if "/" in x else project["top_module"]+"/"+x for x in s.split(",")]
            print(json.dumps(list(truth_table(design,qualify(args.inputs),qualify(args.outputs),args.until)),indent=2));return 0
        benches=indexed(project["testbenches"])
        bench=benches[args.bench] if getattr(args,"bench",None) else None
        if args.command=="test":
            sim=run_testbench(design,bench)
            print(json.dumps({"pass":True,"trace_hash":sim.trace_hash(),"events":sim.events}));return 0
        until=args.until if args.until is not None else (bench["until"] if bench else (project["testbenches"][0]["until"] if project["testbenches"] else 0))
        if bench is None and args.command in ("export","waveform","render") and project["testbenches"]:
            bench=project["testbenches"][0]
        sim=Simulator(design,bench["stimuli"] if bench else ()).run(until)
        if args.command=="simulate":
            if args.trace:atomic_write(Path(args.trace),export_trace(sim,"json").encode())
            print(json.dumps(sim.snapshot(),sort_keys=True));return 0
        output=Path(args.output);output.parent.mkdir(parents=True,exist_ok=True)
        if args.command=="render":
            from .video import render_video
            if args.presentation not in (None,"lesson"):
                raise ValueError("only the default lesson presentation is implemented")
            result=render_video(project,sim,output,fps=args.fps,frames=args.frames,width=args.width,height=args.height,theme=args.theme,module=args.module,overwrite=args.overwrite,audio=args.audio)
            print(json.dumps(result,indent=2));return 0
        if args.format in ("json","csv","vcd"):
            data=export_trace(sim,args.format).encode()
        else:
            import io
            pic=waveform(sim,width=args.width,height=args.height,theme=args.theme) if args.command=="waveform" else render_frame(project,sim,until,module=args.module,width=args.width,height=args.height,theme=args.theme)
            if args.format=="svg":data=svg(pic).encode()
            else:
                buf=io.BytesIO();raster(pic).save(buf,format="PNG");data=buf.getvalue()
        atomic_write(output,data,overwrite=args.overwrite)
        print(str(output));return 0
    except AssertionFailure as e:
        print(json.dumps({"pass":False,"failures":e.failures}),file=sys.stderr);return 1
    except SimulationError as e:
        print(str(e),file=sys.stderr);return 3
    except (ValueError,KeyError,TypeError) as e:
        print(str(e),file=sys.stderr);return 2
    except (OSError,subprocess.SubprocessError) as e:
        print(str(e),file=sys.stderr);return 4

if __name__=="__main__":
    raise SystemExit(main())
