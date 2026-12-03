"""Deterministic event kernel; graph is immutable by convention after compilation."""
from dataclasses import dataclass,asdict
import heapq
from bisect import bisect_right,bisect_left
from collections import defaultdict
from .logic import Bits,resolve,integer
from .components import SOURCES,initial_state,evaluate
from .model import MAX_TICK,digest,expand_stimuli

class SimulationError(RuntimeError):
    def __init__(self,code,tick,detail):
        super().__init__(f"{code} at {tick}: {detail}")
        self.code=code; self.tick=tick; self.detail=detail

@dataclass(frozen=True)
class Change:
    tick:int
    delta:int
    signal:str
    old:str
    new:str

class Simulator:
    def __init__(self,design,stimuli=()):
        self.design=design
        self.stimuli=tuple(expand_stimuli(list(stimuli),design.config.get("max_tick",MAX_TICK)))
        self.reset()

    def reset(self):
        d=self.design; self.tick=0; self.delta=-1
        self.trace=[]; self.by_net=defaultdict(list); self.trace_keys=defaultdict(list); self.diagnostics=list(d.diagnostics); self.complete=False
        self.events=0; self.trace_bytes=0; self.cancelled=False; self.initialized=False; self.failure=None
        self.values={k:Bits.fill(w,"Z") for k,w in d.widths.items()}
        self.driver_net={driver:net for net,ds in d.drivers.items() for driver in ds}
        self.driver_values={k:Bits.fill(d.widths[v],"Z") for k,v in self.driver_net.items()}
        self.states={k:initial_state(n.kind,n.params) for k,n in d.nodes.items()}
        self.previous={k:Bits("X") for k,n in d.nodes.items() if "clk" in n.inputs}
        self.initial_values={k:v.text for k,v in self.values.items()}
        self.queue=[]; self.pending={}; self.clock_due={}; self.seen_stim={}
        self.last_output={}
        for k,n in d.nodes.items():
            if n.kind in SOURCES:
                v=Bits.parse(n.params.get("width",1),n.params.get("initial","0"*n.params.get("width",1)))
                self.schedule(0,0,k+".out",v)
                if n.kind=="clock":
                    dt=n.params.get("high" if v.text=="1" else "low",1)+n.params.get("phase",0)
                    if dt<=MAX_TICK:
                        self.schedule(dt,0,k+".out",Bits("0" if v.text=="1" else "1"))
            elif n.kind in ("dff","register","counter","latch"):
                self.schedule(0,0,k+".out",self.states[k])
        for s in self.stimuli:
            k=s["driver"]
            if k not in d.nodes or d.nodes[k].kind!="switch":
                raise ValueError(f"stimulus driver must be switch: {k}")
            t=integer(s["tick"],0,d.config.get("max_tick",MAX_TICK),"tick")
            driver=k+".out"
            v=Bits.parse(d.widths[self.driver_net[driver]],s["value"])
            key=(t,driver)
            if key in self.seen_stim and self.seen_stim[key]!=v:
                raise ValueError(f"conflicting stimulus {key}")
            self.seen_stim[key]=v; self.schedule(t,0,driver,v)
        self.queue_initial=True

    def schedule(self,t,d,driver,value):
        if t>MAX_TICK:self._fail("TIME_LIMIT","event beyond supported tick range")
        key=(t,d,driver)
        if key not in self.pending:
            if len(self.pending)>=max(100000,self.design.config.get("max_events",100000)):self._fail("QUEUE_LIMIT","pending event cap")
            heapq.heappush(self.queue,key)
        self.pending[key]=value

    def _fail(self,code,detail):
        self.complete=False
        self.diagnostics.append((code,self.tick,detail))
        self.failure=SimulationError(code,self.tick,detail)
        raise self.failure

    def _batch(self,t,d):
        design=self.design
        self.tick=t; self.delta=d
        if self.cancelled: self._fail("CANCELLED","run cancelled")
        if d>=design.config.get("max_delta",256):
            self._fail("NON_CONVERGENT",{"scc":design.scc,"recent":[asdict(x) for x in self.trace[-16:]]})
        affected=set(); changed=set(); batch=[]
        while self.queue and self.queue[0][:2]==(t,d):
            key=heapq.heappop(self.queue); v=self.pending.pop(key); driver=key[2]
            batch.append((driver,v))
        if self.events+len(batch)>design.config.get("max_events",100000):
            self._fail("EVENT_LIMIT","driver update count exceeded")
        self.events+=len(batch)
        for driver,v in batch:
            self.driver_values[driver]=v; affected.add(self.driver_net[driver])
            node=driver.rsplit(".",1)[0]
            n=design.nodes[node]
            if n.kind=="clock" and t>0:
                dt=n.params.get("high" if v.text=="1" else "low",1)
                if t+dt<=MAX_TICK:
                    self.schedule(t+dt,0,driver,Bits("0" if v.text=="1" else "1"))
        for net in sorted(affected):
            drivers=[self.driver_values[k] for k in design.drivers[net]]
            val=resolve(design.widths[net],drivers); old=self.values[net]
            if any("0" in col and "1" in col for col in zip(*(x.text for x in drivers))):
                self.diagnostics.append(("CONTENTION",t,d,net))
            if val!=old:
                self.values[net]=val; changed.add(net)
                c=Change(t,d,net,old.text,val.text)
                self.trace_bytes+=len(net.encode())+2*val.width+48
                if self.trace_bytes>design.config.get("max_trace_bytes",32*1024*1024):
                    self._fail("TRACE_LIMIT","trace byte budget")
                self.trace.append(c); self.by_net[net].append(c); self.trace_keys[net].append((t,d))
        impacted=set(design.nodes) if self.queue_initial else set().union(*(design.fanout.get(n,()) for n in changed))
        self.queue_initial=False
        updates={}
        for k in sorted(impacted):
            n=design.nodes[k]
            inputs={pin:self.values[net] for pin,net in n.inputs.items()}
            out,state,diag=evaluate(n.kind,n.params,inputs,self.states[k],self.previous.get(k,Bits("X")),self.initialized)
            updates[k]=state
            if "clk" in inputs: self.previous[k]=inputs["clk"]
            self.diagnostics.extend((code,t,d,k) for code in diag)
            for pin,v in out.items():
                driver=k+"."+pin
                # Compare against last *scheduled* output, not current driver:
                # transport must retain a short pulse while its first edge is pending.
                if self.last_output.get(driver)==v: continue
                self.last_output[driver]=v
                delay=n.params.get("delay",0)
                self.schedule(t+delay,0 if delay else d+1,driver,v)
        self.states.update(updates)

    def step_delta(self):
        if self.failure:raise self.failure
        if self.cancelled: self._fail("CANCELLED","run cancelled")
        if self.queue_initial and (not self.queue or self.queue[0][:2]!=(0,0)):
            self._batch(0,0)
        elif self.queue:
            self._batch(*self.queue[0][:2])
        else: return False
        if not self.queue or self.queue[0][0]!=self.tick:
            if self.tick==0: self.initialized=True
        return True

    def step(self):
        if self.queue_initial: target=0
        elif self.queue: target=self.queue[0][0]
        else: return False
        while self.queue_initial or (self.queue and self.queue[0][0]==target):
            self.step_delta()
        return True

    def run(self,until):
        if self.failure:raise self.failure
        until=integer(until,0,self.design.config.get("max_tick",MAX_TICK),"until")
        if until<self.tick: raise ValueError("cannot run backwards; reset first")
        self.complete=False
        while self.queue_initial or (self.queue and self.queue[0][0]<=until):
            self.step()
        if self.cancelled: self._fail("CANCELLED","run cancelled")
        self.tick=until; self.complete=True
        return self

    def cancel(self):
        if not self.complete:self.cancelled=True

    def step_clock(self,until):
        integer(until,self.tick,self.design.config.get("max_tick",MAX_TICK),"until")
        clock_nets={n.outputs["out"] for n in self.design.nodes.values() if n.kind=="clock"}
        if not clock_nets:raise ValueError("no clock source")
        while self.queue_initial or self.queue and self.queue[0][0]<=until:
            before={k:self.values[k] for k in clock_nets}; self.step()
            if self.tick>0 and any(self.values[k]!=before[k] for k in clock_nets):return True
        self.run(until);return False

    def snapshot(self):
        return {alias:self.values[net].text for alias,net in self.design.aliases.items()}

    def value_at(self,signal,tick,delta=None):
        net=self.design.aliases[signal]
        integer(tick,0,self.tick,"observed tick")
        if delta is not None:integer(delta,0,100000,"observed delta")
        i=bisect_right(self.trace_keys[net],(tick,100000 if delta is None else delta))
        return self.by_net[net][i-1].new if i else self.initial_values[net]

    def trace_window(self,signal,start,end):
        integer(start,0,self.tick,"start");integer(end,start,self.tick,"end")
        net=self.design.aliases[signal];keys=self.trace_keys[net]
        a=bisect_left(keys,(start,0));b=bisect_right(keys,(end,100000))
        return self.by_net[net][a:b]

    def trace_data(self):
        return {"design_hash":self.design.hash,"tick_unit":self.design.config.get("tick_unit","ns"),
            "complete":self.complete,"until":self.tick,"initial":self.initial_values,"aliases":self.design.aliases,
            "execution_hash":digest({"config":self.design.config,"stimuli":sorted((t,driver,v.text) for (t,driver),v in self.seen_stim.items())}),
            "changes":[asdict(x) for x in self.trace],"diagnostics":self.diagnostics}

    def trace_hash(self):
        return digest(self.trace_data())
