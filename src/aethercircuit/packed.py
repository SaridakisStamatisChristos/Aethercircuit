"""Opt-in packed integer bit planes; exact four-state values, reference fallback."""
from functools import lru_cache
from .logic import Bits,same_width,integer

GATES=frozenset(("and","or","xor","nand","nor","xnor","not","buf","wire"))

@lru_cache(maxsize=8192)
def planes(v):
    return tuple(int(v.text.translate(str.maketrans({x:"1" if x==k else "0" for x in "01XZ"})),2) for k in "01XZ")

@lru_cache(maxsize=8192)
def unpack(w,z,o,x,f):
    out=[]
    for i in range(w-1,-1,-1):
        bit=1<<i
        out.append("0" if z&bit else "1" if o&bit else "Z" if f&bit else "X")
    return Bits("".join(out))

def gate(kind,*values):
    w=same_width(values);mask=(1<<w)-1
    if kind in ("not","buf","wire"):
        if len(values)!=1:raise ValueError("unary arity")
        z,o,x,f=planes(values[0])
        if kind=="wire":return values[0]
        if kind=="not":z,o=o,z
        return unpack(w,z,o,x|f,0)
    if kind not in GATES or len(values)<2:raise ValueError("invalid gate")
    op={"nand":"and","nor":"or","xnor":"xor"}.get(kind,kind)
    z,o,parity,known=(0,mask,0,mask) if op=="and" else (mask,0,0,mask)
    for v in values:
        a,b,_,_=planes(v)
        if op=="and":z|=a;o&=b
        elif op=="or":z&=a;o|=b
        else:parity^=b;known&=a|b
    if op=="xor":o=parity&known;z=known&~o
    if kind in ("nand","nor","xnor"):z,o=o,z
    return unpack(w,z,o,mask&~(z|o),0)

def resolve(width,drivers):
    integer(width,1,4096,"width")
    z=o=x=0;mask=(1<<width)-1
    for v in drivers:
        if v.width!=width:raise ValueError("driver width mismatch")
        a,b,c,_=planes(v);z|=a;o|=b;x|=c
    bad=(z&o)|x;active=z|o|x
    return unpack(width,z&~bad,o&~bad,bad,mask&~active)

def mux(a,b,sel):
    w=same_width((a,b))
    if sel.width!=1:raise ValueError("select width")
    if sel.text=="0":return a
    if sel.text=="1":return b
    z,o,x,f=(u&v for u,v in zip(planes(a),planes(b)))
    return unpack(w,z,o,((1<<w)-1)&~(z|o|f),f)

def evaluate(kind,p,inputs,state,previous,monitor):
    if kind in GATES:return {"out":gate(kind,*inputs.values())},state,[]
    if kind=="mux":return {"out":mux(inputs["a"],inputs["b"],inputs["sel"])},state,[]
    if kind=="tri":return {"out":mux(Bits.fill(inputs["a"].width,"Z"),inputs["a"],inputs["sel"])},state,[]
    from .components import evaluate as reference
    return reference(kind,p,inputs,state,previous,monitor)
