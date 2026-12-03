"""Immutable modeled net-bit faults and component delay experiments."""
from dataclasses import dataclass,asdict
import csv
import io
import time
from .logic import Bits,integer
from .model import MAX_TICK,expand_stimuli
from .sim import Simulator,SimulationError

@dataclass(frozen=True)
class Fault:
    kind:str
    target:str
    bit:int|None=None
    start:int=0
    end:int|None=None
    delay:int|None=None

    def validate(self,design):
        if self.kind=="delay":
            if self.target not in design.nodes or not design.nodes[self.target].outputs or design.nodes[self.target].kind in ("switch","constant","clock"):raise ValueError("delay fault needs evaluated component")
            integer(self.delay,0,MAX_TICK,"fault delay")
            if self.bit is not None or self.start!=0 or self.end is not None:raise ValueError("delay fault applies for whole run")
            return
        if self.kind not in ("stuck0","stuck1","flip") or self.target not in design.aliases:raise ValueError("invalid fault kind or target")
        integer(self.bit,0,design.widths[design.aliases[self.target]]-1,"fault bit")
        if self.delay is not None:raise ValueError("unexpected fault delay")
        if self.kind=="flip":
            integer(self.start,1,design.config.get("max_tick",MAX_TICK),"fault start")
            integer(self.end,self.start+1,design.config.get("max_tick",MAX_TICK),"fault end")
        elif self.start!=0 or self.end is not None:raise ValueError("stuck fault applies for whole run")

    def apply(self,value,tick):
        if self.kind=="delay" or self.kind=="flip" and not self.start<=tick<self.end:return value
        i=value.width-1-self.bit
        old=value.text[i]
        new=("0" if self.kind=="stuck0" else "1" if self.kind=="stuck1" else {"0":"1","1":"0","X":"X","Z":"Z"}[old])
        return Bits(value.text[:i]+new+value.text[i+1:])

def campaign(design,bench,signals,faults,*,max_cases=2048,timeout=30.0):
    """Same stimulus/seed, compare every settled transition boundary and horizon."""
    integer(max_cases,1,10000,"fault case cap")
    if type(timeout) not in (int,float) or not 0<=timeout<=120:raise ValueError("invalid timeout")
    if not isinstance(signals,list) or not signals or len(signals)!=len(set(signals)) or any(s not in design.aliases for s in signals):raise ValueError("invalid observation signals")
    if not isinstance(faults,list) or len(faults)>max_cases:raise ValueError("fault case cap")
    until=integer(bench["until"],0,design.config.get("max_tick",MAX_TICK),"until")
    events=expand_stimuli(bench["stimuli"],until)
    baseline=Simulator(design,events).run(until)
    deadline=time.monotonic()+timeout
    results=[]
    for config in faults:
        if not isinstance(config,Fault):raise ValueError("fault object required")
        row={"fault":asdict(config),"status":None,"witness":None}
        if time.monotonic()>=deadline:
            row["status"]="TIMEOUT";row["reason"]="campaign budget"
        else:
            try:
                config.validate(design)
                if config.kind=="flip" and config.end>until:raise ValueError("transient extends beyond experiment horizon")
                trial=Simulator(design,events,fault=config).run(until)
                row["trace_hash"]=trial.trace_hash()
                earliest=None
                for s in sorted(signals):
                    ticks={0,until}
                    for sim in (baseline,trial):ticks.update(c.tick for c in sim.trace_window(s,0,until))
                    for t in sorted(ticks):
                        a,b=baseline.value_at(s,t),trial.value_at(s,t)
                        if a!=b:
                            if earliest is None or (t,s)<(earliest["tick"],earliest["signal"]):earliest={"tick":t,"signal":s,"baseline":a,"fault":b}
                            break
                row["status"]="DETECTED" if earliest else "UNDETECTED";row["witness"]=earliest
            except ValueError as e:row["status"]="INVALID";row["reason"]=str(e)
            except SimulationError as e:row["status"]="TIMEOUT" if e.code in ("EVENT_LIMIT","QUEUE_LIMIT","TRACE_LIMIT","DIAGNOSTIC_LIMIT","TIME_LIMIT","NON_CONVERGENT","CANCELLED") else "INVALID";row["reason"]=str(e)
        results.append(row)
    counts={k:sum(r["status"]==k for r in results) for k in ("DETECTED","UNDETECTED","INVALID","TIMEOUT")}
    denominator=counts["DETECTED"]+counts["UNDETECTED"]
    return {"model":"net observation bit faults; modeled coverage not silicon reliability","seed":bench.get("seed",0),"until":until,"baseline_hash":baseline.trace_hash(),"signals":signals,"counts":counts,
            "denominator":denominator,"coverage":counts["DETECTED"]/denominator if denominator else None,"cases":results}

def campaign_csv(report):
    out=io.StringIO(newline="");w=csv.writer(out)
    w.writerow(["kind","target","bit","start","end","delay","status","tick","signal","baseline","fault"])
    for row in report["cases"]:
        f=row["fault"];v=row["witness"] or {}
        w.writerow([f[k] for k in ("kind","target","bit","start","end","delay")]+[row["status"]]+[v.get(k,"") for k in ("tick","signal","baseline","fault")])
    return out.getvalue()

def waveform_comparison(design,bench,signals,fault,*,width=1280,height=720):
    from PIL import Image,ImageDraw
    from .render import waveform,raster
    until=bench["until"];events=expand_stimuli(bench["stimuli"],until)
    a=Simulator(design,events).run(until);b=Simulator(design,events,fault=fault).run(until)
    canvas=Image.new("RGB",(2*width,height+32),"#101820");draw=ImageDraw.Draw(canvas)
    canvas.paste(raster(waveform(a,signals,width,height)),(0,32));canvas.paste(raster(waveform(b,signals,width,height)),(width,32))
    draw.text((20,8),"BASELINE",fill="white");draw.text((width+20,8),"MODELED FAULT: "+fault.kind,fill="white")
    return canvas
