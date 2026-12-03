"""Versioned neutral graph interchange and electrical/layout diff."""
from .model import canonical_project,loads,project_hash,design_hash,layout_hash,execution_hash,keys
from .compiler import compile_design
from copy import deepcopy
import json

def export_netlist(project):
    compile_design(project)
    return {"schema_version":1,"format":"aether-neutral-netlist","project":loads(canonical_project(project).decode()),"project_hash":project_hash(project),"design_hash":design_hash(project)}

def import_netlist(data):
    keys(data,("schema_version","format","project","project_hash","design_hash"))
    if type(data["schema_version"]) is not int or data["schema_version"]!=1 or data["format"]!="aether-neutral-netlist":raise ValueError("unsupported neutral netlist version")
    p=deepcopy(data["project"]);compile_design(p)
    if project_hash(p)!=data["project_hash"] or design_hash(p)!=data["design_hash"]:raise ValueError("netlist digest mismatch")
    return p

def dot(project):
    d=compile_design(project)
    def q(v):return json.dumps(str(v),ensure_ascii=True)
    lines=["digraph aethercircuit {","  rankdir=LR;"]
    for k,n in d.nodes.items():lines.append(f"  {q('node:'+k)} [shape=box,label={q(k+' / '+n.kind)}];")
    for k,w in d.widths.items():lines.append(f"  {q('net:'+k)} [shape=ellipse,label={q(k+' ['+str(w)+']')}];")
    for k,n in d.nodes.items():
        for pin,v in n.inputs.items():lines.append(f"  {q('net:'+v)} -> {q('node:'+k)} [label={q(pin)}];")
        for pin,v in n.outputs.items():lines.append(f"  {q('node:'+k)} -> {q('net:'+v)} [label={q(pin)}];")
    return "\n".join(lines)+"\n}\n"

def diff(left,right):
    a=compile_design(left);b=compile_design(right)
    def inventory(d):return {k:{"kind":n.kind,"params":dict(n.params),"inputs":dict(n.inputs),"outputs":dict(n.outputs)} for k,n in d.nodes.items()}
    x,y=inventory(a),inventory(b)
    return {"electrical_changed":design_hash(left)!=design_hash(right),"layout_changed":layout_hash(left)!=layout_hash(right),"execution_changed":execution_hash(left)!=execution_hash(right),
            "left_hash":project_hash(left),"right_hash":project_hash(right),"nodes_added":sorted(set(y)-set(x)),"nodes_removed":sorted(set(x)-set(y)),
            "nodes_changed":sorted(k for k in set(x)&set(y) if x[k]!=y[k]),"aliases_added":sorted(set(b.aliases)-set(a.aliases)),"aliases_removed":sorted(set(a.aliases)-set(b.aliases))}
