"""Portable, inert scene archive with versioned manifest and member hashes."""
import hashlib
import io
import json
import zipfile
from .model import canonical,canonical_project,design_hash
from .render import render_frame,svg,raster
from .lab import export_trace
from .storage import atomic_write
from .video import renderer_fingerprint

def export_scene_bundle(project,sim,path,*,module=None,instance_path=None,tick=None,width=1280,height=720,theme="dark",overwrite=False):
    if not sim.complete or not sim.settled or sim.design.hash!=design_hash(project):raise ValueError("scene bundle requires matching completed trace")
    tick=sim.tick if tick is None else tick
    pic=render_frame(project,sim,tick,module=module,instance_path=instance_path,width=width,height=height,theme=theme)
    png=io.BytesIO();raster(pic).save(png,format="PNG")
    payload={"project.acircuit.json":canonical_project(project),"trace.json":export_trace(sim,"json").encode(),"scene.json":canonical({"width":width,"height":height,"background":pic.background,"items":pic.items}),"scene.svg":svg(pic).encode(),"scene.png":png.getvalue()}
    if sum(map(len,payload.values()))>64*1024*1024:raise ValueError("scene bundle size cap")
    meta={"schema_version":1,"design_hash":sim.design.hash,"trace_hash":sim.trace_hash(),"renderer":renderer_fingerprint(),"tick":tick,"module":module or project["top_module"],"instance_path":instance_path,"theme":theme,"width":width,"height":height,"files":{k:hashlib.sha256(v).hexdigest() for k,v in sorted(payload.items())}}
    payload["manifest.json"]=canonical(meta)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(payload.items()):
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
    atomic_write(path,buf.getvalue(),overwrite=overwrite)
    return meta

def verify_scene_bundle(path):
    with zipfile.ZipFile(path) as z:
        infos=z.infolist();names={"manifest.json","project.acircuit.json","trace.json","scene.json","scene.svg","scene.png"}
        if len(infos)!=len(names) or {i.filename for i in infos}!=names or sum(i.file_size for i in infos)>65*1024*1024:raise ValueError("invalid scene bundle")
        meta=json.loads(z.read("manifest.json"))
        if meta["schema_version"]!=1 or set(meta["files"])!=names-{"manifest.json"}:raise ValueError("invalid manifest")
        if any(hashlib.sha256(z.read(k)).hexdigest()!=v for k,v in meta["files"].items()):raise ValueError("scene bundle hash mismatch")
        return meta
