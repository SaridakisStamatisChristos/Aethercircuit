"""Declarative bounded camera and caption tracks, independent of simulation."""
from .model import keys,seq
from .logic import integer
import math

def validate_presentation(p):
    keys(p,(),("camera","captions","highlights","labels","titles"))
    for k in seq(p.get("highlights",[]),256):
        keys(k,("start","end","net"));start=integer(k["start"],0,17999,"highlight start");integer(k["end"],start+1,18000,"highlight end")
        if not isinstance(k["net"],str) or not 1<=len(k["net"])<=260:raise ValueError("invalid highlight net")
    last=-1
    for k in seq(p.get("labels",[]),256):
        keys(k,("frame","net","visible"));t=integer(k["frame"],0,17999,"label frame")
        if t<last or not isinstance(k["net"],str) or not 1<=len(k["net"])<=260 or type(k["visible"]) is not bool:raise ValueError("invalid label key")
        last=t
    last=-1
    for k in seq(p.get("titles",[]),64):
        keys(k,("start","end","text"),("subtitle",));t=integer(k["start"],0,17999,"title start");end=integer(k["end"],t+1,18000,"title end")
        if t<last or any(not isinstance(k.get(a,""),str) or len(k.get(a,""))>160 for a in ("text","subtitle")):raise ValueError("invalid title card")
        last=end
    previous=-1
    for k in seq(p.get("camera",[]),256):
        keys(k,("frame","x","y","zoom"),("ease",))
        t=integer(k["frame"],0,18000,"frame")
        if t<=previous:raise ValueError("camera keys must increase")
        previous=t
        for key in ("x","y","zoom"):
            v=k[key]
            if type(v) not in (float,int) or not math.isfinite(v) or not (-1000000<=v<=1000000):raise ValueError("invalid camera value")
        if not 0.1<=k["zoom"]<=8 or k.get("ease","linear") not in ("linear","smooth"):raise ValueError("invalid camera")
    previous=-1
    for k in seq(p.get("captions",[]),256):
        keys(k,("start","end","text"))
        start=integer(k["start"],0,18000,"caption start");end=integer(k["end"],start+1,18000,"caption end")
        if start<previous:raise ValueError("overlapping or unordered captions")
        previous=end
        if not isinstance(k["text"],str) or len(k["text"])>110:raise ValueError("invalid caption text")

def sample(p,frame):
    track=p.get("camera",[]);camera=None
    if track:
        left=next((x for x in reversed(track) if x["frame"]<=frame),track[0])
        right=next((x for x in track if x["frame"]>frame),left)
        t=max(0,min(1,(frame-left["frame"])/max(1,right["frame"]-left["frame"])))
        if left.get("ease")=="smooth":t=t*t*(3-2*t)
        camera={k:left[k]+(right[k]-left[k])*t for k in ("x","y","zoom")}
    caption=next((x["text"] for x in p.get("captions",[]) if x["start"]<=frame<x["end"]),"")
    return camera,caption

def srt(p,fps):
    def time(frame):
        ms=frame*1000//fps
        h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    return "\n".join(f"{i}\n{time(c['start'])} --> {time(c['end'])}\n{c['text']}\n" for i,c in enumerate(p.get("captions",[]),1))


def sample_tracks(p,frame):
    labels={}
    for k in p.get("labels",[]):
        if k["frame"]<=frame:labels[k["net"]]=k["visible"]
    return {"labels":labels,"highlights":sorted({k["net"] for k in p.get("highlights",[]) if k["start"]<=frame<k["end"]}),
            "title":next((k for k in p.get("titles",[]) if k["start"]<=frame<k["end"]),None)}

def sample_tick(frame,frames,until):
    integer(frames,1,18000,"frames");integer(frame,0,frames-1,"frame");integer(until,0,2**53-1,"until")
    return frame*until//max(1,frames-1)
