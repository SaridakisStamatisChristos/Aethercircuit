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
    def __init__(self,design,stimuli=(),*,fault=None,backend="reference"):
        self.design=design
        if backend not in ("reference","packed"):raise ValueError("unknown simulation backend")
        self.backend=backend
        if backend=="packed":
            from .packed import resolve as resolver,evaluate as evaluator
        else:resolver,evaluator=resolve,evaluate
        self._resolve=resolver;self._evaluate=evaluator
        if fault is not None:
            from .faults import Fault
            if not isinstance(fault,Fault):raise ValueError("immutable Fault required")
            fault.validate(design)
        self.fault=fault
        self.stimuli=tuple(expand_stimuli(list(stimuli),design.config.get("max_tick",MAX_TICK)))
        self.reset()

    def reset(self):
        d=self.design; self.tick=0; self.delta=-1
        self.trace=[]; self.by_net=defaultdict(list); self.trace_keys=defaultdict(list); self.diagnostics=list(d.diagnostics); self.complete=False
        self.events=0; self.trace_bytes=0; self.cancelled=False; self.initialized=False; self.failure=None
        self.last_settled_tick=-1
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
        # A marker forces re-resolution at both edges of a transient, even
        # if the physical driver does not transition at either tick.
        if self.fault and self.fault.kind=="flip":
            for tick in (self.fault.start,self.fault.end):self.schedule(tick,0,"!fault",Bits("0"))
        self.queue_initial=True

    def set_switch(self,driver,value,tick):
        """Append an explicit future stimulus to the run, including reset/replay."""
        if self.failure:raise self.failure
        if self.cancelled or self.complete:raise ValueError('run is not active')
        integer(tick,self.tick+1,self.design.config.get('max_tick',MAX_TICK),'stimulus tick')
        if driver not in self.design.nodes or self.design.nodes[driver].kind!='switch':raise ValueError('not a switch')
        slot=driver+'.out';v=Bits.parse(self.design.widths[self.driver_net[slot]],value);key=(tick,slot)
        if key in self.seen_stim:
            if self.seen_stim[key]!=v:raise ValueError('conflicting stimulus')
            return
        self.schedule(tick,0,slot,v);self.seen_stim[key]=v
        self.stimuli+=({'tick':tick,'driver':driver,'value':v.text},)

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

    @property
    def settled(self):
        return self.failure is None and not self.cancelled and self.last_settled_tick == self.tick

    def _cpu8_guard(self, projected, t):
        """Educational execution contract: observe wires, never execute instructions."""
        if self.design.execution_contract not in ("cpu8-v1","ac8-v2","ac16-v1") or not self.initialized:
            return
        top = self.design.top_module
        if self.design.aliases[top+"/clk"] not in projected:
            return
        def read(name):
            net=self.design.aliases[top+"/"+name]
            return projected.get(net,self.values[net])
        clock=self.design.aliases[top+"/clk"]
        before=self.values[clock]
        after=read("clk")
        from .logic import possible_edge
        edge=possible_edge(before,after)
        if self.design.execution_contract in ("ac8-v2","ac16-v1"):
            if edge!="0":
                from .cpu_extended import guard
                try:guard(self.design,read,edge)
                except ValueError as e:self._fail("CPU_UNKNOWN_CONTROL",str(e))
            return
        if edge=="0" or read("rst").text=="1" or read("halted").text=="1":
            return
        status={k:read(k).number for k in ("pc","opcode","operand","z","valid","halted","active","write","rst")}
        if (edge!="1" or status["rst"]!=0 or status["halted"]!=0
                or status["pc"] is None or status["opcode"] not in (*range(12),255)
                or status["operand"] is None or status["valid"]!=1
                or status["active"]!=1 or status["write"] not in (0,1)
                or status["opcode"] in (10,11) and status["z"] is None):
            self._fail("CPU_UNKNOWN_CONTROL",status)

    def _batch(self,t,d):
        """Preflight every update before publishing a coherent delta.

        Popped queue entries need not be restored on terminal failure; observable
        drivers, nets, traces, state and previous clocks remain at the last
        committed delta. No simulation continuation is allowed after failure.
        """
        design=self.design
        self.tick=t; self.delta=d; self.complete=False
        if self.cancelled: self._fail("CANCELLED","run cancelled")
        if d>=design.config.get("max_delta",256):
            self._fail("NON_CONVERGENT",{"scc":design.scc,"recent":[asdict(x) for x in self.trace[-16:]]})
        batch={}
        while self.queue and self.queue[0][:2]==(t,d):
            key=heapq.heappop(self.queue)
            batch[key[2]]=self.pending.pop(key)
        if self.events+len(batch)>design.config.get("max_events",100000):
            self._fail("EVENT_LIMIT","driver update count exceeded")
        marker=batch.pop("!fault",None)
        affected={self.driver_net[k] for k in batch}
        fault_net=self.design.aliases[self.fault.target] if self.fault and self.fault.kind!="delay" else None
        if fault_net is not None and (marker is not None or self.queue_initial):affected.add(fault_net)
        projected={}; changes=[]; diagnostics=[]; scheduled={}
        def stage(tick,delta,driver,value):
            if tick>MAX_TICK:self._fail("TIME_LIMIT","event beyond supported tick range")
            scheduled[tick,delta,driver]=value
        for driver,v in batch.items():
            n=design.nodes[driver.rsplit(".",1)[0]]
            if n.kind=="clock" and t>0:
                dt=n.params.get("high" if v.text=="1" else "low",1)
                if t+dt<=MAX_TICK:
                    stage(t+dt,0,driver,Bits("0" if v.text=="1" else "1"))
        trace_bytes=self.trace_bytes
        for net in sorted(affected):
            drivers=[batch.get(k,self.driver_values[k]) for k in design.drivers.get(net,())]
            val=self._resolve(design.widths[net],drivers)
            if net==fault_net:val=self.fault.apply(val,t)
            old=self.values[net]
            if any("0" in col and "1" in col for col in zip(*(x.text for x in drivers))):
                diagnostics.append(("CONTENTION",t,d,net))
            if val!=old:
                projected[net]=val
                changes.append(Change(t,d,net,old.text,val.text))
                trace_bytes+=len(net.encode())+2*val.width+48
        if trace_bytes>design.config.get("max_trace_bytes",32*1024*1024):
            self._fail("TRACE_LIMIT","trace byte budget")
        self._cpu8_guard(projected,t)
        impacted=set(design.nodes) if self.queue_initial else set().union(*(design.fanout.get(n,()) for n in projected))
        updates={}; clocks={}; outputs={}
        for k in sorted(impacted):
            n=design.nodes[k]
            inputs={pin:projected.get(net,self.values[net]) for pin,net in n.inputs.items()}
            out,state,diag=self._evaluate(n.kind,n.params,inputs,self.states[k],self.previous.get(k,Bits("X")),self.initialized)
            updates[k]=state
            if "clk" in inputs: clocks[k]=inputs["clk"]
            diagnostics.extend((code,t,d,k) for code in diag)
            for pin,v in out.items():
                driver=k+"."+pin
                if self.last_output.get(driver)==v: continue
                outputs[driver]=v
                delay=self.fault.delay if self.fault and self.fault.kind=="delay" and k==self.fault.target else n.params.get("delay",0)
                stage(t+delay,0 if delay else d+1,driver,v)
        new_count=sum(key not in self.pending for key in scheduled)
        if len(self.pending)+new_count>max(100000,design.config.get("max_events",100000)):
            self._fail("QUEUE_LIMIT","pending event cap")
        if len(self.diagnostics)+len(diagnostics)>max(100000,design.config.get("max_events",100000)):
            self._fail("DIAGNOSTIC_LIMIT","diagnostic count cap")
        # Commit phase: every resource and CPU guard above has passed.
        self.driver_values.update(batch);self.values.update(projected)
        self.states.update(updates);self.previous.update(clocks)
        self.last_output.update(outputs);self.events+=len(batch)+int(marker is not None)
        self.trace_bytes=trace_bytes;self.queue_initial=False
        self.diagnostics.extend(diagnostics)
        for c in changes:
            self.trace.append(c);self.by_net[c.signal].append(c);self.trace_keys[c.signal].append((t,d))
        for (tick,delta,driver),value in scheduled.items():
            self.schedule(tick,delta,driver,value)

    def step_delta(self):
        if self.failure:raise self.failure
        if self.cancelled: self._fail("CANCELLED","run cancelled")
        if self.queue_initial and (not self.queue or self.queue[0][:2]!=(0,0)):
            self._batch(0,0)
        elif self.queue:
            self._batch(*self.queue[0][:2])
        else: return False
        if not self.queue or self.queue[0][0]!=self.tick:
            self.last_settled_tick=self.tick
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
        self.tick=until; self.last_settled_tick=until; self.complete=True
        return self

    def cancel(self):
        if not self.complete:self.cancelled=True

    def step_clock(self,until):
        integer(until,self.tick,self.design.config.get("max_tick",MAX_TICK),"until")
        clock_nets={n.outputs["out"] for n in self.design.nodes.values() if n.kind=="clock"}
        if not clock_nets:raise ValueError("no clock source")
        while self.queue_initial or self.queue and self.queue[0][0]<=until:
            self.step()
            # Include edges already committed by a preceding debug delta step.
            if self.tick>0 and any(self.trace_keys[k] and self.trace_keys[k][-1][0]==self.tick for k in clock_nets):return True
        self.run(until);return False

    def snapshot(self):
        return {alias:self.values[net].text for alias,net in self.design.aliases.items()}

    def value_at(self,signal,tick,delta=None):
        net=self.design.aliases[signal]
        integer(tick,0,self.tick,"observed tick")
        if delta is None and tick>self.last_settled_tick:
            raise ValueError("stable observation unavailable before quiescence; supply a debug delta")
        if delta is not None:integer(delta,0,100000,"observed delta")
        i=bisect_right(self.trace_keys[net],(tick,100000 if delta is None else delta))
        return self.by_net[net][i-1].new if i else self.initial_values[net]

    def trace_window(self,signal,start,end,limit=None):
        integer(start,0,self.tick,"start");integer(end,start,self.tick,"end")
        net=self.design.aliases[signal];keys=self.trace_keys[net]
        a=bisect_left(keys,(start,0));b=bisect_right(keys,(end,100000))
        if limit is not None and b-a>limit:raise ValueError(f"trace window exceeds {limit} transitions; zoom in")
        return self.by_net[net][a:b]

    def next_change(self,signal,tick,direction="next"):
        net=self.design.aliases[signal];keys=self.trace_keys[net]
        if direction=="next":i=bisect_right(keys,(tick,100000))
        elif direction=="previous":i=bisect_left(keys,(tick,0))-1
        else:raise ValueError("invalid transition direction")
        if not 0<=i<len(keys) or keys[i][0]>self.last_settled_tick:return None
        return asdict(self.by_net[net][i])

    def trace_data(self):
        return {"design_hash":self.design.hash,"tick_unit":self.design.config.get("tick_unit","ns"),
            "complete":self.complete,"settled":self.settled,"last_settled_tick":self.last_settled_tick,"until":self.tick,"initial":dict(self.initial_values),"aliases":dict(self.design.aliases),
            "execution_hash":digest({"config":dict(self.design.config),"stimuli":sorted((t,driver,v.text) for (t,driver),v in self.seen_stim.items()),**({"fault":asdict(self.fault)} if self.fault else {})}),
            "changes":[asdict(x) for x in self.trace],"diagnostics":list(self.diagnostics)}

    def trace_hash(self):
        return digest(self.trace_data())
