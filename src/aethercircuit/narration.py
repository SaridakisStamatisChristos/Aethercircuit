"""Offline narration: optional Kokoro ONNX, eSpeak or supplied 16-bit PCM WAV.
No online services, downloads, shell invocation or project-controlled command paths.
"""
import array
import math
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from .model import keys,seq
from .logic import integer
from .storage import workspace_path,atomic_write
from .video import file_hash
from .presentation import srt
import io

RATE=24000

def capabilities():
    exe=shutil.which("espeak-ng") or shutil.which("espeak")
    return {"backend":"espeak","available":exe is not None,"path":exe,"fallback":"PCM WAV"}

def read_wav(path):
    if Path(path).stat().st_size>32*1024*1024:raise ValueError("audio cap")
    with wave.open(str(path),"rb") as f:
        rate=f.getframerate();n=f.getnframes();channels=f.getnchannels()
        if f.getsampwidth()!=2 or channels not in (1,2) or not 8000<=rate<=96000 or n>rate*300:raise ValueError("expected bounded 16-bit PCM")
        samples=array.array("h");samples.frombytes(f.readframes(n))
    if sys.byteorder!="little":samples.byteswap()
    mono=[sum(samples[i:i+channels])/channels/32768 for i in range(0,len(samples),channels)]
    if not mono:return []
    out=[]
    for j in range(len(mono)*RATE//rate):
        q,r=divmod(j*rate,RATE);out.append(mono[q]*(1-r/RATE)+mono[min(q+1,len(mono)-1)]*r/RATE)
    return out

def mix(document,root,path,*,overwrite=False):
    keys(document,("schema_version","fps","frames","segments"),("bed","bed_gain","backend","voice","speed","language"))
    if document["schema_version"]!=1 or document["fps"] not in (24,25,30,60):raise ValueError("audio version/fps")
    fps=document["fps"];frames=integer(document["frames"],1,18000,"frames")
    count=frames*RATE//fps
    if count>RATE*300:raise ValueError("audio duration cap")
    dst=[0.0]*count;captions=[];records=[];last=0
    default=document.get("backend","espeak");neural=None
    if default not in ("espeak","kokoro"):raise ValueError("unknown narration backend")
    if default!="kokoro" and any(k in document for k in ("voice","speed","language")):raise ValueError("voice settings require Kokoro")
    if default=="kokoro":
        from .kokoro_voice import voice_options
        voice_options(document.get("voice","af_heart"),document.get("speed",1.0),document.get("language"))
    def gain(x):
        if type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=2:raise ValueError("gain")
        return x
    if "bed" in document:
        data=read_wav(workspace_path(root,document["bed"]));g=gain(document.get("bed_gain",.2))
        for i,v in enumerate(data[:count]):dst[i]+=v*g
    for seg in seq(document["segments"],128):
        keys(seg,("start","end","text"),("wav","gain","backend","voice","speed","language"))
        start=integer(seg["start"],last,frames-1,"segment start");end=integer(seg["end"],start+1,frames,"segment end");last=end
        txt=seg["text"]
        if not isinstance(txt,str) or not 1<=len(txt)<=1000:raise ValueError("segment text")
        selected=seg.get("backend",default)
        if selected not in ("espeak","kokoro"):raise ValueError("unknown narration backend")
        if "wav" in seg and any(k in seg for k in ("backend","voice","speed","language")):raise ValueError("supplied WAV cannot specify a synthesis backend")
        if "wav" not in seg and selected!="kokoro" and any(k in seg for k in ("voice","speed","language")):raise ValueError("voice settings require Kokoro")
        if "wav" not in seg and selected=="kokoro":
            from .kokoro_voice import Voice,voice_options
            voice=seg.get("voice",document.get("voice","af_heart"))
            speed=seg.get("speed",document.get("speed",1.0))
            lang=seg.get("language",document.get("language"))
            voice,speed,lang=voice_options(voice,speed,lang)
            if neural is None:neural=Voice()
            data,record=neural.synth(txt,voice,speed,lang)
        else:
            with tempfile.TemporaryDirectory() as td:
                if "wav" in seg:
                    src=workspace_path(root,seg["wav"]);backend="supplied WAV"
                else:
                    exe=capabilities()["path"]
                    if not exe:raise OSError("offline eSpeak unavailable; install explicitly or supply WAV")
                    src=Path(td)/"speech.wav"
                    subprocess.run([exe,"-w",str(src),"--stdin"],input=txt.encode("utf-8"),capture_output=True,check=True,timeout=30)
                    backend=subprocess.check_output([exe,"--version"],timeout=10).decode(errors="replace").splitlines()[0]
                data=read_wav(src)
                record={"backend":backend,"source_sha256":file_hash(src)}
        records.append({"start":start,"end":end,"input_samples":len(data),**record})
        a,b=start*RATE//fps,end*RATE//fps;g=gain(seg.get("gain",1))
        if len(data)>b-a:raise ValueError("narration longer than declared segment; extend segment")
        for i,v in enumerate(data):dst[a+i]+=v*g
        captions.append({"start":start,"end":end,"text":txt.replace("\r"," ").replace("\n"," ")})
    peak=max(map(abs,dst),default=0);scale=min(1,.95/peak) if peak else 1
    pcm=array.array("h",(round(v*scale*32767) for v in dst))
    if sys.byteorder!="little":pcm.byteswap()
    out=io.BytesIO()
    with wave.open(out,"wb") as w:w.setparams((1,2,RATE,0,"NONE","not compressed"));w.writeframes(pcm.tobytes())
    path=Path(path);sub=path.with_suffix(".srt")
    if path.suffix.lower()!=".wav":raise ValueError("expected WAV")
    for p in (path,sub):
        if p.is_symlink() or p.exists() and not overwrite:raise FileExistsError(p)
    atomic_write(path,out.getvalue(),overwrite=overwrite);atomic_write(sub,srt({"captions":captions},fps).encode(),overwrite=overwrite)
    rms=math.sqrt(sum((v*scale)**2 for v in dst)/max(1,count))
    return {"sample_rate":RATE,"samples":count,"duration":count/RATE,"peak":peak*scale,"rms":rms,"gain_applied":scale,"segments":records,"sha256":file_hash(path)}
