"""CPU-only FFmpeg output: rational frame sampling, integrity-checked resume."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from .model import digest,design_hash,project_hash
from .render import raster,render_frame
from .presentation import sample,srt,sample_tracks,sample_tick
from .storage import atomic_write

def file_hash(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def renderer_fingerprint():
    root=Path(__file__).parent
    return digest({n:file_hash(root/n) for n in ("render.py","geometry.py","presentation.py","video.py")})

def probe(path):
    p=subprocess.run(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=width,height,r_frame_rate,nb_read_frames,codec_name,pix_fmt","-of","json",str(path)],check=True,capture_output=True,text=True,timeout=60)
    return json.loads(p.stdout)["streams"][0]

def check_cancel(cancel):
    if cancel and cancel():raise RuntimeError("CANCELLED")

def wait_process(p,cancel,timeout=120):
    deadline=time.monotonic()+timeout
    while p.poll() is None:
        check_cancel(cancel)
        if time.monotonic()>deadline:raise TimeoutError("FFmpeg timeout")
        time.sleep(.025)
    if p.returncode:raise OSError(f"FFmpeg failed: {p.returncode}")

def temp_path(parent,suffix):
    fd,name=tempfile.mkstemp(suffix=suffix,dir=parent);os.close(fd);return Path(name)

def verify_render_manifest(output):
    """Reject missing/corrupt video or subtitle before treating a render as committed."""
    output=Path(output);side=output.with_suffix(".manifest.json");subtitle=output.with_suffix(".srt")
    if not output.is_file() or output.is_symlink() or not side.is_file() or side.is_symlink():
        raise ValueError("missing or unsafe committed video")
    meta=json.loads(side.read_text(encoding="utf-8"))
    if not isinstance(meta,dict) or meta.get("manifest_version")!=2 or meta.get("sha256")!=file_hash(output):
        raise ValueError("video commit digest mismatch")
    expected=meta.get("subtitle_sha256")
    if expected is not None:
        if not subtitle.is_file() or subtitle.is_symlink() or file_hash(subtitle)!=expected:raise ValueError("subtitle digest mismatch")
    elif subtitle.exists() or subtitle.is_symlink():raise ValueError("unexpected subtitle beside captionless render")
    return meta

def publish_render(output,tmp,manifest,subtitle_data,overwrite):
    """Publish marker last and roll back ordinary I/O failures.
    A process/power crash may interrupt the group; verify_render_manifest
    detects an incomplete generation. Each individual rename is atomic.
    """
    output=Path(output);side=output.with_suffix(".manifest.json");subtitle=output.with_suffix(".srt")
    paths=(subtitle,output,side)
    for path in paths:
        if path.is_symlink() or (path.exists() and not overwrite):raise FileExistsError(path)
    if subtitle_data is None and subtitle.exists():
        # Never delete an unrelated user file on captionless overwrite.
        old=verify_render_manifest(output)
        if old.get("subtitle_sha256") is None:raise FileExistsError(subtitle)
    manifest=dict(manifest,manifest_version=2,subtitle_sha256=hashlib.sha256(subtitle_data).hexdigest() if subtitle_data is not None else None)
    with tempfile.TemporaryDirectory(prefix=".aether-publish-",dir=output.parent) as backup_dir:
        backups={}
        if overwrite:
            for path in paths:
                if path.exists():
                    backup=Path(backup_dir)/path.name
                    os.link(path,backup);backups[path]=backup
        touched=[]
        try:
            if subtitle_data is not None:
                atomic_write(subtitle,subtitle_data,overwrite=overwrite);touched.append(subtitle)
            elif subtitle.exists():
                subtitle.unlink();touched.append(subtitle)
            if overwrite:os.replace(tmp,output)
            else:os.link(tmp,output)
            touched.append(output)
            # Publication consumes staging in both modes. Never leave a
            # writable alias of a committed output at the staging path.
            if not overwrite:Path(tmp).unlink()
            atomic_write(side,json.dumps(manifest,indent=2).encode(),overwrite=overwrite);touched.append(side)
            verify_render_manifest(output)
        except Exception:
            for path in reversed(touched):
                if path in backups:os.replace(backups[path],path)
                else:path.unlink(missing_ok=True)
            raise
    return manifest

def render_video(project,sim,output,*,fps=24,frames=48,width=1280,height=720,theme="dark",module=None,instance_path=None,overwrite=False,cancel=None,audio=None,progress=None):
    if any(type(n) is not int for n in (fps,frames,width,height)) or fps not in (24,25,30,60) or not 1<=frames<=18000 or width%2 or height%2 or not 320<=width<=1920 or not 240<=height<=1920:
        raise ValueError("invalid video settings")
    if not sim.complete or not sim.settled or sim.design.hash!=design_hash(project):raise ValueError("video requires a matching completed trace")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):raise OSError("FFmpeg and ffprobe required")
    output=Path(output)
    if output.suffix.lower()!=".mp4":raise ValueError("expected .mp4 output")
    side=output.with_suffix(".manifest.json");subtitle=output.with_suffix(".srt")
    presentation=project.get("presentation",{})
    for k in ("captions","highlights","titles"):
        if any(c["end"]>frames for c in presentation.get(k,[])):raise ValueError("presentation extends beyond video")
    for k in ("camera","labels"):
        if any(c["frame"]>=frames for c in presentation.get(k,[])):raise ValueError("presentation key outside video")
    for path in (output,side,subtitle):
        if path.is_symlink() or (path.exists() and not overwrite):raise FileExistsError(path)
    output.parent.mkdir(parents=True,exist_ok=True)
    import PIL
    ffver=subprocess.check_output(["ffmpeg","-version"],text=True,timeout=10).splitlines()[0]
    manifest={"project":project_hash(project),"trace":sim.trace_hash(),"renderer":renderer_fingerprint(),"Pillow":PIL.__version__,"ffmpeg":ffver,"theme":theme,"module":module,"instance_path":instance_path,"fps":fps,"frames":frames,"width":width,"height":height,"sampling":"floor(k * until / max(1,N-1))","codec":"libx264 yuv420p crf18"}
    if audio is not None:
        audio=Path(audio).resolve(strict=True)
        if not audio.is_file() or audio.suffix.lower() not in (".wav",".mp3",".flac",".ogg",".m4a") or audio.stat().st_size>256*1024*1024:raise ValueError("invalid or oversized audio")
        manifest["audio_sha256"]=file_hash(audio)
        manifest["audio_policy"]="trim/pad to video duration"
    key=digest(manifest)
    cache=output.parent/(".aether-video-"+key[:24])
    if cache.is_symlink():raise ValueError("unsafe video cache")
    cache.mkdir(exist_ok=True)
    def verify(path,count):
        p=probe(path)
        if int(p["nb_read_frames"])!=count or p["width"]!=width or p["height"]!=height or p["r_frame_rate"]!=f"{fps}/1" or p["codec_name"]!="h264" or p["pix_fmt"]!="yuv420p":raise ValueError("video stream mismatch")
        return p
    chunks=[];chunk_records=[];reused=0
    for start in range(0,frames,120):
        check_cancel(cancel)
        count=min(120,frames-start);chunk=cache/f"{start:06d}.mp4";record=chunk.with_suffix(".json");chunks.append(chunk)
        if chunk.is_symlink() or record.is_symlink():raise ValueError("unsafe cache entry")
        expected={"key":key,"start":start,"count":count}
        valid=False
        if chunk.is_file() and record.is_file():
            try:
                meta=json.loads(record.read_text(encoding="utf-8"))
                if meta!={**expected,"sha256":file_hash(chunk)}:raise ValueError("cache content mismatch")
                verify(chunk,count);valid=True;reused+=1
            except (ValueError,OSError,subprocess.SubprocessError,KeyError):pass
        if not valid:
            tmp=temp_path(cache,".mp4")
            cmd=["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{width}x{height}","-r",str(fps),"-i","pipe:0","-an","-c:v","libx264","-pix_fmt","yuv420p","-crf","18","-threads","2",str(tmp)]
            with tempfile.TemporaryFile() as err:
                p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=err)
                try:
                    for k in range(start,start+count):
                        check_cancel(cancel)
                        tick=sample_tick(k,frames,sim.tick)
                        camera,caption=sample(presentation,k)
                        im=raster(render_frame(project,sim,tick,module=module,instance_path=instance_path,theme=theme,width=width,height=height,camera=camera,tracks=sample_tracks(presentation,k),caption=caption or f"Logical time: {tick} {sim.design.config.get('tick_unit','ns')}"))
                        p.stdin.write(im.tobytes())
                    p.stdin.close();wait_process(p,cancel)
                    verify(tmp,count);meta={**expected,"sha256":file_hash(tmp)}
                    os.replace(tmp,chunk);atomic_write(record,json.dumps(meta,sort_keys=True).encode())
                finally:
                    if p.poll() is None:p.kill();p.wait()
                    if p.stdin and not p.stdin.closed:p.stdin.close()
                    tmp.unlink(missing_ok=True)
        chunk_records.append(meta)
        if progress:progress(start+count,frames)
    listing=temp_path(cache,".txt");tmp=temp_path(output.parent,".mp4")
    try:
        check_cancel(cancel)
        listing.write_text("".join(f"file '{x.name}'\n" for x in chunks),encoding="utf-8")
        command=["ffmpeg","-v","error","-y","-f","concat","-safe","1","-i",str(listing)]
        if audio is None:command+=["-c","copy"]
        else:command+=["-protocol_whitelist","file,pipe","-i",str(audio),"-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-af","apad","-t",format(frames/fps,".9f")]
        with tempfile.TemporaryFile() as err:
            p=subprocess.Popen(command+["-movflags","+faststart",str(tmp)],stderr=err)
            try:wait_process(p,cancel)
            finally:
                if p.poll() is None:p.kill();p.wait()
        stream=verify(tmp,frames)
        if audio is not None:
            result=subprocess.run(["ffprobe","-v","error","-select_streams","a:0","-show_entries","stream=codec_name,duration","-of","json",str(tmp)],check=True,capture_output=True,text=True,timeout=60)
            ast=json.loads(result.stdout)["streams"][0]
            if abs(float(ast["duration"])-frames/fps)>.08:raise ValueError("audio duration mismatch")
            manifest["audio_stream"]=ast
        check_cancel(cancel)
        manifest.update(sha256=file_hash(tmp),stream=stream,cache_key=key,chunks=chunk_records,reused_chunks=reused)
        subtitle_data=srt(presentation,fps).encode() if presentation.get("captions") else None
        return publish_render(output,tmp,manifest,subtitle_data,overwrite)
    finally:
        listing.unlink(missing_ok=True);tmp.unlink(missing_ok=True)
