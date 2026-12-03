"""Headless experiments and exact trace interchange."""
import csv
import io
import itertools
from .logic import Bits
from .components import STATEFUL
from .sim import Simulator
from .model import canonical,expand_stimuli

class AssertionFailure(AssertionError):
    def __init__(self,failures,sim=None):
        self.failures=failures;self.sim=sim
        super().__init__(str(failures))

def run_testbench(design,bench,*,backend="reference"):
    expected=[]
    for e in bench["expect"]:
        if e["signal"] not in design.aliases:
            raise ValueError(f"unknown expectation signal {e['signal']}")
        w=design.widths[design.aliases[e["signal"]]]
        v=Bits.parse(w,e["value"]).text
        mask=e.get("mask","1"*w)
        if not isinstance(mask,str) or len(mask)!=w or set(mask)-{"0","1"}:
            raise ValueError("invalid expectation mask")
        expected.append((e,v,mask))
    sim=Simulator(design,expand_stimuli(bench["stimuli"],bench["until"]),backend=backend).run(bench["until"])
    failures=[]
    for e,v,mask in expected:
        actual=sim.value_at(e["signal"],e["tick"],e.get("delta"))
        if any(a!=b and m=="1" for a,b,m in zip(actual,v,mask)):
            failures.append({"signal":e["signal"],"tick":e["tick"],"delta":e.get("delta"),
                "expected":v,"actual":actual,"mask":mask,"seed":bench.get("seed",0),"design_hash":design.hash})
    if failures: raise AssertionFailure(failures,sim)
    return sim

def truth_table(design,inputs,outputs,until=0,max_bits=12):
    if any(n.kind in STATEFUL or n.kind=="clock" for n in design.nodes.values()) or design.scc:
        raise ValueError("truth table requires acyclic combinational design")
    if len(set(inputs))!=len(inputs) or any(x not in design.nodes or design.nodes[x].kind!="switch" for x in inputs):
        raise ValueError("inputs must be distinct switches")
    if any(x not in design.aliases for x in outputs): raise ValueError("unknown output")
    widths=[design.nodes[x].params.get("width",1) for x in inputs]
    if sum(widths)>min(max_bits,16): raise ValueError("truth table bit cap")
    # Require explicit settle time for delayed designs.
    if until==0 and any(n.params.get("delay",0) for n in design.nodes.values()):
        raise ValueError("delayed graph requires explicit settle horizon")
    for row in itertools.product(*(range(1<<w) for w in widths)):
        stimulus=[{"tick":0,"driver":x,"value":Bits.unsigned(w,v).text} for x,w,v in zip(inputs,widths,row)]
        sim=Simulator(design,stimulus).run(until)
        if sim.queue:
            raise ValueError("truth table failed to settle")
        yield {"inputs":{s["driver"]:s["value"] for s in stimulus},"outputs":{o:sim.value_at(o,until) for o in outputs}}

def _vcd_id(n):
    s=""
    while True:
        s=chr(33+n%94)+s
        n=n//94-1
        if n<0:return s

def select_trace(sim,signals=None):
    data=sim.trace_data()
    if signals is None:return data
    names=sorted(set(signals))
    if not names or any(n not in data["aliases"] for n in names):raise ValueError("invalid signal selection")
    aliases={n:data["aliases"][n] for n in names};nets=set(aliases.values())
    return {**data,"aliases":aliases,"initial":{n:v for n,v in data["initial"].items() if n in nets},"changes":[c for c in data["changes"] if c["signal"] in nets]}


def vcd(sim,signals=None):
    data=select_trace(sim,signals)
    signals=sorted(data["aliases"])
    ids={s:_vcd_id(i) for i,s in enumerate(signals)}
    bynet={}
    for s in signals: bynet.setdefault(data["aliases"][s],[]).append(s)
    lines=["$version AetherCircuit $end","$comment delta order retained as ordered changes at the same tick; delta indices not representable $end",f"$timescale 1 {data['tick_unit']} $end","$scope module circuit $end"]
    if not data["complete"]:lines.insert(1,"$comment incomplete trace $end")
    for s in signals:
        lines.append(f"$var wire {len(data['initial'][data['aliases'][s]])} {ids[s]} \\{s} $end")
    def value(s,v):return (v.lower()+ids[s]) if len(v)==1 else ("b"+v.lower()+" "+ids[s])
    lines.extend(["$upscope $end","$enddefinitions $end","#0","$dumpvars"])
    lines.extend(value(s,data["initial"][data["aliases"][s]]) for s in signals)
    lines.append("$end")
    tick=0
    for c in data["changes"]:
        if c["tick"]!=tick:tick=c["tick"];lines.append(f"#{tick}")
        lines.extend(value(s,c["new"]) for s in bynet[c["signal"]])
    return "\n".join(lines)+"\n"

def export_trace(sim,fmt,signals=None):
    if fmt=="json":return canonical(select_trace(sim,signals)).decode()+"\n"
    if fmt=="vcd":return vcd(sim,signals)
    if fmt=="csv":
        out=io.StringIO(newline="")
        w=csv.writer(out);w.writerow(["tick","delta","signal","old","new"])
        if signals is None:
            for c in sim.trace:w.writerow([c.tick,c.delta,c.signal,c.old,c.new])
        else:
            selected=select_trace(sim,signals);aliases={}
            for alias,n in selected["aliases"].items():aliases.setdefault(n,[]).append(alias)
            for c in selected["changes"]:
                for name in aliases[c["signal"]]:w.writerow([c["tick"],c["delta"],name,c["old"],c["new"]])
        return out.getvalue()
    raise ValueError("unsupported trace format")

def inspect_net(design,signal):
    """Structural cone inspection, not physical timing analysis."""
    if signal not in design.aliases:raise ValueError("unknown signal")
    target=design.aliases[signal]
    def walk(upstream):
        seen={target};nodes=set();stack=[target]
        while stack:
            n=stack.pop()
            neighbors=([d.rsplit(".",1)[0] for d in design.drivers.get(n,())]
                       if upstream else design.fanout.get(n,()))
            for node_id in neighbors:
                if node_id in nodes:continue
                nodes.add(node_id);node=design.nodes[node_id]
                for edge in (node.inputs if upstream else node.outputs).values():
                    if edge not in seen:seen.add(edge);stack.append(edge)
        return {"nodes":sorted(nodes),"nets":sorted(seen)}
    return {"signal":signal,"canonical_net":target,"width":design.widths[target],
            "aliases":sorted(k for k,v in design.aliases.items() if v==target),
            "drivers":list(design.drivers.get(target,())),"readers":list(design.fanout.get(target,())),
            "upstream":walk(True),"downstream":walk(False),
            "feedback_components":[list(scc) for scc in design.scc if set(scc)&set(walk(True)["nodes"])]}
