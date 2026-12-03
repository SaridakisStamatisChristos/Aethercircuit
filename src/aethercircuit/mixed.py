"""Explicit sampled bridge: digital settle, hold source, BE analog step, delayed comparator."""
from .analog import Transient,number,validate
from .compiler import compile_design
from .logic import integer
from .model import keys,expand_stimuli,digest
from .sim import Simulator

def comparator(voltage,low,high,previous="X",hysteresis=True):
    voltage=number(voltage,"comparator input");low=number(low,"low threshold");high=number(high,"high threshold")
    if not low<high or previous not in ("0","1","X") or type(hysteresis) is not bool:raise ValueError("invalid comparator")
    if voltage<=low:return "0"
    if voltage>=high:return "1"
    return previous if hysteresis else "X"

def run_mixed(digital,analog,config):
    keys(config,("schema_version","dt_s","tick_stride","steps","stimuli","dac","adc"))
    if type(config["schema_version"]) is not int or config["schema_version"]!=1:raise ValueError("mixed schema version")
    steps=integer(config["steps"],1,256,"macro step cap");stride=integer(config["tick_stride"],1,1000000,"tick stride")
    d=compile_design(digital);validate(analog)
    until=steps*stride;events=expand_stimuli(config["stimuli"],until)
    if len(events)>10000:raise ValueError("mixed stimulus cap")
    if any(e["tick"]%stride for e in events):raise ValueError("external stimuli must be on macro boundaries")
    dac=config["dac"];adc=config["adc"]
    if not isinstance(dac,list) or not isinstance(adc,list) or len(dac)>32 or len(adc)>32:raise ValueError("bridge cap")
    ids={c["id"]:c for c in analog["components"]};sources=set();drivers=set()
    for c in dac:
        keys(c,("signal","source","levels"))
        if c["signal"] not in d.aliases or d.widths[d.aliases[c["signal"]]]!=1:raise ValueError("DAC requires scalar signal")
        if c["source"] in sources or c["source"] not in ids or ids[c["source"]]["kind"]!="V":raise ValueError("DAC needs unique voltage source")
        if ids[c["source"]].get("steps"):raise ValueError("DAC source cannot have own step schedule")
        sources.add(c["source"])
        levels=c["levels"]
        if not isinstance(levels,dict) or not {"0","1"}<=set(levels) or set(levels)-set("01XZ"):raise ValueError("DAC levels")
        for v in levels.values():number(v,"DAC level")
    for c in adc:
        keys(c,("p","n","driver","low","high"),("hysteresis",))
        if c["p"] not in analog["nodes"] or c["n"] not in analog["nodes"]:raise ValueError("invalid ADC nodes")
        n=d.nodes.get(c["driver"])
        if c["driver"] in drivers or n is None or n.kind!="switch" or n.params.get("width",1)!=1:raise ValueError("ADC requires unique scalar switch")
        comparator(0,c["low"],c["high"],hysteresis=c.get("hysteresis",True));drivers.add(c["driver"])
    if any(e["driver"] in drivers for e in events):raise ValueError("ADC owns its driver; conflicting external stimuli")
    # Explicit initialization X, followed by samples delayed to the next macro boundary.
    events.extend({"tick":0,"driver":k,"value":"X"} for k in sorted(drivers))
    previous={k:"X" for k in drivers}
    def digital_at(t):
        # Bounded deterministic prefix replay is intentional: no hidden state
        # transport across simulator ownership boundaries.
        return Simulator(d,[e for e in events if e["tick"]<=t]).run(t)
    def held(sim):
        levels={}
        for c in dac:
            v=sim.value_at(c["signal"],sim.tick)
            if v not in c["levels"]:raise ValueError("DAC unknown/high-Z without explicit mapped level")
            levels[c["source"]]=c["levels"][v]
        return levels
    sim=digital_at(0);run=Transient(analog,config["dt_s"],overrides=held(sim));rows=[]
    rows.append({"tick":0,"analog":run.initial,"digital":sim.snapshot(),"adc":dict(previous)})
    for k in range(steps):
        sample=run.advance(held(sim));t=(k+1)*stride
        for c in adc:
            v=sample["voltages"][c["p"]]-sample["voltages"][c["n"]]
            driver=c["driver"];bit=comparator(v,c["low"],c["high"],previous[driver],c.get("hysteresis",True));previous[driver]=bit
            events.append({"tick":t,"driver":driver,"value":bit})
        sim=digital_at(t)
        rows.append({"tick":t,"analog":sample,"digital":sim.snapshot(),"adc":dict(previous)})
    return {"status":"SOLVED","model":"explicit macro-step sample/hold; ADC sampled after BE step, visible at next digital boundary; no instantaneous cross-domain feedback","samples":rows,"digital_trace_hash":sim.trace_hash(),"config_hash":digest(config)}
