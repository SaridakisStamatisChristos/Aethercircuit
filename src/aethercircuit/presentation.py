"""Declarative bounded camera and caption tracks, independent of simulation."""
from .model import keys,seq
from .logic import integer
import math

def validate_presentation(p):
    keys(p,(),("camera","captions"))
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
