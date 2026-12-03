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
from .geometry import geometry,auto_layout
from .storage import workspace_path,save_project,atomic_write
from .model import load_project,canonical,project_hash

def empty_project():
    return {"schema_version":1,"project_id":"untitled","name":"Untitled circuit","top_module":"main",
        "modules":[{"id":"main","ports":[],"instances":[],"nets":[]}],"layout":{"main":{"positions":{}}},
        "simulation":{"tick_unit":"ns"},"testbenches":[]}

def registry():
    result=[]
    defaults={"join":{"width":2,"parts":[1,1]},"clock":{"initial":"0","high":5,"low":5},"split":{"width":2,"hi":0,"lo":0}}
    for k in KINDS:
        p=defaults.get(k,{"width":1})
        result.append({"kind":k,"params":p,"ports":{n:{"width":v.width,"direction":v.direction} for n,v in ports(k,p).items()}})
    return result

class Conflict(ValueError):pass

class Studio:
    def __init__(self,workspace):
        self.workspace=Path(workspace).resolve()
        self.workspace.mkdir(parents=True,exist_ok=True)
        self.project=empty_project();self.revision=0;self.job=None;self.job_id=0
        self.undo=[];self.redo=[];self.filename=None;self.saved_revision=None
        self.recovery_path=self.workspace/".aether-recovery.json"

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
        self.revision+=1;self.undo=[];self.redo=[];self.filename=None;self.saved_revision=None;self.job=None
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
        return geometry(self.project,module)

    def start(self,rev,until,bench=None):
        self._check(rev);project=deepcopy(self.project);design=compile_design(project)
        b=indexed(project["testbenches"]).get(bench) if bench else None
        if bench and not b:raise ValueError("unknown bench")
        until=integer(until,0,design.config.get("max_tick",MAX_TICK),"until")
        sim=Simulator(design,expand_stimuli(b["stimuli"],b["until"]) if b else ())
        self.job_id+=1;self.job={"id":self.job_id,"revision":rev,"project":project,"sim":sim,"until":until,"state":"paused","error":None}
        return self.status()

    def status(self):
        if not self.job:return None
        j=self.job;s=j["sim"]
        return {"id":j["id"],"revision":j["revision"],"state":j["state"],"tick":s.tick,"until":j["until"],"events":s.events,"values":s.snapshot(),"diagnostics":s.diagnostics[-100:],"error":j["error"],"complete":s.complete,"settled":s.settled,"last_settled_tick":s.last_settled_tick}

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
        try:s=run_testbench(compile_design(project),b)
        except AssertionFailure as e:s=e.sim;failures=e.failures
        self.job_id+=1;self.job={"id":self.job_id,"revision":rev,"project":project,"sim":s,"until":b["until"],"state":"done","error":None}
        return {"pass":not failures,"failures":failures,"trace_hash":s.trace_hash(),"job":self.status()}

    def trace(self,signal,start,end):
        if not self.job:raise ValueError("no run")
        s=self.job["sim"];start=integer(start,0,s.tick,"start");end=integer(end,start,s.tick,"end")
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
                elif p=="/api/v1/history":data=state.history(b["revision"],b.get("redo",False))
                elif p=="/api/v1/new":data=state.new(b["revision"])
                elif p=="/api/v1/recover":data=state.recover(b["revision"])
                elif p=="/api/v1/save":data=state.save(b["name"],b["revision"])
                elif p=="/api/v1/open":data=state.open(b["name"],b["revision"])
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
                    data={"svg":svg(waveform(state.job["sim"],b.get("signals"),theme=b.get("theme","dark"),start=b.get("start",0),end=b.get("end")))}
                elif p=="/api/v1/preview":
                    vals=state.job["sim"].snapshot() if state.job and state.job["revision"]==state.revision else {}
                    data={"svg":svg(scene(state.project,vals,module=b["module"],theme=b.get("theme","dark")))}
                elif p=="/api/v1/export":
                    if not state.job:raise ValueError("no run")
                    data={"text":export_trace(state.job["sim"],b["format"],b.get("signals"))}
                else:self.reply(404,{"error":"not found"});return
                self.reply(200,data)
            except Conflict as e:self.reply(409,{"error":str(e)})
            except AssertionFailure as e:self.reply(422,{"error":"ASSERTION_FAILED","failures":e.failures})
            except (ValueError,KeyError,TypeError,OSError,SimulationError) as e:self.reply(400,{"error":str(e)})
    server=HTTPServer(("127.0.0.1",port),Handler)
    return server,state

def serve(workspace,port):
    server,_=make_server(workspace,port)
    print(f"AetherCircuit studio: http://127.0.0.1:{server.server_port}/",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
