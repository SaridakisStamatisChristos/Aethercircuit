"""Headless authoring, experiment, export and studio commands."""
import argparse
import json
import platform
import shutil
import sys
import subprocess
from pathlib import Path
from .model import load_project,indexed,project_hash,layout_hash,execution_hash,migrate_project
from .compiler import compile_design
from .sim import Simulator,SimulationError
from .lab import run_testbench,truth_table,export_trace,AssertionFailure,inspect_net
from .render import scene,svg,raster,waveform,render_frame
from .storage import atomic_write,save_project,export_bundle,import_bundle,load_bundle

def doctor():
    return {"python":platform.python_version(),"platform":platform.platform(),"ffmpeg":shutil.which("ffmpeg"),"ffprobe":shutil.which("ffprobe"),"workspace_writable":__import__("os").access(Path.cwd(),__import__("os").W_OK)}

def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    json_mode="--json" in argv;argv=[x for x in argv if x!="--json"]
    class Parser(argparse.ArgumentParser):
        def error(self,message):
            if json_mode:self.exit(2,json.dumps({"code":"INVALID_ARGUMENT","message":message})+"\n")
            super().error(message)
    p=Parser(prog="aethercircuit");p.add_argument("--json",action="store_true",help="machine-readable diagnostics")
    def failure(code,message,exit_code,**extra):
        print(json.dumps({"code":code,"message":str(message),**extra}) if json_mode else str(message),file=sys.stderr)
        return exit_code
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("doctor")
    st=sub.add_parser("studio");st.add_argument("--workspace",default="./workspace");st.add_argument("--port",type=int,default=8765)
    v=sub.add_parser("validate"); v.add_argument("project")
    ins=sub.add_parser("inspect");ins.add_argument("project");ins.add_argument("--signal",required=True)
    mig=sub.add_parser("migrate");mig.add_argument("project");mig.add_argument("--output",required=True);mig.add_argument("--overwrite",action="store_true")
    bun=sub.add_parser("bundle");bs=bun.add_subparsers(dest="action",required=True)
    be=bs.add_parser("export");be.add_argument("project");be.add_argument("--output",required=True);be.add_argument("--workspace",default=".");be.add_argument("--overwrite",action="store_true")
    bi=bs.add_parser("import");bi.add_argument("bundle");bi.add_argument("--workspace",required=True);bi.add_argument("--name",required=True)
    bv=bs.add_parser("inspect");bv.add_argument("bundle")
    s=sub.add_parser("simulate");s.add_argument("project");s.add_argument("--until",type=int,required=True);s.add_argument("--trace");s.add_argument("--bench")
    t=sub.add_parser("test");t.add_argument("project");t.add_argument("--bench",required=True)
    tt=sub.add_parser("truth-table");tt.add_argument("project");tt.add_argument("--inputs",required=True);tt.add_argument("--outputs",required=True);tt.add_argument("--until",type=int,default=0)
    for name,formats in (("export",["svg","png","scene-bundle","atlas"]),("waveform",["svg","png","vcd","csv","json"]),("render",["mp4"])):
        e=sub.add_parser(name);e.add_argument("project");e.add_argument("--format",choices=formats,default=formats[0]);e.add_argument("--output",required=True);e.add_argument("--until",type=int,default=None);e.add_argument("--bench");e.add_argument("--module");e.add_argument("--instance-path");e.add_argument("--theme",choices=["dark","light","textbook","cinematic"],default="dark");e.add_argument("--width",type=int,default=1280);e.add_argument("--height",type=int,default=720);e.add_argument("--overwrite",action="store_true")
        if name=="waveform":e.add_argument("--signals",help="comma-separated qualified signal names")
        if name=="render":e.add_argument("--fps",type=int,default=24);e.add_argument("--frames",type=int,default=48);e.add_argument("--presentation");e.add_argument("--audio")
    an=sub.add_parser("analyze");an.add_argument("job");an.add_argument("--output");an.add_argument("--csv");an.add_argument("--wave-comparison");an.add_argument("--overwrite",action="store_true")
    hd=sub.add_parser("interchange");hd.add_argument("action",choices=["import-verilog","export-verilog","import-logisim","export-netlist","import-netlist","dot","diff","compare-icarus","capabilities"]);hd.add_argument("source",nargs="?");hd.add_argument("--output");hd.add_argument("--top");hd.add_argument("--other");hd.add_argument("--overwrite",action="store_true");hd.add_argument("--acknowledge-layout-loss",action="store_true")
    aa=sub.add_parser("analog");aa.add_argument("job");aa.add_argument("--output");aa.add_argument("--plot");aa.add_argument("--signal");aa.add_argument("--quantity",default="voltage");aa.add_argument("--overwrite",action="store_true")
    vv=sub.add_parser("verify-video");vv.add_argument("video")
    arch=sub.add_parser("assemble");arch.add_argument("source");arch.add_argument("--width",type=int,choices=[8,16],default=8);arch.add_argument("--output",required=True);arch.add_argument("--overwrite",action="store_true")
    ax=sub.add_parser("cpu-run");ax.add_argument("project");ax.add_argument("--limit",type=int,default=256)
    ds=sub.add_parser("disassemble");ds.add_argument("program");ds.add_argument("--width",type=int,choices=[8,16],default=8)
    pl=sub.add_parser("pipeline");pl.add_argument("source");pl.add_argument("--width",type=int,choices=[8,16],default=8);pl.add_argument("--cache");pl.add_argument("--max-cycles",type=int,default=10000)
    ca=sub.add_parser("cache");ca.add_argument("job")
    cu=sub.add_parser("curriculum");cu.add_argument("manifest");cu.add_argument("--lesson");cu.add_argument("--answer")
    de=sub.add_parser("cpu-debug");de.add_argument("project");de.add_argument("--limit",type=int,default=256);de.add_argument("--breakpoint",action="append",type=int,default=[]);de.add_argument("--watch",action="append",default=[])
    cpu=sub.add_parser("cpu8-run");cpu.add_argument("project");cpu.add_argument("--limit",type=int,default=256)
    ex=sub.add_parser("examples");ex.add_argument("action",choices=["list"]);ex.add_argument("--root")
    sy=sub.add_parser("story");sy.add_argument("action",choices=["validate","preview","render","assets","verify-assets","batch","narrate"]);sy.add_argument("document");sy.add_argument("--root",default=".");sy.add_argument("--output");sy.add_argument("--frame",type=int,default=0);sy.add_argument("--overwrite",action="store_true");sy.add_argument("--resume",action="store_true");sy.add_argument("--audio")
    ep=sub.add_parser("experiments");ep.add_argument("document");ep.add_argument("--workers",type=int,default=1);ep.add_argument("--timeout",type=int,default=60)
    sub.add_parser("gpu-info")
    js=sub.add_parser("job-server");js.add_argument("--port",type=int,default=8766)
    ks=sub.add_parser("kokoro-setup");ks.add_argument("--model-dir")
    sub.add_parser("voice-info")
    args=p.parse_args(argv)
    try:
        if args.command=="doctor":
            print(json.dumps(doctor(),indent=2));return 0
        if args.command=="studio":
            from .studio import serve
            serve(args.workspace,args.port);return 0
        if args.command=="examples":
            from .examples import example_root
            root=Path(args.root) if args.root else example_root()
            print("\n".join(str(x) for x in sorted(root.rglob("*.acircuit.json"))));return 0
        if args.command=="bundle":
            if args.action=="export":export_bundle(load_project(args.project),args.output,args.workspace,args.overwrite);print(args.output)
            elif args.action=="import":print(import_bundle(args.bundle,args.workspace,args.name))
            else:
                project,assets=load_bundle(args.bundle);print(json.dumps({"project_hash":project_hash(project),"assets":sorted(assets)}))
            return 0
        if args.command=="analyze":
            from .analysis_cli import run_file
            result=run_file(args.job,args.output,args.overwrite,args.csv,args.wave_comparison)
            print(json.dumps(result,indent=2));return 0
        if args.command=="interchange":
            from .interchange_cli import run
            result=run(args.action,args.source,args.output,args.top,args.other,args.overwrite,args.acknowledge_layout_loss)
            print(json.dumps(result,indent=2));return 0
        if args.command=="analog":
            from .analog_cli import run_file
            result=run_file(args.job,args.output,args.plot,args.signal,args.quantity,args.overwrite)
            print(json.dumps(result,indent=2));return 0 if result["status"]=="SOLVED" else 3
        if args.command=="assemble":
            from .cpu_extended import from_assembly
            result=from_assembly(Path(args.source).read_text(encoding="utf-8"),args.width)
            save_project(args.output,result["project"],overwrite=args.overwrite);print(json.dumps(result["assembly"],indent=2));return 0
        if args.command=="disassemble":
            from .isa import disassemble
            from .model import loads
            value=loads(Path(args.program).read_text(encoding="utf-8"));print(disassemble(value["words"] if isinstance(value,dict) else value,args.width),end="");return 0
        if args.command=="pipeline":
            from .isa import assemble
            from .pipeline import run_pipeline
            from .cache import CacheConfig
            from .model import loads
            config=CacheConfig(**loads(Path(args.cache).read_text(encoding="utf-8"))) if args.cache else None
            result=run_pipeline(assemble(Path(args.source).read_text(encoding="utf-8"),args.width)["words"],args.width,config,args.max_cycles)
            print(json.dumps(result,indent=2));return 0 if result["status"]=="HALTED" else 3
        if args.command=="cache":
            from .cache import CacheConfig,trace
            from .model import loads,keys
            j=loads(Path(args.job).read_text(encoding="utf-8"));keys(j,("schema_version","config","operations"),("initial",))
            if j["schema_version"]!=1:raise ValueError("cache schema version")
            print(json.dumps(trace(CacheConfig(**j["config"]),j["operations"],j.get("initial")),indent=2));return 0
        if args.command=="curriculum":
            from .curriculum import run_curriculum
            result=run_curriculum(args.manifest,args.lesson,args.answer);print(json.dumps(result,indent=2));return 0 if (all(x["pass"] for x in result) if isinstance(result,list) else result["pass"]) else 1
        if args.command=="kokoro-setup":
            from .kokoro_voice import setup
            print(json.dumps(setup(args.model_dir),indent=2));return 0
        if args.command=="voice-info":
            from .kokoro_voice import capabilities
            from .narration import capabilities as espeak_info
            print(json.dumps({"kokoro":capabilities(),"espeak":espeak_info()},indent=2));return 0
        if args.command=="story":
            from .story import Story,read_document
            from .story_video import render_story,export_assets,verify_assets,batch
            from .narration import mix
            if args.action=="verify-assets":result=verify_assets(args.document)
            else:
                doc=read_document(args.document)
                if args.action=="batch":result=batch(doc,args.root,args.output,resume=args.resume)
                elif args.action=="narrate":result=mix(doc,args.root,args.output,overwrite=args.overwrite)
                else:
                    story=Story(doc,args.root)
                    if args.action=="validate":result={"frames":story.frames,"identity":story.identity,"sources":story.sources}
                    elif args.action=="preview":
                        atomic_write(args.output,svg(story.picture(args.frame)).encode(),overwrite=args.overwrite);result={"frame":args.frame}
                    elif args.action=="assets":result=export_assets(story,args.output,args.overwrite)
                    else:result=render_story(story,args.output,overwrite=args.overwrite,audio=args.audio)
            print(json.dumps(result,indent=2));return 1 if args.action=="batch" and any(x["state"]=="failed" for x in result["jobs"]) else 0
        if args.command=="experiments":
            from .experiments import run_jobs
            from .model import loads
            print(json.dumps(run_jobs(loads(Path(args.document).read_text(encoding="utf-8")),workers=args.workers,timeout=args.timeout),indent=2));return 0
        if args.command=="gpu-info":
            from .gpu import capabilities
            print(json.dumps(capabilities(),indent=2));return 0
        if args.command=="job-server":
            import os
            from .job_server import make_server
            with make_server(os.environ.get("AETHER_JOB_TOKEN"),args.port) as server:server.serve_forever()
            return 0
        if args.command=="verify-video":
            from .video import verify_render_manifest
            print(json.dumps(verify_render_manifest(args.video),indent=2));return 0
        project=load_project(args.project);design=compile_design(project)
        if args.command=="migrate":save_project(args.output,migrate_project(project),overwrite=args.overwrite);print(args.output);return 0
        if args.command=="inspect":
            signal=args.signal if "/" in args.signal else project["top_module"]+"/"+args.signal
            print(json.dumps(inspect_net(design,signal),indent=2));return 0
        if args.command=="cpu-debug":
            from .curriculum import debug
            print(json.dumps(debug(project,limit=args.limit,breakpoints=args.breakpoint,watchpoints=args.watch),indent=2));return 0
        if args.command=="cpu-run":
            from .cpu_extended import retirements
            print(json.dumps(list(retirements(project,args.limit)),indent=2));return 0
        if args.command=="cpu8-run":
            from .cpu8 import retirements
            print(json.dumps(list(retirements(project,args.limit)),indent=2));return 0
        if args.command=="validate":
            print(json.dumps({"design_hash":design.hash,"project_hash":project_hash(project),"layout_hash":layout_hash(project),"execution_hash":execution_hash(project),"nodes":len(design.nodes),"diagnostics":design.diagnostics}));return 0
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
            result=render_video(project,sim,output,fps=args.fps,frames=args.frames,width=args.width,height=args.height,theme=args.theme,module=args.module,instance_path=args.instance_path,overwrite=args.overwrite,audio=args.audio)
            print(json.dumps(result,indent=2));return 0
        if args.format=="atlas":
            from .atlas import export_atlas
            export_atlas(project,output,sim=sim,module=args.module,instance_path=args.instance_path,width=args.width,height=args.height,theme=args.theme,overwrite=args.overwrite);print(str(output));return 0
        if args.format=="scene-bundle":
            from .scene_bundle import export_scene_bundle
            export_scene_bundle(project,sim,output,module=args.module,instance_path=args.instance_path,width=args.width,height=args.height,theme=args.theme,overwrite=args.overwrite);print(str(output));return 0
        signals=args.signals.split(",") if getattr(args,"signals",None) else None
        if args.format in ("json","csv","vcd"):
            data=export_trace(sim,args.format,signals).encode()
        else:
            import io
            pic=waveform(sim,signals,width=args.width,height=args.height,theme=args.theme) if args.command=="waveform" else render_frame(project,sim,until,module=args.module,instance_path=args.instance_path,width=args.width,height=args.height,theme=args.theme)
            if args.format=="svg":data=svg(pic).encode()
            else:
                buf=io.BytesIO();raster(pic).save(buf,format="PNG");data=buf.getvalue()
        atomic_write(output,data,overwrite=args.overwrite)
        print(str(output));return 0
    except AssertionFailure as e:
        print(json.dumps({"pass":False,"code":"ASSERTION_FAILED","failures":e.failures}),file=sys.stderr);return 1
    except SimulationError as e:
        return failure(e.code,e,3,tick=e.tick,detail=e.detail)
    except (ValueError,KeyError,TypeError) as e:
        return failure("INVALID_INPUT",e,2)
    except (OSError,subprocess.SubprocessError) as e:
        return failure("DEPENDENCY_OR_IO",e,4)

if __name__=="__main__":
    raise SystemExit(main())
