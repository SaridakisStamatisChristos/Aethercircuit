"""Three-stage educational cycle model; independent of the editable nonpipelined circuit.

F = speculative fetched word, X = execute with bounded memory latency,
R = ordered retirement. Architectural side effects happen only at R.
No claim of a gate-level pipelined implementation.
"""
from .isa import decode,word_width
from .logic import integer
from .cache import Cache,CacheConfig
from .model import digest

READ_A={"ADD","SUB","AND","XOR","STORE","PUSH"}
READ_B={"MOV","ADD","SUB","AND","XOR"}
WRITES={"LDI","MOV","ADD","SUB","AND","XOR","LOAD","POP"}

def dependencies(d):return ({d["ra"]} if d["op"] in READ_A else set())|({d["rb"]} if d["op"] in READ_B else set())

class Pipeline:
    def __init__(self,words,width=8,cache=None):
        word_width(width)
        if not isinstance(words,list) or not 1<=len(words)<=256:raise ValueError("program extent")
        for w in words:integer(w,0,(1<<word_width(width))-1,"instruction word")
        self.words=tuple(words);self.width=width;self.mask=(1<<width)-1
        if cache is not None:
            if not isinstance(cache,CacheConfig) or cache.address_space!=256 or cache.width!=width:raise ValueError("cache architecture mismatch")
            self.cache=Cache(cache)
        else:self.cache=None
        self.reg=[0]*4;self.z=0;self.sp=0;self.pc=0;self.fetch_pc=0;self.halted=False;self.fetch_stopped=False
        self.memory=[0]*256;self.stack=[0]*256
        self.f=None;self.x=None;self.r=None;self.cycle=0;self.retired=[];self.cycles=[]
        self.stats={"forwarded":0,"load_use_stalls":0,"memory_stalls":0,"flushes":0,"flushed_instructions":0}
    def _fetch(self):
        pc=self.fetch_pc;self.fetch_pc=(pc+1)%256
        # A speculative invalid fetch is inert until it reaches execute.
        return {"pc":pc,"word":self.words[pc] if pc<len(self.words) else None}
    def _effect(self,item):
        pc,word=item["pc"],item["word"]
        if word is None:raise ValueError("unknown instruction fetch")
        d=decode(self.width,word);op=d["op"];a=d["ra"];b=d["rb"];imm=d["imm"]
        next_pc=(pc+1)%256;newreg=None;newsp=self.sp;writes=[];stack_writes=[];halt=False;latency=1;taken=False
        if op=="LDI":newreg=(a,imm)
        elif op=="MOV":newreg=(a,self.reg[b])
        elif op=="ADD":newreg=(a,(self.reg[a]+self.reg[b])&self.mask)
        elif op=="SUB":newreg=(a,(self.reg[a]-self.reg[b])&self.mask)
        elif op=="AND":newreg=(a,self.reg[a]&self.reg[b])
        elif op=="XOR":newreg=(a,self.reg[a]^self.reg[b])
        elif op in ("LOAD","STORE"):
            if self.cache:
                observed=self.cache.access("read" if op=="LOAD" else "write",imm,self.reg[a] if op=="STORE" else None)
                latency=observed["cycles"]
                if op=="LOAD" and observed["value"]!=self.memory[imm]:raise RuntimeError("cache/architectural memory disagreement")
            if op=="LOAD":newreg=(a,self.memory[imm])
            else:writes=[(imm,self.reg[a])]
        elif op in ("JMP","CALL") or op=="JZ" and self.z:
            next_pc=imm;taken=True
        if op in ("PUSH","CALL"):
            if self.sp>=256:raise ValueError("stack overflow")
            stack_writes=[(self.sp,(pc+1)%256 if op=="CALL" else self.reg[a])];newsp+=1
        if op in ("POP","RET"):
            if self.sp==0:raise ValueError("stack underflow")
            newsp-=1
            if op=="POP":newreg=(a,self.stack[newsp])
            else:
                next_pc=self.stack[newsp]
                if next_pc>255:raise ValueError("invalid return address")
                taken=True
        if op=="HALT":halt=True;next_pc=pc;taken=True
        return {"pc":pc,"word":word,"next_pc":next_pc,"reg":newreg,"sp":newsp,"halt":halt,"writes":writes,"stack_writes":stack_writes,"taken":taken,"latency":latency,"op":op}
    def _retire(self,e):
        if self.pc!=e["pc"]:raise RuntimeError("retirement order violation")
        self.pc=e["next_pc"];self.sp=e["sp"];self.halted=e["halt"]
        if e["reg"] is not None:
            a,v=e["reg"];self.reg[a]=v;self.z=int(v==0)
        for a,v in e["writes"]:self.memory[a]=v
        for a,v in e["stack_writes"]:self.stack[a]=v
        result={"pc":e["pc"],"word":e["word"],"next_pc":self.pc,"registers":list(self.reg),"z":self.z,"sp":self.sp,"halted":int(self.halted),"writes":list(e["writes"]),"stack_writes":list(e["stack_writes"]),"cycle":self.cycle}
        self.retired.append(result)
    def step(self):
        if self.halted and self.f is self.x is self.r is None:return False
        self.cycle+=1;events=[];last=None
        if self.r is not None:
            last=self.r;self._retire(last);events.append({"retired":last["pc"]});self.r=None
        if self.x is not None:
            item=self.x
            if "effect" not in item:
                if item["word"] is not None and last and last["reg"] is not None:
                    d=decode(self.width,item["word"]);register=last["reg"][0]
                    if register in dependencies(d):
                        self.stats["forwarded"]+=1;events.append({"forwarded_register":register,"from_pc":last["pc"],"to_pc":item["pc"]})
                e=self._effect(item);item["effect"]=e;item["remaining"]=e["latency"]
            item["remaining"]-=1
            if item["remaining"]>0:
                self.stats["memory_stalls"]+=1;events.append({"memory_stall":item["remaining"]})
            else:
                self.r=item["effect"];self.x=None
                if self.r["taken"]:
                    self.stats["flushes"]+=1
                    if self.f is not None:self.stats["flushed_instructions"]+=1;events.append({"flushed_pc":self.f["pc"]})
                    self.f=None;self.fetch_pc=self.r["next_pc"]
                    if self.r["halt"]:self.fetch_stopped=True
        if self.x is None and self.f is not None:
            hazard=False
            if self.r and self.r["op"] in ("LOAD","POP") and self.r["reg"] is not None and self.f["word"] is not None:
                try:hazard=self.r["reg"][0] in dependencies(decode(self.width,self.f["word"]))
                except ValueError:pass # invalid speculation will fault only in X
            if hazard:self.stats["load_use_stalls"]+=1;events.append({"load_use_stall":self.f["pc"]})
            else:self.x=self.f;self.f=None
        if self.f is None and not self.fetch_stopped and not self.halted:self.f=self._fetch()
        self.cycles.append({"cycle":self.cycle,"F":None if self.f is None else self.f["pc"],"X":None if self.x is None else self.x["pc"],"R":None if self.r is None else self.r["pc"],
                            "valid":{"F":self.f is not None,"X":self.x is not None,"R":self.r is not None},"events":events})
        return True
    def run(self,max_cycles=10000):
        integer(max_cycles,1,100000,"cycle cap")
        try:
            while self.cycle<max_cycles and self.step():pass
            complete=self.halted and self.f is self.x is self.r is None
            if complete and self.cache and self.cache.logical_memory()!=self.memory:raise RuntimeError("cache coherence failure")
            return {"status":"HALTED" if complete else "LIMIT","model":"three-stage cycle model; not gate-level pipeline or hardware timing",
                    "cycles":self.cycle,"retirements":list(self.retired),"timeline":list(self.cycles),"stats":dict(self.stats),"cpi":self.cycle/len(self.retired) if self.retired else None,
                    "memory":list(self.memory),"cache":self.cache.snapshot() if self.cache else None,"program_hash":digest({"width":self.width,"words":list(self.words)})}
        except ValueError as e:
            return {"status":"FAULT","reason":str(e),"cycles":self.cycle,"retirements":list(self.retired),"timeline":list(self.cycles),"stats":dict(self.stats)}

def run_pipeline(words,width=8,cache=None,max_cycles=10000):
    return Pipeline(words,width,cache).run(max_cycles)
