"""Bounded local workspace storage; no execution of imported data."""
import os
import tempfile
from pathlib import Path,PureWindowsPath
from .model import canonical,validate_project,load_project,digest

def workspace_path(root,relative):
    root=Path(root).resolve(strict=True)
    if not isinstance(relative,str) or not relative or "\\ " in relative or "\\" in relative or "\x00" in relative:
        raise ValueError("invalid path")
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
