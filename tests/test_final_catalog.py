"""Independent per-kind contract coverage; no expected value from producer."""
import itertools
import unittest
from aethercircuit import Bits,Simulator,compile_design
from aethercircuit.components import evaluate,initial_state,KINDS,ports
from aethercircuit.geometry import symbol_geometry
from test_sim import project,inst,net,stim

ALPHA="01XZ"
def bits(s):return Bits(s)
def binary(n,w):return format(n,f"0{w}b")
def result(kind,p,**i):
    out,_,diag=evaluate(kind,p,{k:bits(v) for k,v in i.items()})
    return {k:v.text for k,v in out.items()},diag
def inv(x):return {"0":"1","1":"0","X":"X","Z":"X"}[x]
def consensus(a,b):return a if a==b else "X"

class FinalCatalog(unittest.TestCase):
    def test_gate_truth_tables(self):
        tables={"and":("0000","01XX","0XXX","0XXX"),
                "or":("01XX","1111","X1XX","X1XX"),
                "xor":("01XX","10XX","XXXX","XXXX")}
        for a in ALPHA:
            for k,expected in (("not",inv(a)),("buf",a.replace("Z","X")),("wire",a)):
                self.assertEqual(result(k,{},a=a)[0],{"out":expected})
        for a,b,c in itertools.product(ALPHA,repeat=3):
            for k,t in tables.items():
                ref=t[ALPHA.index(a)][ALPHA.index(b)]
                ref=t[ALPHA.index(ref)][ALPHA.index(c)]
                self.assertEqual(result(k,{"inputs":3},a=a,b=b,c=c)[0],{"out":ref})
                neg={"and":"nand","or":"nor","xor":"xnor"}[k]
                self.assertEqual(result(neg,{"inputs":3},a=a,b=b,c=c)[0],{"out":inv(ref)})
            self.assertEqual(result("mux",{},a=a,b=b,sel=c)[0],{"out":a if c=="0" else b if c=="1" else consensus(a,b)})
            self.assertEqual(result("tri",{},a=a,sel=c)[0],{"out":"Z" if c=="0" else a if c=="1" else consensus("Z",a)})

    def test_bus_and_comparison_contracts(self):
        for aa in itertools.product(ALPHA,repeat=3):
            a="".join(aa)
            self.assertEqual(result("zero_detect",{"width":3},a=a)[0],{"out":"0" if "1" in a else "1" if a=="000" else "X"})
            self.assertEqual(result("increment",{"width":3},a=a)[0],{"out":binary((int(a,2)+1)%8,3) if set(a)<={"0","1"} else "XXX"})
            for lo in range(3):
                for hi in range(lo,3):
                    self.assertEqual(result("split",{"width":3,"lo":lo,"hi":hi},a=a)[0],{"out":a[2-hi:3-lo]})
            for mode,w,expected in (("zero",5,"00"+a),("sign",5,a[0]*2+a),("truncate",2,a[-2:])):
                self.assertEqual(result("resize",{"width":3,"out_width":w,"mode":mode},a=a)[0],{"out":expected})
            self.assertEqual(result("join",{"width":3,"parts":[1,2]},a=a[:1],b=a[1:])[0],{"out":a})
        for a,b in itertools.product(("00","01","10","11","X0","0Z","XX","ZZ"),repeat=2):
            expected={"eq":"X","lt":"X","gt":"X"}
            if set(a+b)<={"0","1"}:
                x,y=int(a,2),int(b,2);expected={"eq":str(int(x==y)),"lt":str(int(x<y)),"gt":str(int(x>y))}
            self.assertEqual(result("compare",{"width":2},a=a,b=b)[0],expected)
        for a in map("".join,itertools.product(ALPHA,repeat=2)):
            out,_=result("decoder",{"bits":2},a=a)
            self.assertEqual(out,{"out":binary(1<<int(a,2),4),"valid":"1"} if set(a)<={"0","1"} else {"out":"XXXX","valid":"X"})
        for a in map("".join,itertools.product(ALPHA,repeat=4)):
            out,diag=result("encoder",{"bits":2},a=a)
            if set(a)-{"0","1"}:self.assertEqual(out,{"out":"XX","valid":"X"})
            elif a.count("1")==1:self.assertEqual(out,{"out":binary(3-a.index("1"),2),"valid":"1"})
            else:
                self.assertEqual(out,{"out":"XX","valid":"0"});self.assertIn("INVALID_ENCODER",diag)

    def test_arithmetic_catalog_and_flags(self):
        for kind in ("half_adder","full_adder","add","sub"):
            for w in ((1,) if kind.endswith("adder") else (1,2,3,4,5)):
                n=1<<w
                for a,b,c in itertools.product(range(n),range(n),(0,) if kind=="half_adder" else (0,1)):
                    kwargs={"a":binary(a,w),"b":binary(b,w)}
                    if kind!="half_adder":kwargs["cin"]=str(c)
                    raw=a-b-c if kind=="sub" else a+b+c
                    sa=a if a<n//2 else a-n;sb=b if b<n//2 else b-n
                    signed=sa-sb-c if kind=="sub" else sa+sb+c
                    expected={"out":binary(raw%n,w),"carry":str(int(raw<0 if kind=="sub" else raw>=n)),"overflow":str(int(not -n//2<=signed<n//2)),"zero":str(int(raw%n==0)),"sign":str(int(raw%n>=n//2))}
                    self.assertEqual(result(kind,{"width":w},**kwargs)[0],expected)
                kwargs={"a":"X"*w,"b":"0"*w}
                if kind!="half_adder":kwargs["cin"]="1"
                self.assertEqual(result(kind,{"width":w},**kwargs)[0],{"out":"X"*w,"carry":"X","overflow":"X","zero":"X","sign":"X"})
        for a,b in itertools.product(range(16),repeat=2):
            for k,v in (("shl",(a<<b)%16),("shr",a>>b)):
                self.assertEqual(result(k,{"width":4},a=binary(a,4),b=binary(b,4))[0],{"out":binary(v,4)})
                self.assertEqual(result(k,{"width":4},a="00X1",b=binary(b,4))[0],{"out":"XXXX"})

    def test_sources_indicators_and_every_symbol(self):
        p=project([inst("s","switch",initial="Z"),inst("c","constant",initial="X"),inst("clk","clock",initial="0",high=3,low=2),inst("led","led"),inst("probe","probe")],
            [net("s",("s","out"),("led","in")),net("c",("c","out"),("probe","in")),net("clk",("clk","out"))])
        sim=Simulator(compile_design(p),[stim(1,"s","1"),stim(4,"s","0")]).run(10)
        for t in range(11):
            self.assertEqual(sim.value_at("main/s",t),"Z" if t==0 else "1" if t<4 else "0")
            self.assertEqual(sim.value_at("main/c",t),"X")
            self.assertEqual(sim.value_at("main/clk",t),"1" if t%5>=2 else "0")
        for kind in KINDS:
            params={"width":2,"parts":[1,1]} if kind=="join" else {}
            self.assertTrue(ports(kind,params))
            for rotation in (0,90,180,270):
                symbol=symbol_geometry(inst("g",kind,**params),[0,0,164,164],rotation)
                self.assertTrue(symbol["paths"],kind)
                for path in symbol["paths"]:
                    self.assertTrue(all(0<=x<=164 and 0<=y<=164 for x,y in path),kind)

    def test_falling_edge_sync_reset_and_rom_immutability(self):
        for kind in ("dff","register","counter"):
            for old,new in (("1","0"),("0","1"),("1","1"),("0","0")):
                for en,reset in itertools.product("01",repeat=2):
                    inputs={"clk":bits(new),"en":bits(en),"reset":bits(reset)}
                    if kind!="counter":inputs["d"]=bits("11")
                    out,state,_=evaluate(kind,{"width":2,"edge":"falling","reset_mode":"sync"},inputs,bits("01"),bits(old))
                    expected=("00" if reset=="1" else ("10" if kind=="counter" else "11") if en=="1" else "01") if (old,new)==("1","0") else "01"
                    self.assertEqual((out["out"].text,state.text),(expected,expected))
        p={"width":2,"addr_width":2,"depth":3,"initial":["11","0Z"],"fill":"01"}
        s=initial_state("rom",p)
        for address,expected in (("00","11"),("01","0X"),("10","01"),("11","XX"),("XZ","XX")):
            out,state,_=evaluate("rom",p,{"addr":bits(address)},s)
            self.assertEqual(out["out"].text,expected)
            self.assertEqual([x.text for x in state],["11","0X","01"])
