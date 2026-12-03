"""Bounded story rendering, verified publication, inert asset exchange and batch resume."""
import hashlib
import io
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
from .model import canonical,digest,keys,seq
from .storage import atomic_write,workspace_path
from .story import Story,read_document
from .render import raster,svg
from .presentation import srt
from .video import file_hash,probe,publish_render,verify_render_manifest,check_cancel,wait_process,temp_path,renderer_fingerprint

def fingerprint():
    root=Path(__file__).parent
    return digest({"base":renderer_fingerprint(),**{k:file_hash(root/k) for k in ("story.py","story_video.py","narration.py")}})

def render_story(story,path,*,overwrite=False,cancel=None,audio=None):
    path=Path(path)
    if path.suffix.lower()!=".mp4":raise ValueError("expected mp4")
    path.parent.mkdir(parents=True,exist_ok=True)
    for p in (path,path.with_suffix(".manifest.json"),path.with_suffix(".srt")):
        if p.is_symlink() or p.exists() and not overwrite:raise FileExistsError(p)
    raw=temp_path(path.parent,".mp4");final=temp_path(path.parent,".mp4")
    try:
        cmd=["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{story.width}x{story.height}","-r",str(story.fps),"-i","pipe:0","-an","-c:v","libx264","-pix_fmt","yuv420p","-threads","2",str(raw)]
        with tempfile.TemporaryFile() as err:
            p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=err)
            try:
                for k in range(story.frames):
                    check_cancel(cancel);p.stdin.write(raster(story.picture(k)).tobytes())
                p.stdin.close();wait_process(p,cancel)
            finally:
                if p.poll() is None:p.kill();p.wait()
                if not p.stdin.closed:p.stdin.close()
        result=raw;audio_record=None
        if audio is not None:
            audio=Path(audio).resolve(strict=True)
            if audio.suffix.lower()!=".wav" or audio.stat().st_size>128*1024*1024:raise ValueError("expected bounded PCM WAV")
            with tempfile.TemporaryFile() as err:
                p=subprocess.Popen(["ffmpeg","-v","error","-y","-i",str(raw),"-i",str(audio),"-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-af","apad","-t",format(story.frames/story.fps,".9f"),str(final)],stderr=err)
                try:wait_process(p,cancel)
                finally:
                    if p.poll() is None:p.kill();p.wait()
            result=final
            a=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","a:0","-show_entries","stream=duration,codec_name","-of","json",str(result)],timeout=30))["streams"][0]
            if abs(float(a["duration"])-story.frames/story.fps)>.08:raise ValueError("audio alignment")
            audio_record={"sha256":file_hash(audio),"stream":a}
        st=probe(result)
        if (st["width"],st["height"],int(st["nb_read_frames"]),st["r_frame_rate"],st["codec_name"])!=(story.width,story.height,story.frames,f"{story.fps}/1","h264"):raise ValueError("story stream mismatch")
        meta={"story_hash":story.identity,"renderer":fingerprint(),"sha256":file_hash(result),"sources":story.sources,"stream":st,"frames":story.frames,"fps":story.fps,"audio":audio_record}
        check_cancel(cancel)
        return publish_render(path,result,meta,srt({"captions":story.captions()},story.fps).encode() if story.captions() else None,overwrite)
    finally:
        raw.unlink(missing_ok=True);final.unlink(missing_ok=True)

def export_assets(story,path,overwrite=False):
    if story.frames>240:raise ValueError("asset image sequence cap 240 frames")
    payload={"story.json":canonical(story.document),"timed-overlays.json":canonical(story.captions())}
    for i in range(len(story.scenes)):payload[f"traces/{i:02}.json"]=story.trace_payload(i)
    for k in range(story.frames):
        pic=story.picture(k);buf=io.BytesIO();raster(pic).save(buf,format="PNG")
        payload[f"frames/{k:05}.png"]=buf.getvalue()
        if k in story.offsets:payload[f"scenes/{k:05}.svg"]=svg(pic).encode()
        if sum(map(len,payload.values()))>64*1024*1024:raise ValueError("asset cap")
    meta={"schema_version":1,"format":"aether-story-assets","story_hash":story.identity,"fps":story.fps,"width":story.width,"height":story.height,"frames":story.frames,"sources":story.sources,"files":{k:hashlib.sha256(v).hexdigest() for k,v in sorted(payload.items())}}
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for k,v in sorted({**payload,"manifest.json":canonical(meta)}.items()):
            info=zipfile.ZipInfo(k,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,v)
    atomic_write(path,buf.getvalue(),overwrite=overwrite);return meta

def verify_assets(path):
    with zipfile.ZipFile(path) as z:
        info=z.infolist();names=[i.filename for i in info]
        if len(info)>310 or len(names)!=len(set(names)) or sum(i.file_size for i in info)>65*1024*1024:raise ValueError("asset archive cap")
        if any(not re.fullmatch(r"(manifest\.json|story\.json|timed-overlays\.json|traces/[0-9]{2}\.json|frames/[0-9]{5}\.png|scenes/[0-9]{5}\.svg)",n) for n in names):raise ValueError("unknown asset member")
        m=json.loads(z.read("manifest.json"))
        if m["schema_version"]!=1 or m["format"]!="aether-story-assets" or set(m["files"])!=set(names)-{"manifest.json"}:raise ValueError("manifest mismatch")
        if any(hashlib.sha256(z.read(k)).hexdigest()!=v for k,v in m["files"].items()):raise ValueError("asset digest mismatch")
        if {n for n in names if n.startswith("frames/")}!={f"frames/{k:05}.png" for k in range(m["frames"])}:raise ValueError("sequence incomplete")
        return m

def batch(document,root,output,*,resume=False):
    keys(document,("schema_version","jobs"))
    if document["schema_version"]!=1:raise ValueError("batch version")
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    rows=[];names=set()
    jobs=seq(document["jobs"],64)
    for job in jobs:
        keys(job,("id","story"))
        name=job["id"]
        if not isinstance(name,str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}",name) or name in names:raise ValueError("invalid/duplicate job id")
        names.add(name)
    for job in jobs:
        path=workspace_path(output,job["id"]+".mp4")
        try:
            s=Story(read_document(workspace_path(root,job["story"])),root)
            if path.exists() and resume:
                m=verify_render_manifest(path)
                if m.get("story_hash")!=s.identity or m.get("renderer")!=fingerprint() or m.get("audio") is not None:raise ValueError("resume identity mismatch")
                state="reused"
            else:m=render_story(s,path);state="rendered"
            rows.append({"id":job["id"],"state":state,"sha256":m["sha256"],"story_hash":s.identity})
        except (ValueError,OSError,RuntimeError,KeyError,subprocess.SubprocessError) as e:
            rows.append({"id":job["id"],"state":"failed","error":str(e)})
    audit={"schema_version":1,"batch_hash":digest(document),"jobs":rows}
    report=workspace_path(output,"audit-"+digest(audit)[:20]+".json")
    if not report.exists():atomic_write(report,canonical(audit)+b"\n",overwrite=False)
    return audit
