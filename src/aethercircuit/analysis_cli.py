"""Versioned, declarative analysis jobs, no imported code execution."""
from pathlib import Path
import io
from .model import loads,keys,canonical,load_project,indexed
from .compiler import compile_design
from .storage import atomic_write,save_project
from .synthesis import synthesize,minimize
from .formal import equivalence,bounded_check
from .timing import static_timing
from .faults import Fault,campaign,campaign_csv,waveform_comparison

def execute(job,root,output=None,overwrite=False):
    if not isinstance(job,dict) or job.get("schema_version")!=1:raise ValueError("analysis schema_version must be 1")
    kind=job.get("kind")
    root=Path(root)
    def design(name):
        from .storage import workspace_path
        return compile_design(load_project(workspace_path(root,name)))
    if kind=="synthesis":
        keys(job,("schema_version","kind","expression","variables"))
        result=synthesize(job["expression"],job["variables"])
    elif kind=="minimize":
        keys(job,("schema_version","kind","variables","minterms"),("work_cap",))
        result=minimize(job["variables"],job["minterms"],work_cap=job.get("work_cap",200000))
    elif kind=="equivalence":
        keys(job,("schema_version","kind","left","right","inputs","outputs"),("max_bits","max_rows","timeout"))
        result=equivalence(design(job["left"]),design(job["right"]),job["inputs"],job["outputs"],**{k:job[k] for k in ("max_bits","max_rows","timeout") if k in job})
    elif kind=="bounded":
        keys(job,("schema_version","kind","project","clock","reset","inputs","depth","assertion"),("max_paths","timeout"))
        result=bounded_check(design(job["project"]),**{k:v for k,v in job.items() if k not in ("schema_version","kind","project")})
    elif kind=="timing":
        keys(job,("schema_version","kind","project","periods"))
        result=static_timing(design(job["project"]),job["periods"])
    elif kind=="faults":
        keys(job,("schema_version","kind","project","bench","signals","faults"),("max_cases","timeout"))
        from .storage import workspace_path
        p=load_project(workspace_path(root,job["project"]));d=compile_design(p);b=indexed(p["testbenches"])[job["bench"]]
        result=campaign(d,b,job["signals"],[Fault(**f) for f in job["faults"]],**{k:job[k] for k in ("max_cases","timeout") if k in job})
    else:raise ValueError("unknown analysis kind")
    if output is not None:
        if kind=="synthesis":save_project(output,result,overwrite=overwrite)
        else:atomic_write(output,canonical(result)+b"\n",overwrite=overwrite)
    return result

def run_file(path,output=None,overwrite=False,csv_path=None,wave_path=None):
    path=Path(path);job=loads(path.read_text(encoding="utf-8"))
    if (csv_path or wave_path) and job.get("kind")!="faults":raise ValueError("CSV and comparison only for faults")
    result=execute(job,path.parent,output,overwrite)
    if csv_path:atomic_write(csv_path,campaign_csv(result).encode(),overwrite=overwrite)
    if wave_path:
        from .storage import workspace_path
        p=load_project(workspace_path(path.parent,job["project"]))
        if not job["faults"]:raise ValueError("comparison requires fault")
        image=waveform_comparison(compile_design(p),indexed(p["testbenches"])[job["bench"]],job["signals"],Fault(**job["faults"][0]))
        buf=io.BytesIO();image.save(buf,format="PNG");atomic_write(wave_path,buf.getvalue(),overwrite=overwrite)
    return result
