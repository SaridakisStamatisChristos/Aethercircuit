"""Analog/mixed projects and analysis jobs stay separate from v1 digital schema."""
from pathlib import Path
from .model import loads,keys,canonical,load_project
from .storage import atomic_write,workspace_path
from .analog import dc,transient,ac
from .mixed import run_mixed
from .analog_plot import plot
from .render import svg

def execute(job,root):
    keys(job,("schema_version","kind","project"),("dt_s","steps","frequencies","output","reference","digital","bridge","max_iterations","tolerance","initial"))
    if type(job["schema_version"]) is not int or job["schema_version"]!=1:raise ValueError("analog job version")
    path=workspace_path(root,job["project"])
    if path.stat().st_size>1048576:raise ValueError("analog project size cap")
    p=loads(path.read_text(encoding="utf-8"));kind=job["kind"]
    if kind=="dc":return dc(p,**{k:job[k] for k in ("max_iterations","tolerance","initial") if k in job})
    if kind=="transient":return transient(p,job["dt_s"],job["steps"])
    if kind=="ac":return ac(p,job["frequencies"],job.get("output"),job.get("reference"))
    if kind=="mixed":return run_mixed(load_project(workspace_path(root,job["digital"])),p,job["bridge"])
    raise ValueError("unknown analog job")

def run_file(path,output=None,plot_path=None,signal=None,quantity="voltage",overwrite=False):
    path=Path(path);job=loads(path.read_text(encoding="utf-8"));result=execute(job,path.parent)
    if plot_path:atomic_write(plot_path,svg(plot(result,signal,quantity=quantity)).encode(),overwrite=overwrite)
    if output:atomic_write(output,canonical(result)+b"\n",overwrite=overwrite)
    return result
