"""Headless entry point. Studio and export capabilities are added in later batches."""
import argparse
import json
import platform
import shutil
import sys
from pathlib import Path
from .model import load_project
from .compiler import compile_design
from .sim import Simulator,SimulationError

def main(argv=None):
    p=argparse.ArgumentParser(prog="aethercircuit")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("doctor")
    v=sub.add_parser("validate"); v.add_argument("project")
    s=sub.add_parser("simulate"); s.add_argument("project"); s.add_argument("--until",type=int,required=True); s.add_argument("--trace")
    args=p.parse_args(argv)
    try:
        if args.command=="doctor":
            print(json.dumps({"python":platform.python_version(),"platform":platform.platform(),"ffmpeg":shutil.which("ffmpeg"),"ffprobe":shutil.which("ffprobe")},indent=2)); return 0
        design=compile_design(load_project(args.project))
        if args.command=="validate":
            print(json.dumps({"design_hash":design.hash,"nodes":len(design.nodes),"diagnostics":design.diagnostics})); return 0
        sim=Simulator(design).run(args.until)
        if args.trace: Path(args.trace).write_text(json.dumps(sim.trace_data(),indent=2),encoding="utf-8")
        print(json.dumps(sim.snapshot(),sort_keys=True)); return 0
    except SimulationError as e:
        print(str(e),file=sys.stderr); return 3
    except (ValueError,KeyError,TypeError) as e:
        print(str(e),file=sys.stderr); return 2
    except OSError as e:
        print(str(e),file=sys.stderr); return 4

if __name__=="__main__":
    raise SystemExit(main())
