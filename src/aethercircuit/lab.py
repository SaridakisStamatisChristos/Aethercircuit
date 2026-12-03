"""Headless experiments and exact trace interchange."""
import csv
import io
import itertools
from .logic import Bits
from .components import STATEFUL
from .sim import Simulator
from .model import canonical,expand_stimuli

class AssertionFailure(AssertionError):
    def __init__(self,failures):
        self.failures=failures
        super().__init__(str(failures))

def run_testbench(design,bench):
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
    sim=Simulator(design,expand_stimuli(bench["stimuli"],bench["until"])).run(bench["until"])
    failures=[]
    for e,v,mask in expected:
        actual=sim.value_at(e["signal"],e["tick"],e.get("delta"))
        if any(a!=b and m=="1" for a,b,m in zip(actual,v,mask)):
            failures.append({"signal":e["signal"],"tick":e["tick"],"delta":e.get("delta"),
                "expected":v,"actual":actual,"mask":mask,"seed":bench.get("seed",0),"design_hash":design.hash})
    if failures: raise AssertionFailure(failures)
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

def vcd(sim):
    data=sim.trace_data()
    signals=sorted(data["aliases"])
    ids={s:_vcd_id(i) for i,s in enumerate(signals)}
    bynet={}
    for s in signals: bynet.setdefault(data["aliases"][s],[]).append(s)
    lines=["$version AetherCircuit $end",f"$timescale 1 {data['tick_unit']} $end","$scope module circuit $end"]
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

def export_trace(sim,fmt):
    if fmt=="json":return canonical(sim.trace_data()).decode()+"\n"
    if fmt=="vcd":return vcd(sim)
    if fmt=="csv":
        out=io.StringIO(newline="")
        w=csv.writer(out);w.writerow(["tick","delta","signal","old","new"])
        for c in sim.trace:w.writerow([c.tick,c.delta,c.signal,c.old,c.new])
        return out.getvalue()
    raise ValueError("unsupported trace format")
