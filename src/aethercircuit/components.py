"""Registry and pure combinational / sequential transitions."""
from dataclasses import dataclass
from .logic import Bits, integer, gate, concat, mux, tri, arithmetic, zero_flag, possible_edge, merge

@dataclass(frozen=True)
class Port:
    direction: str
    width: int

def ports(kind,p):
    if not isinstance(p,dict):
        raise ValueError("params must be object")
    if kind.startswith("ext_"):
        from .extensions import port_specs
        return port_specs(kind,p)
    w = integer(p.get("width",1),1,256,"width")
    integer(p.get("delay",0),0,2**53-1,"delay")
    scalar = 1
    allowed = {"width","delay"}
    def io(ins,outs):
        return {**{k:Port("in",v) for k,v in ins.items()},**{k:Port("out",v) for k,v in outs.items()}}
    if kind in ("switch","constant","clock"):
        allowed |= {"initial"}
        Bits.parse(w,p.get("initial","0"*w))
        if kind=="clock":
            allowed |= {"high","low","phase"}
            if w!=1 or p.get("initial","0") not in ("0","1"):
                raise ValueError("clock requires known scalar initial")
            for key in ("high","low"):
                integer(p.get(key,1),1,2**53-1,key)
            integer(p.get("phase",0),0,2**53-1,"phase")
        result=io({},{"out":w})
    elif kind in ("probe","led"):
        result=io({"in":w},{})
    elif kind in ("not","buf","wire","increment"):
        result=io({"a":w},{"out":w})
    elif kind in ("and","or","xor","nand","nor","xnor"):
        allowed.add("inputs")
        n=integer(p.get("inputs",2),2,26,"inputs")
        result=io({chr(97+i):w for i in range(n)},{"out":w})
    elif kind in ("mux","tri"):
        result=io({"a":w,"sel":1,**({"b":w} if kind=="mux" else {})},{"out":w})
    elif kind=="split":
        allowed |= {"hi","lo"}
        lo=integer(p.get("lo",0),0,w-1,"lo")
        hi=integer(p.get("hi",w-1),lo,w-1,"hi")
        result=io({"a":w},{"out":hi-lo+1})
    elif kind=="join":
        allowed.add("parts")
        parts=p.get("parts",[1,1])
        if not isinstance(parts,list) or not 2<=len(parts)<=26:
            raise ValueError("join parts")
        parts=[integer(x,1,256,"part width") for x in parts]
        if sum(parts)!=w:
            raise ValueError("join total width")
        result=io({chr(97+i):x for i,x in enumerate(parts)},{"out":w})
    elif kind=="resize":
        allowed |= {"out_width","mode"}
        out=integer(p.get("out_width",w),1,256,"out_width")
        Bits.fill(w).resize(out,p.get("mode","zero"))
        result=io({"a":w},{"out":out})
    elif kind in ("decoder","encoder"):
        allowed.add("bits")
        n=integer(p.get("bits",2),1,8,"bits")
        result=io({"a":n if kind=="decoder" else 1<<n},{"out":1<<n if kind=="decoder" else n,"valid":1})
    elif kind=="zero_detect":
        result=io({"a":w},{"out":1})
    elif kind=="compare":
        result=io({"a":w,"b":w},{"eq":1,"lt":1,"gt":1})
    elif kind in ("add","sub","full_adder","half_adder"):
        if kind.endswith("adder") and w!=1:
            raise ValueError("half/full adder width must be one")
        result=io({"a":w,"b":w,**({"cin":1} if kind!="half_adder" else {})},{"out":w,"carry":1,"overflow":1,"zero":1,"sign":1})
    elif kind in ("shl","shr"):
        result=io({"a":w,"b":w},{"out":w})
    elif kind=="alu":
        result=io({"a":w,"b":w,"op":3},{"out":w,"carry":1,"overflow":1,"zero":1,"sign":1})
    elif kind in ("dff","register","counter","latch"):
        allowed |= {"initial","reset_value","reset_mode","edge"}
        Bits.parse(w,p.get("initial","X"*w))
        Bits.parse(w,p.get("reset_value","0"*w))
        if p.get("reset_mode","async") not in ("async","sync") or p.get("edge","rising") not in ("rising","falling"):
            raise ValueError("invalid reset or edge")
        result=io({"en":1,"reset":1,**({"clk":1} if kind!="latch" else {}),**({"d":w} if kind!="counter" else {})},{"out":w})
    elif kind in ("ram","rom"):
        allowed |= {"addr_width","depth","initial","fill"}
        aw=integer(p.get("addr_width",8),1,16,"address width")
        depth=integer(p.get("depth",1<<aw),1,min(65536,1<<aw),"depth")
        Bits.parse(w,p.get("fill","X"*w))
        initial=p.get("initial",[])
        if not isinstance(initial,list) or len(initial)>depth:
            raise ValueError("invalid memory initialization")
        for v in initial:
            Bits.parse(w,v)
        result=io({"addr":aw,**({"d":w,"we":1,"clk":1} if kind=="ram" else {})},{"out":w})
    else:
        raise ValueError(f"unknown component {kind}")
    if set(p)-allowed:
        raise ValueError(f"{kind}: unknown params {sorted(set(p)-allowed)}")
    return result

KINDS=("switch","constant","clock","probe","led","not","buf","wire","and","or","xor","nand","nor","xnor","mux","tri","split","join","resize","decoder","encoder","compare","zero_detect","half_adder","full_adder","add","sub","increment","shl","shr","alu","dff","register","counter","latch","ram","rom")
STATEFUL={"dff","register","counter","latch","ram","rom"}
SOURCES={"switch","constant","clock"}

def initial_state(kind,p):
    w=p.get("width",1)
    if kind in ("ram","rom"):
        depth=p.get("depth",1<<p.get("addr_width",8))
        return [Bits.parse(w,v).normalized() for v in p.get("initial",[])] + [Bits.parse(w,p.get("fill","X"*w)).normalized()]*(depth-len(p.get("initial",[])))
    if kind in STATEFUL:
        return Bits.parse(w,p.get("initial","X"*w)).normalized()
    return None

def evaluate(kind,p,i,state=None,previous_clock=Bits("X"),monitor=True):
    """Return outputs, replacement state, diagnostic codes; never mutate inputs."""
    if kind.startswith("ext_"):
        from .extensions import evaluate as extension_evaluate
        return extension_evaluate(kind,p,i)
    w=p.get("width",1)
    unknown=Bits.fill(w)
    diagnostics=[]
    a=i.get("a"); b=i.get("b")
    if kind in SOURCES or kind in ("led","probe"):
        return {},state,diagnostics
    if kind in ("not","buf","wire","and","or","xor","nand","nor","xnor"):
        out=gate(kind,*i.values())
    elif kind=="mux":
        out=mux(a,b,i["sel"])
    elif kind=="tri":
        out=tri(a,i["sel"])
    elif kind=="split":
        out=a.slice(p.get("hi",w-1),p.get("lo",0))
    elif kind=="join":
        # Pins are a,b,... in declared MSB-first order, independent of mapping insertion.
        out=concat(*(i[k] for k in sorted(i)))
    elif kind=="resize":
        out=a.resize(p.get("out_width",w),p.get("mode","zero"))
    elif kind=="increment":
        out=arithmetic(a,Bits.unsigned(w,1),Bits("0"))[0]
    elif kind in ("decoder","encoder"):
        n=p.get("bits",2)
        valid=Bits("X")
        out=Bits.fill((1<<n) if kind=="decoder" else n)
        if a.known:
            if kind=="decoder":
                out=Bits.unsigned(1<<n,1<<a.number); valid=Bits("1")
            elif a.text.count("1")==1:
                out=Bits.unsigned(n,a.number.bit_length()-1); valid=Bits("1")
            else:
                valid=Bits("0"); diagnostics.append("INVALID_ENCODER")
        return {"out":out,"valid":valid},state,diagnostics
    elif kind=="zero_detect":
        out=zero_flag(a)
    elif kind=="compare":
        return {k:Bits(str(int(f(a.number,b.number)))) if a.known and b.known else Bits("X") for k,f in (("eq",lambda x,y:x==y),("lt",lambda x,y:x<y),("gt",lambda x,y:x>y))},state,diagnostics
    elif kind in ("shl","shr"):
        out=unknown if not a.known or not b.known else Bits.unsigned(w,0 if b.number>=w else ((a.number<<b.number)&((1<<w)-1) if kind=="shl" else a.number>>b.number))
    elif kind in ("add","sub","half_adder","full_adder","alu"):
        op=i["op"].number if kind=="alu" else (1 if kind=="sub" else 0)
        if op in (0,1):
            out,carry,overflow=arithmetic(a,b,i.get("cin",Bits("0")),op==1)
        elif op in (2,3,4):
            out=gate({2:"and",3:"or",4:"xor"}[op],a,b); carry=overflow=Bits("0")
        elif op in (5,6):
            out=evaluate("shl" if op==5 else "shr",p,{"a":a,"b":b})[0]["out"]; carry=overflow=Bits("0") if out.known else Bits("X")
        else:
            out=unknown; carry=overflow=Bits("X"); diagnostics.append("INVALID_ALU_OP")
        return {"out":out,"carry":carry,"overflow":overflow,"zero":zero_flag(out) if out.known or kind=="alu" else Bits("X"),"sign":Bits(out.text[0])},state,diagnostics
    elif kind in ("dff","register","counter","latch"):
        reset=i["reset"].normalized()
        reset_value=Bits.parse(w,p.get("reset_value","0"*w)).normalized()
        capture=(arithmetic(state,Bits.unsigned(w,1),Bits("0"))[0] if kind=="counter" else i["d"].normalized())
        normal=mux(state,capture,i["en"].normalized())
        edge=Bits("1") if kind=="latch" else (Bits(possible_edge(previous_clock,i["clk"],p.get("edge","rising")=="rising")) if monitor else Bits("0"))
        sync=p.get("reset_mode","async")=="sync"
        if sync:
            normal=mux(normal,reset_value,reset)
        if edge.text=="X":
            next_state=unknown
        else:
            next_state=normal if edge.text=="1" else state
        if not sync:
            next_state=mux(next_state,reset_value,reset)
        return {"out":next_state},next_state,diagnostics
    elif kind in ("ram","rom"):
        addr=i["addr"]
        index=addr.number
        next_state=state
        if kind=="ram" and monitor:
            edge=possible_edge(previous_clock,i["clk"])
            enable=i["we"].normalized()
            if edge!="0" and enable.text!="0":
                if index is not None and index>=len(state):
                    diagnostics.append("INVALID_WRITE_ADDRESS")
                else:
                    next_state=list(state)
                    data=i["d"].normalized()
                    if index is not None:
                        next_state[index]=data if edge=="1" and enable.text=="1" else merge(state[index],data)
                    else:
                        for k in range(len(state)):
                            if all(bit in "XZ" or bit==actual for bit,actual in zip(addr.text,format(k,f"0{addr.width}b"))):
                                next_state[k]=unknown
                        diagnostics.append("UNKNOWN_WRITE_ADDRESS")
        if index is None or index>=len(next_state):
            out=unknown; diagnostics.append("UNKNOWN_READ_ADDRESS" if index is None else "INVALID_READ_ADDRESS")
        else:
            out=next_state[index]
        return {"out":out},next_state,diagnostics
    else:
        raise ValueError(f"unsupported component {kind}")
    return {"out":out},state,diagnostics
