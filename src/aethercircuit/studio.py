"""Loopback-only studio API. Cooperative jobs own immutable project revisions."""
from copy import deepcopy
from http.server import HTTPServer,BaseHTTPRequestHandler
from importlib.resources import files
from pathlib import Path
import json
import secrets
from urllib.parse import urlparse
from .model import validate_project,loads,indexed,digest,MAX_BYTES,MAX_TICK,expand_stimuli
from .compiler import compile_design
from .components import KINDS,ports
from .sim import Simulator,SimulationError
from .lab import export_trace,run_testbench,AssertionFailure
from .logic import integer
from .render import svg,scene,waveform
from .geometry import geometry,auto_layout,instance_paths
from .export_jobs import ExportJobs
from .examples import catalog,get_example
from .storage import workspace_path,save_project,atomic_write
from .model import load_project,canonical,project_hash

def empty_project():
    return {"schema_version":1,"project_id":"untitled","name":"Untitled circuit","top_module":"main",
        "modules":[{"id":"main","ports":[],"instances":[],"nets":[]}],"layout":{"main":{"positions":{}}},
        "simulation":{"tick_unit":"ns"},"testbenches":[]}

def registry():
    result=[]
    categories={"Sources":("switch","constant","clock"),"Gates":("not","buf","wire","and","or","xor","nand","nor","xnor","mux","tri"),"Bus":("split","join","resize","decoder","encoder","compare","zero_detect"),"Arithmetic":("half_adder","full_adder","add","sub","increment","shl","shr","alu"),"Memory":("ram","rom"),"Sequential":("dff","register","counter","latch"),"Indicators":("probe","led")}
    defaults={"join":{"width":2,"parts":[1,1]},"clock":{"initial":"0","high":5,"low":5},"split":{"width":2,"hi":0,"lo":0}}
    for k in KINDS:
        p=defaults.get(k,{"width":1})
        result.append({"kind":k,"category":next(c for c,ks in categories.items() if k in ks),"params":p,"ports":{n:{"width":v.width,"direction":v.direction} for n,v in ports(k,p).items()}})
    return result

class Conflict(ValueError):pass

class Studio:
    def __init__(self,workspace):
        self.workspace=Path(workspace).resolve()
        self.workspace.mkdir(parents=True,exist_ok=True)
        self.project=empty_project();self.revision=0;self.job=None;self.job_id=0
        self.undo=[];self.redo=[];self.filename=None;self.saved_revision=None
        self.recovery_path=self.workspace/".aether-recovery.json"
        self.exports=ExportJobs();self.run_history=[]

    def _recoverable(self):
        return self.recovery_path.is_file() and not self.recovery_path.is_symlink()

    def _checkpoint(self):
        atomic_write(self.recovery_path,canonical(self.project))

    def _history_push(self,stack,p):
        stack.append(deepcopy(p))
        while len(stack)>100 or sum(len(canonical(x)) for x in stack)>32*1024*1024:
            stack.pop(0)

    def recover(self,rev):
        self._check(rev)
        if not self._recoverable():raise ValueError("no recovery checkpoint")
        p=load_project(self.recovery_path)
        self.new(rev,p)
        self._checkpoint()
        return self.snapshot()

    def _check(self,rev):
        if type(rev) is not int or rev!=self.revision:raise Conflict("STALE_REVISION")

    def snapshot(self):
        return {"project":self.project,"revision":self.revision,"filename":self.filename,
                "saved_revision":self.saved_revision,"recovery_available":self._recoverable(),"job":self.status()}

    def edit(self,p,rev):
        self._check(rev);validate_project(p)
        atomic_write(self.recovery_path,canonical(p))
        self._history_push(self.undo,self.project);self.redo=[]
        self.project=deepcopy(p);self.revision+=1
        return self.snapshot()

    def history(self,rev,redo=False):
        self._check(rev);a,b=(self.redo,self.undo) if redo else (self.undo,self.redo)
        if a:
            atomic_write(self.recovery_path,canonical(a[-1]));self._history_push(b,self.project);self.project=a.pop();self.revision+=1
        return self.snapshot()

    def new(self,rev,p=None):
        self._check(rev);candidate=deepcopy(p if p is not None else empty_project());validate_project(candidate)
        self.project=candidate
        self._remember_run();self.revision+=1;self.undo=[];self.redo=[];self.filename=None;self.saved_revision=None;self.job=None
        self.recovery_path.unlink(missing_ok=True)
        return self.snapshot()

    def save(self,name,rev):
        self._check(rev);p=workspace_path(self.workspace,name)
        if not name.endswith(".acircuit.json"):raise ValueError("expected .acircuit.json")
        # A newly selected existing file is never silently overwritten.
        if p.exists() and self.filename!=name:raise Conflict("FILE_EXISTS")
        if self.filename==name and (not p.exists() or self.saved_revision!=project_hash(load_project(p))):raise Conflict("FILE_CHANGED_ON_DISK")
        self.saved_revision=save_project(p,self.project,self.saved_revision if p.exists() else None,overwrite=p.exists());self.filename=name
        self.recovery_path.unlink(missing_ok=True)
        return self.snapshot()

    def open(self,name,rev):
        p=load_project(workspace_path(self.workspace,name));self.new(rev,p)
        self.filename=name;self.saved_revision=project_hash(p);return self.snapshot()

    def geometry(self,module):
        return {**geometry(self.project,module),"contexts":instance_paths(self.project,module)}

    def _remember_run(self):
        if self.job:
            j=self.job;s=j["sim"]
            self.run_history.append({"id":j["id"],"revision":j["revision"],"name":j["project"]["name"],"state":j["state"],"tick":s.tick,"events":s.events})
            self.run_history=self.run_history[-20:]

    def _ui_design(self,project):
        d=compile_design(project)
        if len(d.aliases)>20000 or sum(d.widths[n] for n in d.aliases.values())>2*1024*1024:
            raise ValueError("studio live-state cap; use headless CLI for this design")
        return d

    def load_example(self,rev,name):
        p=get_example(name);self.new(rev,p);self._checkpoint();return self.snapshot()

    def start(self,rev,until,bench=None):
        self._check(rev);project=deepcopy(self.project);design=self._ui_design(project)
        b=indexed(project["testbenches"]).get(bench) if bench else None
        if bench and not b:raise ValueError("unknown bench")
        until=integer(until,0,design.config.get("max_tick",MAX_TICK),"until")
        sim=Simulator(design,expand_stimuli(b["stimuli"],b["until"]) if b else ())
        self._remember_run();self.job_id+=1;self.job={"id":self.job_id,"revision":rev,"project":project,"sim":sim,"until":until,"state":"paused","error":None}
        return self.status()

    def status(self):
        if not self.job:return None
        j=self.job;s=j["sim"]
        return {"id":j["id"],"revision":j["revision"],"state":j["state"],"tick":s.tick,"until":j["until"],"events":s.events,"values":s.snapshot(),"diagnostics":s.diagnostics[-100:],"error":j["error"],"complete":s.complete,"settled":s.settled,"last_settled_tick":s.last_settled_tick,"history":list(self.run_history)}

    def action(self,id,action):
        if not self.job or id!=self.job["id"]:raise Conflict("STALE_JOB")
        j=self.job;s=j["sim"]
        if action=="cancel":
            if j["state"]!="done":s.cancel();j["state"]="cancelled"
            return self.status()
        if action=="pause":
            if j["state"]=="running":j["state"]="paused"
            return self.status()
        if j["state"] in ("done","cancelled","failed"):return self.status()
        if action=="resume":j["state"]="running";return self.status()
        if action=="advance" and j["state"]!="running":return self.status()
        if action not in ("advance","step","delta","clock"):raise ValueError("unknown job action")
        try:
            if action=="clock":
                j["state"]="paused" if s.step_clock(j["until"]) else "done"
            elif action=="delta":
                if s.queue_initial or s.queue and s.queue[0][0]<=j["until"]:s.step_delta()
                j["state"]="paused"
            else:
                for _ in range(128 if action=="advance" else 1):
                    if s.queue_initial or s.queue and s.queue[0][0]<=j["until"]:s.step()
                    else:s.run(j["until"]);j["state"]="done";break
                if action=="step" and j["state"]!="done":j["state"]="paused"
        except SimulationError as e:
            j["state"]="failed";j["error"]=str(e)
        return self.status()

    def test_bench(self,rev,bench):
        self._check(rev);project=deepcopy(self.project);b=indexed(project["testbenches"])[bench]
        failures=[]
        try:s=run_testbench(self._ui_design(project),b)
        except AssertionFailure as e:s=e.sim;failures=e.failures
        self._remember_run();self.job_id+=1;self.job={"id":self.job_id,"revision":rev,"project":project,"sim":s,"until":b["until"],"state":"done","error":None}
        return {"pass":not failures,"failures":failures,"trace_hash":s.trace_hash(),"job":self.status()}

    def set_switch(self,id,driver,value,tick):
        if not self.job or id!=self.job["id"] or self.job["revision"]!=self.revision:raise Conflict("STALE_JOB")
        j=self.job
        if j["state"] not in ("running","paused"):raise ValueError("run not active")
        integer(tick,j["sim"].tick+1,j["until"],"stimulus tick")
        try:j["sim"].set_switch(driver,value,tick)
        except SimulationError as e:j["state"]="failed";j["error"]=str(e);raise
        return self.status()

    def trace_next(self,signal,tick,direction):
        if not self.job:raise ValueError("no run")
        s=self.job["sim"];integer(tick,0,max(0,s.last_settled_tick),"cursor tick")
        return s.next_change(signal,tick,direction)

    def export_start(self,rev,options):
        from .model import keys
        from .render import raster,render_frame
        from .video import render_video
        import io
        self._check(rev);keys(options,("name","format"),("module","instance_path","theme","width","height","frames","fps","audio","overwrite"))
        fmt=options["format"];name=options["name"]
        if fmt not in ("svg","png","mp4","atlas") or not isinstance(name,str) or not name.endswith(".zip" if fmt=="atlas" else "."+fmt):raise ValueError("invalid export filename/format")
        target=workspace_path(self.workspace,name)
        overwrite=options.get("overwrite",False)
        if type(overwrite) is not bool:raise ValueError("overwrite must be boolean")
        if target.exists() and not overwrite:raise FileExistsError(target)
        project=deepcopy(self.project);module=options.get("module",project["top_module"]);theme=options.get("theme","dark")
        instance_path=options.get("instance_path")
        width=integer(options.get("width",1280),320,3840,"width");height=integer(options.get("height",720),240,2160,"height")
        job=self.job if self.job and self.job["revision"]==rev else None
        sim=job["sim"] if job and job["state"]=="done" and job["sim"].complete else None
        if fmt=="mp4" and sim is None:raise ValueError("complete a run before video export")
        audio=workspace_path(self.workspace,options["audio"]) if options.get("audio") else None
        def task(cancel):
            if cancel():raise RuntimeError("CANCELLED")
            if fmt=="atlas":
                from .atlas import export_atlas
                return export_atlas(project,target,sim=sim,module=module,instance_path=instance_path,width=width,height=height,theme=theme,overwrite=overwrite,cancel=cancel)
            if fmt=="mp4":return render_video(project,sim,target,width=width,height=height,theme=theme,module=module,instance_path=instance_path,fps=options.get("fps",24),frames=options.get("frames",48),audio=audio,overwrite=overwrite,cancel=cancel)
            pic=render_frame(project,sim,sim.tick,width=width,height=height,theme=theme,module=module,instance_path=instance_path) if sim else scene(project,width=width,height=height,theme=theme,module=module,instance_path=instance_path)
            if fmt=="svg":data=svg(pic).encode()
            else:
                buf=io.BytesIO();raster(pic).save(buf,format="PNG");data=buf.getvalue()
            if cancel():raise RuntimeError("CANCELLED")
            atomic_write(target,data,overwrite=overwrite)
            return {"bytes":len(data),"path":name}
        return self.exports.start(rev,name,task)

    def trace(self,signal,start,end):
        if not self.job:raise ValueError("no run")
        s=self.job["sim"];start=integer(start,0,s.last_settled_tick,"start");end=integer(end,start,s.last_settled_tick,"end")
        if signal not in s.design.aliases:raise ValueError("unknown signal")
        net=s.design.aliases[signal]
        changes=[{"tick":x.tick,"delta":x.delta,"value":x.new} for x in s.trace_window(signal,start,end,limit=20000)]
        return {"initial":s.value_at(signal,start),"changes":changes,"value":s.value_at(signal,end),"settled":s.settled}

def make_server(workspace,port=8765):
    state=Studio(workspace);token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(15)
        def log_message(self,*args):pass
        def reply(self,status,data,mime="application/json"):
            if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
            self.send_response(status);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Referrer-Policy","no-referrer");self.end_headers();self.wfile.write(data)
        def guard(self,api=False):
            host=f"127.0.0.1:{self.server.server_port}";origin=self.headers.get("Origin")
            if self.headers.get("Host")!=host or origin not in (None,"http://"+host):
                self.reply(403,{"error":"untrusted host or origin"});return False
            if api and not secrets.compare_digest(self.headers.get("X-Aether-Token",""),token):
                self.reply(403,{"error":"invalid session token"});return False
            return True
        def do_GET(self):
            path=urlparse(self.path).path
            if not self.guard(path.startswith("/api/")):return
            if path in ("/","/app.js","/style.css"):
                name={"/":"index.html","/app.js":"app.js","/style.css":"style.css"}[path]
                data=files("aethercircuit").joinpath("web",name).read_bytes()
                if path=="/":data=data.replace(b"SESSION_TOKEN",token.encode())
                self.reply(200,data,{"/":"text/html; charset=utf-8","/app.js":"text/javascript; charset=utf-8","/style.css":"text/css; charset=utf-8"}[path]);return
            if path=="/api/v1/project":self.reply(200,state.snapshot());return
            if path=="/api/v1/registry":self.reply(200,registry());return
            if path=="/api/v1/examples":
                try:self.reply(200,catalog())
                except (ValueError,OSError) as e:self.reply(400,{"error":str(e)})
                return
            if path=="/api/v1/export-status":self.reply(200,state.exports.status());return
            if path=="/api/v1/files":
                self.reply(200,sorted(x.name for x in state.workspace.glob("*.acircuit.json") if x.is_file() and not x.is_symlink()));return
            self.reply(404,{"error":"not found"})
        def do_POST(self):
            if not self.guard(True):return
            try:
                if self.headers.get_content_type()!="application/json":raise ValueError("JSON required")
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=MAX_BYTES:raise ValueError("invalid body size")
                b=loads(self.rfile.read(size).decode("utf-8"));p=urlparse(self.path).path
                if p=="/api/v1/edit":data=state.edit(b["project"],b["revision"])
                elif p=="/api/v1/story-preview":
                    from .story import Story
                    state._check(b["revision"]);s=Story(b["document"],state.workspace)
                    frame=integer(b["frame"],0,s.frames-1,"frame")
                    data={"svg":svg(s.picture(frame)),"frames":s.frames,"identity":s.identity,"scene":s.at(frame)[0],"tick":s.at(frame)[2]}
                elif p=="/api/v1/story-save":
                    from .story import save_story
                    state._check(b["revision"]);target=workspace_path(state.workspace,b["name"])
                    if not target.name.endswith(".story.json"):raise ValueError("expected .story.json")
                    data={"identity":save_story(target,b["document"],state.workspace)}
                elif p=="/api/v1/story-open":
                    from .story import Story,read_document
                    state._check(b["revision"]);target=workspace_path(state.workspace,b["name"])
                    if not target.name.endswith(".story.json"):raise ValueError("expected .story.json")
                    doc=read_document(target);s=Story(doc,state.workspace);data={"document":doc,"identity":s.identity,"frames":s.frames}
                elif p=="/api/v1/analog-run":
                    from .analog import dc,transient,ac
                    from .analog_plot import plot,schematic
                    state._check(b["revision"]);q=b["project"];opts=b["options"];mode=opts["mode"]
                    # Interactive limits keep the single-owner server responsive.
                    if mode=="dc":result=dc(q)
                    elif mode=="transient":result=transient(q,opts["dt_s"],integer(opts["steps"],1,1000,"studio step cap"))
                    elif mode=="ac":
                        if len(opts["frequencies"])>128:raise ValueError("studio frequency cap")
                        result=ac(q,opts["frequencies"],opts.get("output"),opts.get("reference"))
                    else:raise ValueError("unknown analog mode")
                    data={"result":result,"schematic":svg(schematic(q,theme=b.get("theme","dark")))}
                    if mode!="dc":data["plot"]=svg(plot(result,opts.get("signal"),quantity=opts.get("quantity","voltage"),theme=b.get("theme","dark")))
                elif p=="/api/v1/hdl-import":
                    from .hdl import import_verilog
                    state._check(b["revision"]);result=import_verilog(b["source"],b.get("top"));data={"state":state.edit(result["project"],b["revision"]),"source_map":result["source_map"]}
                elif p=="/api/v1/hdl-export":
                    from .hdl import export_verilog
                    state._check(b["revision"]);data=export_verilog(state.project)
                elif p=="/api/v1/expression":
                    from .synthesis import synthesize
                    state._check(b["revision"]);data=state.edit(synthesize(b["expression"],b["variables"]),b["revision"])
                elif p=="/api/v1/history":data=state.history(b["revision"],b.get("redo",False))
                elif p=="/api/v1/new":data=state.new(b["revision"])
                elif p=="/api/v1/recover":data=state.recover(b["revision"])
                elif p=="/api/v1/save":data=state.save(b["name"],b["revision"])
                elif p=="/api/v1/open":data=state.open(b["name"],b["revision"])
                elif p=="/api/v1/example":data=state.load_example(b["revision"],b["name"])
                elif p=="/api/v1/switch":data=state.set_switch(b["id"],b["driver"],b["value"],b["tick"])
                elif p=="/api/v1/trace-next":data=state.trace_next(b["signal"],b["tick"],b["direction"])
                elif p=="/api/v1/export-start":data=state.export_start(b["revision"],b["options"])
                elif p=="/api/v1/export-cancel":data=state.exports.cancel(b["id"])
                elif p=="/api/v1/geometry":data=state.geometry(b["module"])
                elif p=="/api/v1/auto-layout":
                    state._check(b["revision"]);q=deepcopy(state.project);mid=b["module"]
                    q["layout"].setdefault(mid,{"positions":{}})["positions"]=auto_layout(q,mid)
                    q["layout"][mid].pop("routes",None);data=state.edit(q,b["revision"])
                elif p=="/api/v1/validate":
                    d=compile_design(state.project);data={"hash":d.hash,"diagnostics":d.diagnostics}
                elif p=="/api/v1/start":data=state.start(b["revision"],b["until"],b.get("bench"))
                elif p=="/api/v1/job":data=state.action(b["id"],b["action"])
                elif p=="/api/v1/trace":data=state.trace(b["signal"],b["start"],b["end"])
                elif p=="/api/v1/bench":
                    data=state.test_bench(b["revision"],b["bench"])
                elif p=="/api/v1/waveform":
                    if not state.job:raise ValueError("no run")
                    data={"svg":svg(waveform(state.job["sim"],b.get("signals"),theme=b.get("theme","dark"),start=b.get("start",0),end=b.get("end"),cursor=b.get("cursor")))}
                elif p=="/api/v1/preview":
                    vals=state.job["sim"].snapshot() if state.job and state.job["revision"]==state.revision else {}
                    data={"svg":svg(scene(state.project,vals,module=b["module"],theme=b.get("theme","dark"),instance_path=b.get("instance_path")))}
                elif p=="/api/v1/export":
                    if not state.job:raise ValueError("no run")
                    data={"text":export_trace(state.job["sim"],b["format"],b.get("signals"))}
                else:self.reply(404,{"error":"not found"});return
                self.reply(200,data)
            except Conflict as e:self.reply(409,{"error":str(e)})
            except AssertionFailure as e:self.reply(422,{"error":"ASSERTION_FAILED","failures":e.failures})
            except (ValueError,KeyError,TypeError,OSError,SimulationError) as e:self.reply(400,{"error":str(e)})
    class LocalServer(HTTPServer):
        def server_close(self):
            state.exports.close();super().server_close()
    server=LocalServer(("127.0.0.1",port),Handler)
    return server,state

def serve(workspace,port):
    server,_=make_server(workspace,port)
    print(f"AetherCircuit studio: http://127.0.0.1:{server.server_port}/",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
