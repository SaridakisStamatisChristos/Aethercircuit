"""Logical static path estimates; not physical timing signoff."""
from collections import defaultdict
import heapq
from .components import STATEFUL,SOURCES
from .logic import integer

def static_timing(design,periods):
    if not isinstance(periods,dict):raise ValueError("period map required")
    if len(design.nodes)>1000 or len(periods)>16:raise ValueError("timing analysis resource cap")
    domains={}
    for alias,p in periods.items():
        if alias not in design.aliases:raise ValueError("unknown clock signal")
        net=design.aliases[alias]
        if design.widths[net]!=1 or net in domains:raise ValueError("distinct scalar clock nets required")
        ds=design.drivers.get(net,())
        if len(ds)!=1 or design.nodes[ds[0].rsplit(".",1)[0]].kind not in ("clock","switch"):raise ValueError("period must name directly driven clock/switch net")
        domains[net]=integer(p,1,2**53-1,"clock period")
    boundaries={k for k,n in design.nodes.items() if n.kind in STATEFUL|SOURCES}
    deps={k:set() for k in design.nodes if k not in boundaries};succ=defaultdict(set)
    for k in deps:
        for net in design.nodes[k].inputs.values():
            for slot in design.drivers.get(net,()):
                source=slot.rsplit(".",1)[0]
                if source in deps:deps[k].add(source);succ[source].add(k)
    queue=[k for k,v in deps.items() if not v];heapq.heapify(queue)
    diag=[];arrival=defaultdict(dict)
    def put(net,domain,lo,hi,low_path,high_path):
        old=arrival[net].get(domain)
        low=min((lo,tuple(low_path)),(old[0],old[2])) if old else (lo,tuple(low_path))
        high=max((hi,tuple(high_path)),(old[1],old[3])) if old else (hi,tuple(high_path))
        arrival[net][domain]=(low[0],high[0],low[1],high[1])
    for k in sorted(boundaries):
        n=design.nodes[k]
        domain=n.inputs.get("clk") if n.kind in ("dff","register","counter","ram") else None
        if n.kind in ("latch","ram","rom"):diag.append({"code":"UNMODELED_STORAGE_TIMING","node":k})
        if n.kind in STATEFUL and domain not in domains:diag.append({"code":"UNCONSTRAINED_STORAGE","node":k})
        label=domain if domain in domains else ("static" if n.kind in ("constant","rom") else "unconstrained")
        for net in n.outputs.values():
            delay=n.params.get("delay",0) if n.kind in STATEFUL else 0
            put(net,label,delay,delay,[k],[k])
    visited=0
    while queue:
        k=heapq.heappop(queue);visited+=1;n=design.nodes[k];delay=n.params.get("delay",0)
        for net in n.inputs.values():
            if not arrival[net]:diag.append({"code":"UNDRIVEN_OR_UNMODELED","node":k,"net":net})
            for domain,(lo,hi,lp,hp) in arrival[net].items():
                for out in n.outputs.values():put(out,domain,lo+delay,hi+delay,(*lp,k),(*hp,k))
        for u in sorted(succ[k]):
            deps[u].discard(k)
            if not deps[u]:heapq.heappush(queue,u)
    if visited!=len(deps):
        return {"status":"UNSUPPORTED","diagnostics":[{"code":"COMBINATIONAL_CYCLE","nodes":sorted(k for k,v in deps.items() if v)}],"paths":[],"arrivals":{}}
    paths=[]
    for k in sorted(boundaries):
        n=design.nodes[k]
        if n.kind not in ("dff","register"):continue
        target=n.inputs.get("clk");data=n.inputs.get("d")
        if target not in domains:continue
        if len(design.drivers.get(data,()))!=1:diag.append({"code":"UNMODELED_CAPTURE","node":k});continue
        for domain,(lo,hi,lp,hp) in sorted(arrival[data].items()):
            row={"capture":k,"launch_domain":domain,"capture_domain":target,"min":lo,"max":hi,"min_path":list(lp)+[k],"max_path":list(hp)+[k]}
            if domain==target:row.update(required=domains[target],setup_slack=domains[target]-hi,hold_slack=lo)
            else:row.update(required=None,setup_slack=None,hold_slack=None);diag.append({"code":"UNCONSTRAINED_OR_CROSS_DOMAIN","node":k,"launch":domain})
            paths.append(row)
    for net,ds in design.drivers.items():
        if len(ds)>1:diag.append({"code":"MULTIPLE_DRIVERS_UNMODELED","net":net})
    # Any multiple driver or unresolved path means slack must not be trusted.
    if any(x["code"] in ("MULTIPLE_DRIVERS_UNMODELED","UNDRIVEN_OR_UNMODELED","UNMODELED_CAPTURE","UNMODELED_STORAGE_TIMING") for x in diag):
        for row in paths:row.update(required=None,setup_slack=None,hold_slack=None)
    return {"status":"PARTIAL" if diag else "ANALYZED","model":"integer logical delays; ideal clock, setup and hold zero; no physical signoff",
        "paths":paths,"diagnostics":diag,"arrivals":{k:{d:{"min":v[0],"max":v[1],"min_path":v[2],"max_path":v[3]} for d,v in sorted(ds.items())} for k,ds in sorted(arrival.items())}}
