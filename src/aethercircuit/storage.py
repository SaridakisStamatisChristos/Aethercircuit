"""Bounded local workspace storage; no execution of imported data."""
import os
import tempfile
from pathlib import Path,PureWindowsPath
from .model import canonical,validate_project,load_project,digest

def workspace_path(root,relative):
    root=Path(root).resolve(strict=True)
    if not isinstance(relative,str) or not relative or "\\ " in relative or "\\" in relative or "\x00" in relative:
        raise ValueError("invalid path")
    if any(not x or x.endswith((".", " ")) or ":" in x or PureWindowsPath(x).is_reserved() for x in relative.split("/")):raise ValueError("unsafe path component")
    path=Path(relative)
    win=PureWindowsPath(relative)
    if path.is_absolute() or win.drive or win.root or any(x in (".","..") for x in relative.split("/")):
        raise ValueError("path must be relative without traversal")
    dest=root/path
    current=root
    for part in path.parts:
        current=current/part
        if current.is_symlink():raise ValueError("symlink not allowed")
    if not dest.resolve().is_relative_to(root):raise ValueError("workspace escape")
    return dest

def atomic_write(path,data,overwrite=True):
    path=Path(path)
    if not overwrite and path.exists():raise FileExistsError(path)
    fd,tmp=tempfile.mkstemp(prefix=".aether-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        if overwrite:os.replace(tmp,path)
        else:
            os.link(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def save_project(path,project,expected_revision=None):
    validate_project(project)
    path=Path(path)
    if expected_revision is not None and (not path.exists() or digest(load_project(path))!=expected_revision):
        raise ValueError("STALE_REVISION")
    atomic_write(path,canonical(project)+b"\n")
    return digest(project)

def export_bundle(project,path,workspace,overwrite=False):
    import io,zipfile,hashlib
    from .model import MAX_BYTES
    validate_project(project)
    payload={"project.acircuit.json":canonical(project)}
    for a in project.get("assets",[]):
        source=workspace_path(workspace,a["path"])
        if source.stat().st_size>MAX_BYTES:raise ValueError("asset size cap")
        data=source.read_bytes()
        if hashlib.sha256(data).hexdigest()!=a["sha256"]:raise ValueError("asset digest mismatch")
        payload["assets/"+a["path"]]=data
    if sum(map(len,payload.values()))>MAX_BYTES:raise ValueError("bundle size cap")
    manifest={k:hashlib.sha256(v).hexdigest() for k,v in sorted(payload.items())}
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for k,v in sorted({**payload,"manifest.json":canonical(manifest)}.items()):
            info=zipfile.ZipInfo(k,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,v)
    atomic_write(path,buffer.getvalue(),overwrite)

def load_bundle(path):
    import zipfile,hashlib,stat
    from .model import MAX_BYTES,loads
    path=Path(path)
    if path.stat().st_size>MAX_BYTES:raise ValueError("bundle size cap")
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)>130 or sum(i.file_size for i in infos)>MAX_BYTES:raise ValueError("bundle expansion cap")
        names=[i.filename for i in infos]
        if len(names)!=len(set(names)):raise ValueError("duplicate bundle member")
        for i in infos:
            n=i.filename
            if n not in ("manifest.json","project.acircuit.json") and not n.startswith("assets/"):raise ValueError("unknown bundle member")
            if n.startswith("/") or "\\" in n or any(not part or part in (".","..") or ":" in part for part in n.split("/")) or stat.S_ISLNK(i.external_attr>>16):
                raise ValueError("unsafe bundle member")
        manifest=loads(z.read("manifest.json").decode())
        if set(manifest)!=set(names)-{"manifest.json"}:raise ValueError("manifest mismatch")
        data={n:z.read(n) for n in manifest}
        for n,b in data.items():
            if hashlib.sha256(b).hexdigest()!=manifest[n]:raise ValueError("bundle digest mismatch")
        project=validate_project(loads(data.pop("project.acircuit.json").decode()))
        if set(data)!={"assets/"+a["path"] for a in project.get("assets",[])}:
            raise ValueError("asset inventory mismatch")
        for a in project.get("assets",[]):
            if hashlib.sha256(data["assets/"+a["path"]]).hexdigest()!=a["sha256"]:raise ValueError("asset digest mismatch")
        return project,{k[7:]:v for k,v in data.items()}
