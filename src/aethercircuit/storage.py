"""Bounded local workspace storage; no execution of imported data."""
import os
import tempfile
from pathlib import Path,PureWindowsPath
from .model import canonical,canonical_project,validate_project,load_project,project_hash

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

def save_project(path,project,expected_revision=None,*,overwrite=True):
    validate_project(project)
    path=Path(path)
    if expected_revision is not None and (not path.exists() or project_hash(load_project(path))!=expected_revision):
        raise ValueError("STALE_REVISION")
    atomic_write(path,canonical_project(project)+b"\n",overwrite=overwrite)
    return project_hash(project)

def export_bundle(project,path,workspace,overwrite=False):
    import io,zipfile,hashlib
    from .model import MAX_BYTES
    validate_project(project)
    payload={"project.acircuit.json":canonical_project(project)}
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

def _load_bundle(path):
    import zipfile,hashlib,stat
    from .model import MAX_BYTES,loads
    path=Path(path)
    if path.stat().st_size>MAX_BYTES:raise ValueError("bundle size cap")
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)>130 or sum(i.file_size for i in infos)>MAX_BYTES:raise ValueError("bundle expansion cap")
        names=[i.filename for i in infos]
        if len(names)!=len(set(n.casefold() for n in names)):raise ValueError("duplicate or case-colliding bundle member")
        if not {"manifest.json","project.acircuit.json"}<=set(names):raise ValueError("bundle missing required member")
        for i in infos:
            n=i.filename
            if n not in ("manifest.json","project.acircuit.json") and not n.startswith("assets/"):raise ValueError("unknown bundle member")
            if n.startswith("/") or "\\" in n or any(not part or part in (".","..") or ":" in part for part in n.split("/")) or stat.S_ISLNK(i.external_attr>>16):
                raise ValueError("unsafe bundle member")
        manifest=loads(z.read("manifest.json").decode())
        if not isinstance(manifest,dict) or set(manifest)!=set(names)-{"manifest.json"}:raise ValueError("manifest mismatch")
        if any(not isinstance(v,str) or len(v)!=64 or any(c not in "0123456789abcdef" for c in v) for v in manifest.values()):raise ValueError("invalid manifest hash")
        data={n:z.read(n) for n in manifest}
        for n,b in data.items():
            if hashlib.sha256(b).hexdigest()!=manifest[n]:raise ValueError("bundle digest mismatch")
        project=validate_project(loads(data.pop("project.acircuit.json").decode()))
        if set(data)!={"assets/"+a["path"] for a in project.get("assets",[])}:
            raise ValueError("asset inventory mismatch")
        for a in project.get("assets",[]):
            if hashlib.sha256(data["assets/"+a["path"]]).hexdigest()!=a["sha256"]:raise ValueError("asset digest mismatch")
        return project,{k[7:]:v for k,v in data.items()}

def load_bundle(path):
    import zipfile
    try:return _load_bundle(path)
    except (zipfile.BadZipFile,RuntimeError,UnicodeError,KeyError) as e:
        raise ValueError(f"invalid project bundle: {e}") from e


def import_bundle(path,workspace,name):
    """Import into a new workspace directory. Validate everything before writing.

    The destination is exclusively created; on failure only this newly created
    directory is removed. No existing project or asset is overwritten.
    """
    import shutil
    project,assets=load_bundle(path)
    dest=workspace_path(workspace,name)
    if dest.parent!=Path(workspace).resolve():raise ValueError("import name must be one directory")
    dest.mkdir(exist_ok=False)
    try:
        # Project asset paths are relative to the imported project directory.
        for relative,data in sorted(assets.items()):
            target=workspace_path(dest,relative)
            if target==dest/"project.acircuit.json":raise ValueError("asset collides with project filename")
            target.parent.mkdir(parents=True,exist_ok=True)
            atomic_write(target,data,overwrite=False)
        save_project(dest/"project.acircuit.json",project,overwrite=False)
    except BaseException:
        shutil.rmtree(dest)
        raise
    return dest/"project.acircuit.json"
