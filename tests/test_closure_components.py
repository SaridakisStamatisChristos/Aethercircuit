"""Independent tuple/vector, transition and memory scoreboards for A/B closure."""
import itertools
import random
import unittest
from aethercircuit import Bits,Simulator,compile_design
from aethercircuit.logic import gate,resolve,concat,arithmetic
from aethercircuit.components import evaluate,initial_state,KINDS,ports
from aethercircuit.model import loads,ProjectFormatError
from test_sim import project,inst,net,stim

def binary(v,w):
    return format(v % (1<<w),f"0{w}b")

def merge_ref(a,b):
    return "".join(x if x==y else "X" for x,y in zip(a,b))

class ComponentClosure(unittest.TestCase):
    def test_wide_tuple_oracle(self):
        rng=random.Random(92173)
        alpha="01XZ"
        tables={"and":("0000","01XX","0XXX","0XXX"),
                "or":("01XX","1111","X1XX","X1XX"),
                "xor":("01XX","10XX","XXXX","XXXX")}
        for width in (1,2,31,64,127,256,1024,4096):
            for _ in range(7):
                a,b,c=["".join(rng.choices(alpha,k=width)) for _ in range(3)]
                for op,tbl in tables.items():
                    expected="".join(tbl[alpha.index(x)][alpha.index(y)] for x,y in zip(a,b))
                    self.assertEqual(gate(op,Bits(a),Bits(b)).text,expected)
                expected=""
                for col in zip(a,b,c):
                    present=set(col)-{"Z"}
                    expected+=("Z" if not present else next(iter(present)) if len(present)==1 else "X")
                self.assertEqual(resolve(width,map(Bits,(a,b,c))).text,expected)
                self.assertEqual(resolve(width,map(Bits,(c,a,b))).text,expected)
                lo=rng.randrange(width);hi=rng.randrange(lo,width)
                self.assertEqual(Bits(a).slice(hi,lo).text,a[::-1][lo:hi+1][::-1])
                n=1<<width;x=rng.randrange(n);y=rng.randrange(n)
                for sub in (False,True):
                    out,flag,ov=arithmetic(Bits.unsigned(width,x),Bits.unsigned(width,y),Bits("1"),sub)
                    self.assertEqual(out.number,(x-y-1 if sub else x+y+1)%n)
                    self.assertEqual(flag.number,int(x<y+1 if sub else x+y+1>=n))

    def test_alu_known_and_unknown(self):
        for w in range(1,6):
            for a,b,op in itertools.product(range(1<<w),range(1<<w),range(8)):
                actual,_,diag=evaluate("alu",{"width":w},{"a":Bits(binary(a,w)),"b":Bits(binary(b,w)),"op":Bits(binary(op,3))})
                if op==7:
                    self.assertEqual(actual["out"].text,"X"*w)
                    self.assertIn("INVALID_ALU_OP",diag);continue
                expected=(a+b,a-b,a&b,a|b,a^b,a<<b,a>>b)[op]%(1<<w)
                self.assertEqual(actual["out"].number,expected)
                self.assertEqual(actual["zero"].number,int(expected==0))
                self.assertEqual(actual["sign"].number,int(expected>=1<<(w-1)))
        for op in (0,1,5,6):
            actual,_,_=evaluate("alu",{"width":2},{"a":Bits("XZ"),"b":Bits("01"),"op":Bits(binary(op,3))})
            self.assertEqual(actual["out"].text,"XX")
            self.assertEqual(actual["carry"].text,"X")

    def test_catalog_pure_evaluation_and_pin_order(self):
        for kind in KINDS:
            params={"width":2,"parts":[1,1]} if kind=="join" else {}
            spec=ports(kind,params)
            inputs={k:Bits.fill(v.width,"0") for k,v in spec.items() if v.direction=="in"}
            out,_,_=evaluate(kind,params,inputs,initial_state(kind,params),Bits("0"),False)
            for k,value in out.items():self.assertEqual(value.width,spec[k].width,kind)
        out,_,_=evaluate("join",{"width":3,"parts":[2,1]},{"b":Bits("0"),"a":Bits("1Z")})
        self.assertEqual(out["out"].text,"1Z0")
        for a in range(4):
            out,_,_=evaluate("decoder",{"bits":2},{"a":Bits(binary(a,2))})
            self.assertEqual(out["out"].number,1<<a)
        for a in range(16):
            out,_,_=evaluate("encoder",{"bits":2},{"a":Bits(binary(a,4))})
            positions=[i for i in range(4) if a & (1<<i)]
            self.assertEqual(out["valid"].number,int(len(positions)==1))
            self.assertEqual(out["out"].number,positions[0] if len(positions)==1 else None)

    def test_register_latch_counter_reference(self):
        for kind in ("dff","register","counter","latch"):
            for state,data,en,reset,old,new in itertools.product(("00","10","0X","11"),("00","1Z","11"),"01XZ","01XZ","01XZ","01XZ"):
                p={"width":2,"reset_mode":"async"}
                capture=(binary(int(state,2)+1,2) if "X" not in state else "XX") if kind=="counter" else data.replace("Z","X")
                normal=state if en=="0" else capture if en=="1" else merge_ref(state,capture)
                if kind!="latch":
                    if old==new or old=="1" or new=="0":normal=state
                    elif (old,new)!=("0","1"):normal="XX"
                want="00" if reset=="1" else normal if reset=="0" else merge_ref(normal,"00")
                inputs={"en":Bits(en),"reset":Bits(reset)}
                if kind!="counter":inputs["d"]=Bits(data)
                if kind!="latch":inputs["clk"]=Bits(new)
                out,stored,_=evaluate(kind,p,inputs,Bits(state),Bits(old))
                self.assertEqual(stored.text,want,(kind,state,data,en,reset,old,new))
                self.assertEqual(out["out"].text,want)

    def test_memory_independent_scoreboard(self):
        rng=random.Random(773)
        p={"width":3,"addr_width":3,"depth":5,"fill":"001"}
        state=initial_state("ram",p);ref=["001"]*5
        for _ in range(500):
            addr="".join(rng.choices("0011XZ",k=3))
            data="".join(rng.choices("01XZ",k=3)).replace("Z","X")
            enable=rng.choice("01XZ")
            previous=[v.text for v in state]
            out,new,diag=evaluate("ram",p,{"addr":Bits(addr),"d":Bits(data),"we":Bits(enable),"clk":Bits("1")},state,Bits("0"))
            possible=[i for i in range(8) if all(x in "XZ" or x==y for x,y in zip(addr,binary(i,3)))]
            if enable!="0":
                if len(possible)==1:
                    n=possible[0]
                    if n<5:ref[n]=data if enable=="1" else merge_ref(ref[n],data)
                    else:self.assertIn("INVALID_WRITE_ADDRESS",diag)
                else:
                    for n in possible:
                        if n<5:ref[n]="XXX"
                    self.assertIn("UNKNOWN_WRITE_ADDRESS",diag)
            want=ref[possible[0]] if len(possible)==1 and possible[0]<5 else "XXX"
            self.assertEqual(out["out"].text,want)
            self.assertEqual([x.text for x in new],ref)
            self.assertEqual([x.text for x in state],previous)
            state=new
        rom=initial_state("rom",{"width":2,"addr_width":2,"depth":3,"initial":["10"]})
        for address,expected in (("00","10"),("01","XX"),("11","XX"),("0X","XX")):
            out,_,_=evaluate("rom",{"width":2},{"addr":Bits(address)},rom)
            self.assertEqual(out["out"].text,expected)

    def test_independent_hierarchical_state_and_external_ports(self):
        child={"id":"cell","ports":[{"id":x,"direction":d,"width":1} for x,d in (("d","in"),("clk","in"),("q","out"))],
            "instances":[inst("q","dff"),inst("one","constant",initial="1"),inst("zero","constant")],
            "nets":[net("d",("@","d"),("q","d")),net("clk",("@","clk"),("q","clk")),net("q",("q","out"),("@","q")),net("en",("one","out"),("q","en")),net("rst",("zero","out"),("q","reset"))]}
        p=project([inst("x","module",module="cell"),inst("y","module",module="cell")],
            [net("a",("@","a"),("x","d")),net("b",("@","b"),("y","d")),net("clk",("@","clk"),("x","clk"),("y","clk")),net("x",("x","q"),("@","x")),net("y",("y","q"),("@","y"))],[child])
        p["modules"][0]["ports"]=[{"id":x,"direction":d,"width":1} for x,d in (("a","in"),("b","in"),("clk","in"),("x","out"),("y","out"))]
        d=compile_design(p)
        with self.assertRaises(TypeError):d.nodes["bad"]=None
        with self.assertRaises(TypeError):d.config["max_tick"]=0
        events=[stim(0,"@a","0"),stim(0,"@b","1"),stim(0,"@clk","0"),stim(1,"@clk","1"),stim(2,"@clk","0"),stim(2,"@a","1"),stim(2,"@b","0"),stim(3,"@clk","1")]
        s=Simulator(d,events).run(3)
        for tick,x,y in ((0,"X","X"),(1,"0","1"),(2,"0","1"),(3,"1","0")):
            self.assertEqual((s.value_at("main/@x",tick),s.value_at("main/@y",tick)),(x,y))
        self.assertEqual(s.states["main/x/q"].text,"1")
        self.assertEqual(s.states["main/y/q"].text,"0")

    def test_strict_json_boundaries(self):
        for invalid in ("1e999","NaN","["+("["*70)+"0"+("]"*70)+"]",'{"a":0,"a":1}'):
            with self.assertRaises(ProjectFormatError):loads(invalid)
