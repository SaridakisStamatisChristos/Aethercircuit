"""Locate the same editable fixtures in a checkout or installed wheel."""
from pathlib import Path
import sysconfig
from .model import load_project
from .storage import workspace_path

def example_root():
    checkout=Path(__file__).resolve().parents[2]/"examples"
    installed=Path(sysconfig.get_path("data"))/"share/aethercircuit/examples"
    for path in (checkout,installed):
        if path.is_dir():return path
    raise OSError("editable example library not installed")

def catalog():
    root=example_root()
    result=[]
    for path in sorted(root.rglob("*.acircuit.json")):
        if path.is_file() and not path.is_symlink():
            p=load_project(path);result.append({"id":path.relative_to(root).as_posix(),"name":p["name"],"benches":[b["id"] for b in p["testbenches"]]})
    return result

def get_example(name):
    if name not in {x["id"] for x in catalog()}:raise ValueError("unknown example")
    return load_project(workspace_path(example_root(),name))
