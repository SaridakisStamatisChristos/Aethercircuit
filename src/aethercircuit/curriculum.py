"""Machine-readable deterministic lesson rubrics and circuit-retirement debugger."""
from pathlib import Path
from .model import keys,loads,load_project,indexed
from .logic import integer
from .compiler import compile_design
from .lab import run_testbench,AssertionFailure
from .cpu_extended import from_assembly,retirements
from .pipeline import run_pipeline
from .cache import CacheConfig,trace
from .storage import workspace_path

def debug(project,*,limit=256,breakpoints=None,watchpoints=None,expected=None):
    integer(limit,1,4096,"instruction limit")
    breakpoints=breakpoints or [];watchpoints=watchpoints or []
    if not isinstance(breakpoints,list) or len(breakpoints)>256:raise ValueError("breakpoint cap")
    for pc in breakpoints:integer(pc,0,255,"PC breakpoint")
    if not isinstance(watchpoints,list) or len(watchpoints)>64 or any(w not in ("r0","r1","r2","r3","z","sp","writes","stack_writes") for w in watchpoints):raise ValueError("unsupported watchpoint")
    if expected is not None:
        if not isinstance(expected,dict) or set(expected)-{"registers","z","sp","halted","next_pc"}:raise ValueError("invalid state comparison")
    rows=[];reason="instruction_limit";previous={"registers":[0]*4,"z":0,"sp":0}
    for row in retirements(project,limit):
        rows.append(row)
        if row["pc"] in breakpoints:reason="retired_breakpoint";break
        changed=[w for w in watchpoints if (bool(row[w]) if w in ("writes","stack_writes") else row["registers"][int(w[1])]!=previous["registers"][int(w[1])] if w.startswith("r") else row[w]!=previous[w])]
        if changed:reason="watchpoint:"+",".join(changed);break
        if row["halted"]:reason="halt";break
        previous=row
    compare=None if expected is None else {k:{"expected":v,"actual":rows[-1].get(k),"pass":rows[-1].get(k)==v} for k,v in expected.items()} if rows else {}
    return {"reason":reason,"retirements":rows,"state_comparison":compare,"model":"breakpoints stop after named instruction retirement; limit=1 is instruction step"}

def grade(lesson,root,answer=None):
    keys(lesson,("id","kind","title","hints","rubric"),("project","bench","source","width","config","operations"))
    if not isinstance(lesson["hints"],list) or not isinstance(lesson["rubric"],dict):raise ValueError("lesson metadata")
    kind=lesson["kind"];rubric=lesson["rubric"]
    if kind=="digital":
        p=load_project(workspace_path(root,answer or lesson["project"]))
        # Expected bench comes from the fixed lesson, never the answer.
        fixture=load_project(workspace_path(root,lesson["project"]));b=indexed(fixture["testbenches"])[lesson["bench"]]
        try:sim=run_testbench(compile_design(p),b);return {"id":lesson["id"],"pass":True,"trace_hash":sim.trace_hash(),"rubric":rubric}
        except AssertionFailure as e:return {"id":lesson["id"],"pass":False,"failures":e.failures,"rubric":rubric}
    if kind in ("cpu","pipeline"):
        source=workspace_path(root,answer or lesson["source"]).read_text(encoding="utf-8")
        data=from_assembly(source,lesson["width"])
        if kind=="cpu":
            rows=list(retirements(data["project"],rubric.get("max_retirements",256)));stats={}
        else:
            report=run_pipeline(data["assembly"]["words"],lesson["width"])
            rows=report["retirements"];stats=report["stats"]
        final=rows[-1] if rows else {}
        checks={k:final.get(k)==v for k,v in rubric.get("final",{}).items()}
        checks.update({"min_"+k:stats.get(k,0)>=v for k,v in rubric.get("min_stats",{}).items()})
        return {"id":lesson["id"],"pass":bool(checks) and all(checks.values()),"checks":checks,"final":final,"stats":stats,"rubric":rubric}
    if kind=="cache":
        if answer:
            config=loads(workspace_path(root,answer).read_text(encoding="utf-8"))
        else:config=lesson["config"]
        report=trace(CacheConfig(**config),lesson["operations"])
        checks={k:report["stats"].get(k)==v for k,v in rubric["stats"].items()}
        return {"id":lesson["id"],"pass":bool(checks) and all(checks.values()),"checks":checks,"stats":report["stats"],"rubric":rubric}
    raise ValueError("unknown lesson kind")

def run_curriculum(path,lesson_id=None,answer=None):
    path=Path(path);p=loads(path.read_text(encoding="utf-8"))
    keys(p,("schema_version","lessons"))
    if p["schema_version"]!=1 or not isinstance(p["lessons"],list) or len(p["lessons"])>128:raise ValueError("curriculum schema")
    lessons=indexed(p["lessons"])
    if lesson_id is not None:return grade(lessons[lesson_id],path.parent,answer)
    if answer is not None:raise ValueError("answer requires lesson id")
    return [grade(lesson,path.parent) for _,lesson in sorted(lessons.items())]
