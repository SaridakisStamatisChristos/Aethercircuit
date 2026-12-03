"""CPU-only FFmpeg educational output with exact rational sampling and verified chunks."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from .model import digest
from .render import raster,render_frame
from .presentation import sample,srt

def probe(path):
    p=subprocess.run(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=width,height,r_frame_rate,nb_read_frames","-of","json",str(path)],check=True,capture_output=True,text=True,timeout=60)
    return json.loads(p.stdout)["streams"][0]

def render_video(project,sim,output,*,fps=24,frames=48,width=1280,height=720,theme="dark",module=None,overwrite=False,cancel=None,audio=None):
    if fps not in (24,25,30,60) or type(frames) is not int or not 1<=frames<=18000 or width%2 or height%2 or not 320<=width<=1920 or not 240<=height<=1920:
        raise ValueError("invalid video settings")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):raise OSError("FFmpeg and ffprobe required")
    output=Path(output)
    if output.exists() and not overwrite:raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    import PIL
    ffver=subprocess.check_output(["ffmpeg","-version"],text=True,timeout=10).splitlines()[0]
    manifest={"project":digest(project),"trace":sim.trace_hash(),"renderer":"0.1.0","Pillow":PIL.__version__,"ffmpeg":ffver,"theme":theme,"module":module,"fps":fps,"frames":frames,"width":width,"height":height,"sampling":"floor(k * until / max(1,N-1))","codec":"libx264 yuv420p crf18"}
    presentation=project.get("presentation",{})
    if any(c["end"]>frames for c in presentation.get("captions",[])):raise ValueError("caption extends beyond video")
    if audio is not None:
        audio=Path(audio).resolve(strict=True)
        if not audio.is_file() or audio.stat().st_size>256*1024*1024:raise ValueError("invalid or oversized audio")
        manifest["audio_sha256"]=hashlib.sha256(audio.read_bytes()).hexdigest()
        manifest["audio_policy"]="trim/pad to video duration"
    key=digest(manifest)
    cache=output.parent/(".aether-video-"+key[:24]);cache.mkdir(exist_ok=True)
    def verify(path,count):
        p=probe(path)
        if int(p["nb_read_frames"])!=count or p["width"]!=width or p["height"]!=height or p["r_frame_rate"]!=f"{fps}/1":raise ValueError("video stream mismatch")
    chunks=[]
    for start in range(0,frames,120):
        count=min(120,frames-start);chunk=cache/f"{start:06d}.mp4";chunks.append(chunk)
        if chunk.exists():
            try:verify(chunk,count);continue
            except (ValueError,OSError,subprocess.SubprocessError,KeyError):chunk.unlink()
        tmp=chunk.with_suffix(".tmp.mp4")
        cmd=["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{width}x{height}","-r",str(fps),"-i","pipe:0","-an","-c:v","libx264","-pix_fmt","yuv420p","-crf","18","-threads","2",str(tmp)]
        with tempfile.TemporaryFile() as err:
            p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=err)
            try:
                for k in range(start,start+count):
                    if cancel and cancel():raise RuntimeError("CANCELLED")
                    tick=k*sim.tick//max(1,frames-1)
                    camera,caption=sample(presentation,k)
                    im=raster(render_frame(project,sim,tick,module=module,theme=theme,width=width,height=height,camera=camera,caption=caption or f"Logical time: {tick} {sim.design.config.get('tick_unit','ns')}"))
                    p.stdin.write(im.tobytes())
                p.stdin.close()
                if p.wait(timeout=120):raise OSError("FFmpeg failed")
                verify(tmp,count);os.replace(tmp,chunk)
            finally:
                if p.poll() is None:p.kill();p.wait()
                if p.stdin and not p.stdin.closed:p.stdin.close()
                tmp.unlink(missing_ok=True)
    # Concat only internally generated filenames, using a local list file and safe=1.
    listing=cache/"concat.txt";listing.write_text("".join(f"file '{x.name}'\n" for x in chunks),encoding="utf-8")
    fd,tmpname=tempfile.mkstemp(suffix=".mp4",dir=output.parent);os.close(fd);tmp=Path(tmpname)
    try:
        if cancel and cancel():raise RuntimeError("CANCELLED")
        command=["ffmpeg","-v","error","-y","-f","concat","-safe","1","-i",str(listing)]
        if audio is None:command+=["-c","copy"]
        else:command+=["-i",str(audio),"-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-af","apad","-t",format(frames/fps,".9f")]
        subprocess.run(command+["-movflags","+faststart",str(tmp)],check=True,timeout=120)
        verify(tmp,frames)
        if overwrite:os.replace(tmp,output)
        else:os.link(tmp,output)
        manifest["sha256"]=hashlib.sha256(output.read_bytes()).hexdigest()
        manifest["stream"]=probe(output)
        from .storage import atomic_write
        atomic_write(output.with_suffix(".manifest.json"),json.dumps(manifest,indent=2).encode())
        if presentation.get("captions"):atomic_write(output.with_suffix(".srt"),srt(presentation,fps).encode())
        return manifest
    finally:tmp.unlink(missing_ok=True)
