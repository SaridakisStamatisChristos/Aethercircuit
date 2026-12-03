"""Deterministic bounded word-addressed cache; same policy for trace/integrated mode."""
from dataclasses import dataclass
from .logic import integer
from .model import keys

@dataclass(frozen=True)
class CacheConfig:
    sets:int=4
    ways:int=1
    block_words:int=4
    replacement:str="lru"
    write_policy:str="write-back"
    hit_cycles:int=1
    miss_cycles:int=5
    write_cycles:int=2
    address_space:int=256
    width:int=16

    def validate(self):
        for name,lo,hi in (("sets",1,256),("ways",1,8),("block_words",1,32),("hit_cycles",1,1000),("miss_cycles",1,1000),("write_cycles",1,1000),("address_space",1,4096),("width",1,32)):
            integer(getattr(self,name),lo,hi,name)
        if self.sets&(self.sets-1) or self.block_words&(self.block_words-1) or self.address_space%self.block_words:
            raise ValueError("sets/block words must be powers of two and address space divisible by block words")
        if self.replacement not in ("lru","fifo") or self.write_policy not in ("write-back","write-through"):raise ValueError("unsupported cache policy")

@dataclass
class Line:
    tag:int
    words:list
    inserted:int
    touched:int
    dirty:bool=False

class Cache:
    def __init__(self,config=CacheConfig(),initial=None):
        if not isinstance(config,CacheConfig):raise ValueError("CacheConfig required")
        config.validate();self.config=config
        if initial is None:initial=[0]*config.address_space
        if not isinstance(initial,list) or len(initial)!=config.address_space:raise ValueError("initial memory extent")
        for value in initial:integer(value,0,(1<<config.width)-1,"memory word")
        self.memory=list(initial);self.initial=tuple(initial);self._cold()
    def _cold(self):
        self.lines=[[] for _ in range(self.config.sets)];self.serial=0
        self.stats={k:0 for k in ("hits","misses","writebacks","reads","writes","cycles","evictions")}
    def _address(self,address):
        c=self.config;integer(address,0,c.address_space-1,"word address")
        block,offset=divmod(address,c.block_words);tag,s=divmod(block,c.sets)
        return tag,s,offset
    def _block_base(self,tag,s):return (tag*self.config.sets+s)*self.config.block_words
    def _writeback(self,line,s):
        if not line.dirty:return 0
        start=self._block_base(line.tag,s)
        self.memory[start:start+self.config.block_words]=line.words
        line.dirty=False;self.stats["writebacks"]+=1
        return self.config.write_cycles
    def access(self,op,address,value=None):
        c=self.config
        if op not in ("read","write"):raise ValueError("invalid cache operation")
        if op=="read" and value is not None:raise ValueError("read does not accept a value")
        if op=="write":integer(value,0,(1<<c.width)-1,"memory word")
        tag,s,offset=self._address(address);self.serial+=1
        lines=self.lines[s];line=next((x for x in lines if x.tag==tag),None);hit=line is not None
        latency=c.hit_cycles;evicted=None;writeback=False
        if hit:self.stats["hits"]+=1
        else:
            self.stats["misses"]+=1;latency+=c.miss_cycles
            if len(lines)==c.ways:
                victim=min(lines,key=lambda x:(x.touched if c.replacement=="lru" else x.inserted,x.tag))
                evicted=victim.tag;writeback=victim.dirty;latency+=self._writeback(victim,s)
                lines.remove(victim);self.stats["evictions"]+=1
            base=self._block_base(tag,s)
            line=Line(tag,self.memory[base:base+c.block_words],self.serial,self.serial);lines.append(line)
        line.touched=self.serial
        if op=="write":
            self.stats["writes"]+=1;line.words[offset]=value
            if c.write_policy=="write-through":self.memory[address]=value;latency+=c.write_cycles
            else:line.dirty=True
        else:self.stats["reads"]+=1
        self.stats["cycles"]+=latency
        return {"op":op,"address":address,"value":line.words[offset],"hit":hit,"set":s,"tag":tag,"evicted_tag":evicted,"writeback":writeback,"cycles":latency}
    def flush(self):
        before=self.stats["writebacks"];cycles=0
        for s,lines in enumerate(self.lines):
            for line in sorted(lines,key=lambda l:l.tag):cycles+=self._writeback(line,s)
        self.stats["cycles"]+=cycles
        return {"writebacks":self.stats["writebacks"]-before,"cycles":cycles}
    def reset(self,preserve_memory=True):
        if type(preserve_memory) is not bool:raise ValueError("preserve_memory boolean required")
        if preserve_memory:self.flush()
        else:self.memory=list(self.initial)
        self._cold()
    def logical_memory(self):
        memory=list(self.memory)
        for s,lines in enumerate(self.lines):
            for l in lines:
                start=self._block_base(l.tag,s);memory[start:start+self.config.block_words]=l.words
        return memory
    def snapshot(self):
        return {"stats":dict(self.stats),"sets":[[{"tag":l.tag,"words":list(l.words),"dirty":l.dirty,"inserted":l.inserted,"touched":l.touched} for l in sorted(s,key=lambda l:l.tag)] for s in self.lines],"memory":self.logical_memory(),"backing":list(self.memory)}

def trace(config,operations,initial=None):
    if not isinstance(operations,list) or len(operations)>100000:raise ValueError("operation cap")
    cache=Cache(config,initial);rows=[]
    for op in operations:
        keys(op,("op",),("address","value","preserve_memory"))
        if op["op"]=="flush":
            if set(op)!={"op"}:raise ValueError("unexpected flush options")
            rows.append({"op":"flush",**cache.flush()})
        elif op["op"]=="reset":
            if set(op)-{"op","preserve_memory"}:raise ValueError("unexpected reset options")
            cache.reset(op.get("preserve_memory",True));rows.append({"op":"reset"})
        else:
            if "preserve_memory" in op:raise ValueError("unexpected access option")
            rows.append(cache.access(op["op"],op["address"],op.get("value")))
    return {"model":"word-addressed write-allocate cache; simulated cycles, not measured hardware latency","operations":rows,**cache.snapshot()}
