"""Finite exhaustive analysis, explicitly restricted to declared known-state models."""
import itertools
import time
from collections import defaultdict
import heapq
from .components import STATEFUL
from .logic import Bits,integer
from .sim import Simulator,SimulationError

COMB={"switch","constant","probe","led","not","buf","wire","and","or","xor","nand","nor","xnor","mux","split","join","resize","compare","zero_detect","half_adder","full_adder","add","sub","increment","shl","shr"}
SEQUENTIAL={"dff","register","counter"}

def _switches(d):return {k:n.params.get("width",1) for k,n in d.nodes.items() if n.kind=="switch"}
def _scope(d,seq=False):
    if d.execution_contract is not None:raise ValueError("special execution contract unsupported")
    allowed=COMB|(SEQUENTIAL if seq else set())
    for k,n in d.nodes.items():
        if n.kind not in allowed:raise ValueError(f"unsupported analysis component {k}: {n.kind}")
        if n.params.get("delay",0):raise ValueError("analysis requires zero transport delays")
        if n.kind=="constant" and not Bits.parse(n.params.get("width",1),n.params.get("initial","0"*n.params.get("width",1))).known:raise ValueError("unknown constant")
        for net in n.inputs.values():
            if len(d.drivers.get(net,()))!=1:raise ValueError("analysis requires singly driven connected inputs")
    if any(len(ds)!=1 for ds in d.drivers.values()):raise ValueError("multiple drivers unsupported")
    if not seq and d.scc:raise ValueError("combinational cycle unsupported")
    # Removing storage edges must produce a DAG, even in the sequential subset.
    _order(d,seq)

def _order(d,seq=False):
    deps={k:set() for k in d.nodes};succ=defaultdict(set)
    for k,n in d.nodes.items():
        if seq and n.kind in SEQUENTIAL:continue
        for net in n.inputs.values():
            for driver in d.drivers.get(net,()):
                source=driver.rsplit(".",1)[0];deps[k].add(source);succ[source].add(k)
    q=[k for k,v in deps.items() if not v];heapq.heapify(q);order=[]
    while q:
        k=heapq.heappop(q);order.append(k)
        for u in sorted(succ[k]):
            deps[u].discard(k)
            if not deps[u]:heapq.heappush(q,u)
    if len(order)!=len(deps):raise ValueError("combinational feedback unsupported")
    return order

def _signals(d,names):
    if not isinstance(names,list) or not names or len(set(names))!=len(names):raise ValueError("distinct output signals required")
    if any(n not in d.aliases or len(d.drivers.get(d.aliases[n],()))!=1 for n in names):raise ValueError("output must be a driven signal")
    return [d.widths[d.aliases[n]] for n in names]

def _mapping(a,b,inputs,outputs):
    if not isinstance(inputs,dict) or not isinstance(outputs,dict):raise ValueError("explicit port bijections required")
    sa,sb=_switches(a),_switches(b)
    if set(inputs)!=set(sa) or set(inputs.values())!=set(sb) or len(inputs)!=len(sb):raise ValueError("input map must biject every switch")
    if any(sa[k]!=sb[v] for k,v in inputs.items()):raise ValueError("input width mismatch")
    if _signals(a,list(outputs))!=_signals(b,list(outputs.values())):raise ValueError("output width mismatch")
    return sorted(inputs),sa

def _reference(d,order,inputs):
    """Independent unsigned bit-vector encoding of the accepted combinational subset."""
    values={}
    for k in order:
        n=d.nodes[k];p=n.params;kind=n.kind
        w=p.get("width",1);mask=(1<<w)-1
        i={pin:values[net] for pin,net in n.inputs.items()}
        a=i.get("a",0);b=i.get("b",0);o={}
        if kind=="switch":v=int(inputs[k],2)
        elif kind=="constant":v=Bits.parse(w,p.get("initial","0"*w)).number
        elif kind in ("probe","led"):continue
        elif kind in ("not","buf","wire"):v=(~a)&mask if kind=="not" else a
        elif kind in ("and","or","xor","nand","nor","xnor"):
            op={"nand":"and","nor":"or","xnor":"xor"}.get(kind,kind);v=mask if op=="and" else 0
            for x in i.values():v=(v&x) if op=="and" else (v|x) if op=="or" else (v^x)
            if kind in ("nand","nor","xnor"):v^=mask
        elif kind=="mux":v=b if i["sel"] else a
        elif kind=="split":v=(a>>p.get("lo",0))&((1<<(p.get("hi",w-1)-p.get("lo",0)+1))-1)
        elif kind=="join":
            v=0
            for pin in sorted(i):v=(v<<d.widths[n.inputs[pin]])|i[pin]
        elif kind=="resize":
            target=p.get("out_width",w)
            v=a&((1<<target)-1)
            if p.get("mode")=="sign" and a&(1<<(w-1)) and target>w:v|=((1<<(target-w))-1)<<w
        elif kind=="compare":o={"eq":int(a==b),"lt":int(a<b),"gt":int(a>b)}
        elif kind=="zero_detect":v=int(a==0)
        elif kind in ("add","sub","half_adder","full_adder"):
            c=i.get("cin",0);raw=a-b-c if kind=="sub" else a+b+c
            v=raw&mask
            sa=a-(1<<w) if a&(1<<(w-1)) else a
            sb=b-(1<<w) if b&(1<<(w-1)) else b
            signed=sa-sb-c if kind=="sub" else sa+sb+c
            o={"out":v,"carry":int(raw<0 if kind=="sub" else raw>mask),"overflow":int(not -(1<<(w-1))<=signed<1<<(w-1)),"zero":int(v==0),"sign":v>>(w-1)}
        elif kind=="increment":v=(a+1)&mask
        elif kind=="shl":v=0 if b>=w else (a<<b)&mask
        elif kind=="shr":v=0 if b>=w else a>>b
        else:raise ValueError("unsupported bit-vector encoding")
        if not o:o={"out":v}
        for pin,net in n.outputs.items():values[net]=o[pin]
    return values

def equivalence(a,b,inputs,outputs,*,max_bits=12,max_rows=4096,timeout=10.0):
    """Two-state miter. Independent encoding checked against settled simulator rows."""
    _scope(a);_scope(b);names,widths=_mapping(a,b,inputs,outputs)
    integer(max_bits,0,20,"bit cap");integer(max_rows,1,1048576,"row cap")
    if type(timeout) not in (int,float) or not 0<=timeout<=120:raise ValueError("invalid timeout")
    bits=sum(widths[k] for k in names);total=1<<bits
    if bits>max_bits:return {"status":"UNKNOWN","reason":"bit cap","checked":0,"total":total}
    deadline=time.monotonic()+timeout;checked=0;oa,ob=_order(a),_order(b)
    for row in itertools.product(*(range(1<<widths[k]) for k in names)):
        if checked>=max_rows or time.monotonic()>=deadline:return {"status":"UNKNOWN","reason":"resource limit","checked":checked,"total":total}
        va={k:format(v,f"0{widths[k]}b") for k,v in zip(names,row)};vb={inputs[k]:v for k,v in va.items()}
        try:
            ra,rb=_reference(a,oa,va),_reference(b,ob,vb)
            sa=Simulator(a,[{"tick":0,"driver":k,"value":v} for k,v in va.items()]).run(0)
            sb=Simulator(b,[{"tick":0,"driver":k,"value":v} for k,v in vb.items()]).run(0)
            mismatch=[]
            for x,y in sorted(outputs.items()):
                av,bv=sa.value_at(x,0),sb.value_at(y,0)
                if set(av+bv)-{"0","1"} or int(av,2)!=ra[a.aliases[x]] or int(bv,2)!=rb[b.aliases[y]]:
                    return {"status":"UNKNOWN","reason":"encoding/simulator disagreement","checked":checked,"inputs":va}
                if av!=bv:mismatch.append({"left":x,"right":y,"left_value":av,"right_value":bv})
            checked+=1
            if mismatch:return {"status":"DIFFERENT","checked":checked,"total":total,"inputs":va,"right_inputs":vb,"differences":mismatch,"replay":{"left":sa.trace_hash(),"right":sb.trace_hash()}}
        except SimulationError as e:return {"status":"UNKNOWN","reason":str(e),"checked":checked}
    return {"status":"EQUIVALENT","checked":checked,"total":total,"model":"exhaustive known two-state zero-delay combinational miter"}

def bounded_check(d,*,clock,reset,inputs,depth,assertion,max_paths=4096,timeout=10.0):
    """Enumerate input sequences from a real reset. Safety/response checked at settled rising edges."""
    _scope(d,True)
    integer(depth,0,16,"depth");integer(max_paths,1,65536,"path cap")
    if type(timeout) not in (float,int) or not 0<=timeout<=120:raise ValueError("invalid timeout")
    switches=_switches(d)
    if clock==reset or switches.get(clock)!=1 or switches.get(reset)!=1:raise ValueError("explicit scalar clock/reset switches required")
    if not isinstance(inputs,list) or len(inputs)!=len(set(inputs)) or set(inputs)!=set(switches)-{clock,reset}:raise ValueError("declare every nonclock/reset switch")
    clk=d.nodes[clock].outputs["out"];rst=d.nodes[reset].outputs["out"]
    regs=[n for n in d.nodes.values() if n.kind in SEQUENTIAL]
    if not regs:raise ValueError("bounded model requires sequential state")
    for n in regs:
        if n.inputs.get("clk")!=clk or n.inputs.get("reset")!=rst or n.params.get("edge","rising")!="rising":raise ValueError("unmodeled clock/reset domain")
        w=n.params.get("width",1)
        if not Bits.parse(w,n.params.get("reset_value","0"*w)).known:raise ValueError("unknown reset value")
    def predicate(p):
        if not isinstance(p,dict) or set(p)!={"signal","value"}:raise ValueError("predicate must be exact signal/value")
        w=_signals(d,[p["signal"]])[0];v=Bits.parse(w,p["value"])
        if not v.known:raise ValueError("predicate must be two-state")
        return p["signal"],v.text
    if assertion.get("kind")=="safety":
        if set(assertion)!={"kind","predicate"}:raise ValueError("invalid safety assertion")
        target=predicate(assertion["predicate"]);trigger=None;within=0
    elif assertion.get("kind")=="response":
        if set(assertion)!={"kind","trigger","target","within"}:raise ValueError("invalid response assertion")
        target=predicate(assertion["target"]);trigger=predicate(assertion["trigger"]);within=integer(assertion["within"],0,16,"response bound")
    else:raise ValueError("unsupported assertion kind")
    names=sorted(inputs);bits=sum(switches[k] for k in names)
    total=1<<(bits*depth)
    if bits>12:return {"status":"UNKNOWN","reason":"input bit cap","checked":0,"depth":depth}
    deadline=time.monotonic()+timeout;checked=0
    rows=list(itertools.product(*(range(1<<switches[k]) for k in names)))
    for sequence in itertools.product(rows,repeat=depth):
        if checked>=max_paths or time.monotonic()>=deadline:return {"status":"UNKNOWN","reason":"resource limit","checked":checked,"total":total,"depth":depth}
        events=[{"tick":0,"driver":clock,"value":"0"},{"tick":0,"driver":reset,"value":"1"},{"tick":1,"driver":clock,"value":"1"}]
        for k in names:events.append({"tick":0,"driver":k,"value":"0"*switches[k]})
        for j,row in enumerate(sequence):
            t=2+2*j
            if j==0:events.append({"tick":t,"driver":reset,"value":"0"})
            events.extend([{"tick":t,"driver":clock,"value":"0"},{"tick":t+1,"driver":clock,"value":"1"}])
            events.extend({"tick":t,"driver":k,"value":format(v,f"0{switches[k]}b")} for k,v in zip(names,row))
        ticks=[1+2*j for j in range(depth+1)]
        try:sim=Simulator(d,events).run(ticks[-1])
        except SimulationError as e:return {"status":"UNKNOWN","reason":str(e),"checked":checked,"depth":depth}
        signals=sorted({target[0]}|({trigger[0]} if trigger else set())|{n.outputs["out"] for n in regs})
        trace=[{"step":i,"tick":t,"values":{s:sim.value_at(s,t) for s in signals}} for i,t in enumerate(ticks)]
        if any(set(v)-{"0","1"} for item in trace for v in item["values"].values()):
            return {"status":"UNKNOWN","reason":"unknown reachable state","checked":checked,"trace":trace,"stimuli":events}
        def holds(i,p):return trace[i]["values"][p[0]]==p[1]
        bad=None
        if trigger is None:
            bad=next((i for i in range(depth+1) if not holds(i,target)),None)
        else:
            bad=next((i+within for i in range(depth-within+1) if holds(i,trigger) and not any(holds(j,target) for j in range(i,i+within+1))),None)
        checked+=1
        if bad is not None:return {"status":"COUNTEREXAMPLE","depth":depth,"violation_step":bad,"checked":checked,"stimuli":events,"trace":trace,"replay_hash":sim.trace_hash()}
    return {"status":"NO_COUNTEREXAMPLE_WITHIN_BOUND","depth":depth,"checked":checked,"total":total,
            "model":"reset and settled rising edges; response obligations extending past bound not decided"}
