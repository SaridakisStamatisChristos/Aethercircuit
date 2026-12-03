"""Versioned, trace-backed lesson timelines. All input is inert bounded data."""
from copy import deepcopy
from pathlib import Path
import math
from .model import keys,seq,loads,canonical,digest,design_hash,project_hash,load_project,indexed
from .logic import integer
from .storage import workspace_path,atomic_write
from .compiler import compile_design
from .sim import Simulator
from .lab import run_testbench,export_trace
from .presentation import validate_presentation,sample,sample_tracks
from .render import Scene,THEMES,render_frame,waveform,fit_text,svg

def read_document(path):
    path=Path(path)
    if path.stat().st_size>2*1024*1024:raise ValueError("story document cap")
    return loads(path.read_text(encoding="utf-8"))

def _text(x,n):
    if not isinstance(x,str) or not 1<=len(x)<=n:raise ValueError("invalid story text")
    return x

def _fraction(x):
    if type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1:raise ValueError("normalized coordinate")
    return x

def _keys(track,frames,kind):
    last=-1
    for k in seq(track,128):
        keys(k,("frame","x","y"),("visible",))
        f=integer(k["frame"],0,frames-1,"object frame")
        if f<=last:raise ValueError("object key ordering")
        last=f;_fraction(k["x"]);_fraction(k["y"])
        if type(k.get("visible",True)) is not bool:raise ValueError("visibility")
    if not track or track[0]["frame"]!=0:raise ValueError("object track requires frame zero")
    if kind not in ("callout","mask"):raise ValueError("unknown object")

def _position(track,frame):
    a=next(x for x in reversed(track) if x["frame"]<=frame)
    b=next((x for x in track if x["frame"]>frame),a)
    t=(frame-a["frame"])/max(1,b["frame"]-a["frame"])
    return a["x"]+(b["x"]-a["x"])*t,a["y"]+(b["y"]-a["y"])*t,a.get("visible",True)

def validate_story(doc):
    keys(doc,("schema_version","title","fps","width","height","scenes"),("audio",))
    if type(doc["schema_version"]) is not int or doc["schema_version"]!=1:raise ValueError("story schema version")
    _text(doc["title"],160)
    if doc["fps"] not in (24,25,30,60) or type(doc["fps"]) is not int:raise ValueError("story fps")
    for k in ("width","height"):
        if integer(doc[k],480,1920,k)%2:raise ValueError("even dimensions required")
    total=0
    for s in seq(doc["scenes"],32):
        keys(s,("kind","source","frames"),("bench","word_width","module","instance_path","theme","start","end","tracks","objects","waveform","caption"))
        if s["kind"] not in ("circuit","cpu","pipeline"):raise ValueError("story scene kind")
        _text(s["source"],240)
        n=integer(s["frames"],1,1800,"scene frames");total+=n
        if s.get("theme","dark") not in THEMES:raise ValueError("story theme")
        if s["kind"]=="pipeline" and any(k in s for k in ("bench","module","instance_path","waveform","tracks")):raise ValueError("pipeline is a cycle view, not a circuit")
        if s["kind"]=="cpu" and "bench" in s:raise ValueError("CPU trace uses reset and bounded retirements")
        if s["kind"]!="circuit" and s.get("word_width",16) not in (8,16):raise ValueError("word width")
        for k in ("start","end"):
            if k in s:integer(s[k],0,2**53-1,k)
        if "caption" in s:_text(s["caption"],110)
        p=s.get("tracks",{});validate_presentation(p)
        for k in ("captions","highlights","titles"):
            if any(x["end"]>n for x in p.get(k,[])):raise ValueError("track outside scene")
        for k in ("camera","labels"):
            if any(x["frame"]>=n for x in p.get(k,[])):raise ValueError("key outside scene")
        for obj in seq(s.get("objects",[]),32):
            keys(obj,("kind","keys"),("text","width","height"))
            _keys(obj["keys"],n,obj["kind"])
            if obj["kind"]=="callout":_text(obj.get("text"),100)
            else:
                if not 0<_fraction(obj.get("width"))<=1 or not 0<_fraction(obj.get("height"))<=1:raise ValueError("mask extent")
        if "waveform" in s:
            w=s["waveform"]
            if not isinstance(w,list) or not 1<=len(w)<=4 or any(not isinstance(x,str) for x in w):raise ValueError("waveform signals")
    if not 1<=total<=18000:raise ValueError("story frame cap")
    return total

class Story:
    def __init__(self,document,root):
        self.document=deepcopy(document);self.frames=validate_story(self.document);self.root=Path(root)
        self.width=document["width"];self.height=document["height"];self.fps=document["fps"]
        self.scenes=[];self.sources=[];self.offsets=[];offset=0
        for scene in self.document["scenes"]:
            path=workspace_path(self.root,scene["source"])
            if path.stat().st_size>4*1024*1024:raise ValueError("story source cap")
            if scene["kind"]=="circuit":
                p=load_project(path);b=indexed(p["testbenches"])[scene["bench"]];sim=run_testbench(compile_design(p),b)
                self._circuit(scene,p,sim)
            elif scene["kind"]=="cpu":
                from .cpu_extended import from_assembly,retirements
                p=from_assembly(path.read_text(encoding="utf-8"),scene.get("word_width",16))["project"]
                rows=list(retirements(p,256))
                if not rows or rows[-1]["halted"]!=1:raise ValueError("CPU lesson must halt in 256 instructions")
                sim=Simulator(compile_design(p),[{"tick":1,"driver":"main/rst","value":"0"}]).run(rows[-1]["tick"])
                self._circuit(scene,p,sim)
            else:
                from .isa import assemble
                from .pipeline import run_pipeline
                w=scene.get("word_width",16)
                a=assemble(path.read_text(encoding="utf-8"),w)
                report=run_pipeline(a["words"],w,max_cycles=1024)
                if report["status"]!="HALTED":raise ValueError("pipeline lesson must halt")
                self.scenes.append((scene,None,report))
                self.sources.append({"kind":"pipeline","hash":digest(report),"program_hash":report["program_hash"]})
            self.offsets.append(offset);offset+=scene["frames"]
        for s,p,t in self.scenes:
            until=t.tick if p is not None else len(t["timeline"])-1
            if not 0<=s.get("start",0)<=s.get("end",until)<=until:raise ValueError("scene interval outside trace")
        self.identity=digest({"story":self.document,"sources":self.sources})
    def _circuit(self,s,p,sim):
        if not sim.complete or not sim.settled:raise ValueError("incomplete story trace")
        for signal in s.get("waveform",[]):
            if signal not in sim.design.aliases:raise ValueError("unknown waveform signal "+signal)
        self.scenes.append((s,p,sim));self.sources.append({"kind":"circuit","design":design_hash(p),"project":project_hash(p),"trace":sim.trace_hash()})
    def at(self,frame):
        integer(frame,0,self.frames-1,"story frame")
        i=max(i for i,v in enumerate(self.offsets) if v<=frame)
        s,p,t=self.scenes[i];f=frame-self.offsets[i]
        end=s.get("end",t.tick if p is not None else len(t["timeline"])-1);start=s.get("start",0)
        tick=start+f*(end-start)//max(1,s["frames"]-1)
        return i,f,tick,s,p,t
    def captions(self):
        rows=[]
        for offset,(s,_,_) in zip(self.offsets,self.scenes):
            for c in s.get("tracks",{}).get("captions",[]) or ([{"start":0,"end":s["frames"],"text":s["caption"]}] if "caption" in s else []):
                rows.append({**c,"start":c["start"]+offset,"end":c["end"]+offset})
        return rows
    def picture(self,frame):
        i,f,tick,s,p,t=self.at(frame);theme=s.get("theme","dark")
        bg,panel,ink,hi,lo,xc,zc=THEMES[theme];w,h=self.width,self.height
        camera,caption=sample(s.get("tracks",{}),f);caption=caption or s.get("caption","")
        if p is not None:
            wh=max(240,int(h*.34)) if s.get("waveform") else 0
            pic=render_frame(p,t,tick,module=s.get("module"),instance_path=s.get("instance_path"),theme=theme,width=w,height=h-wh,caption=caption,camera=camera,tracks=sample_tracks(s.get("tracks",{}),f))
            if wh:
                wave=waveform(t,s["waveform"],width=w,height=wh,theme=theme,cursor=tick)
                y=h-wh;pic.rect(0,y,w,wh,bg,bg,0)
                for item in wave.items:
                    a=list(item);a[2]+=y
                    if a[0]=="line":a[4]+=y
                    pic.items.append(tuple(a))
                pic.height=h
        else:
            row=t["timeline"][tick];pic=Scene(w,h,bg,[])
            pic.text(24,22,fit_text(self.document["title"],w-48,24),ink,24)
            pic.text(24,58,"PIPELINE / cycle "+str(row["cycle"]),hi,18)
            for j,k in enumerate(("F","X","R")):
                x=24;y=110+j*max(70,(h-230)/3);ww=w-48;hh=max(55,(h-240)/3-10)
                pic.rect(x,y,ww,hh,panel,hi if row[k] is not None else lo,2)
                pic.text(x+12,y+10,{"F":"FETCH","X":"EXECUTE","R":"RETIRE"}[k],hi,18)
                pic.text(x+12,y+35,"Bubble" if row[k] is None else "PC "+str(row[k]),ink,16)
            events=" / ".join(next(iter(e)).replace("_"," ") for e in row["events"])
            pic.text(24,h-76,fit_text(events or "Ordered execution",w-48,15),xc,15)
            pic.text(24,h-44,fit_text(caption,w-48,14),ink,14)
        # Presentation-only overlays, never mutate project or simulation.
        for obj in s.get("objects",[]):
            x,y,visible=_position(obj["keys"],f)
            if not visible:continue
            if obj["kind"]=="mask":pic.rect(x*w,y*h,min(obj["width"],1-x)*w,min(obj["height"],1-y)*h,bg,bg,0)
            else:
                ow=min(w*.7,w-x*w-8)
                if ow>30:
                    pic.rect(x*w,y*h,ow,min(42,h-y*h),panel,hi,1)
                    pic.text(x*w+6,y*h+8,fit_text(obj["text"],ow-12,14),ink,14)
        return pic
    def trace_payload(self,index):
        _,p,t=self.scenes[index]
        return export_trace(t,"json").encode() if p is not None else canonical(t)

def save_story(path,document,root,overwrite=False):
    story=Story(document,root);atomic_write(path,canonical(document)+b"\n",overwrite=overwrite);return story.identity
