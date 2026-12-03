import itertools
import unittest
from aethercircuit.logic import Bits,gate,resolve,arithmetic,mux,tri,concat
from aethercircuit.components import evaluate,initial_state,ports,KINDS

class LogicTests(unittest.TestCase):
    def test_explicit_tables(self):
        alphabet="01XZ"
        tables={"and":["0000","01XX","0XXX","0XXX"],
                "or":["01XX","1111","X1XX","X1XX"],
                "xor":["01XX","10XX","XXXX","XXXX"]}
        for kind,table in tables.items():
            for a,b in itertools.product(range(4),repeat=2):
                result=table[a][b]
                self.assertEqual(gate(kind,Bits(alphabet[a]),Bits(alphabet[b])).text,result)
                neg={"and":"nand","or":"nor","xor":"xnor"}[kind]
                self.assertEqual(gate(neg,Bits(alphabet[a]),Bits(alphabet[b])).text,{"0":"1","1":"0","X":"X"}[result])
        for a,b,s in itertools.product(alphabet,repeat=3):
            expected=a if s=="0" else b if s=="1" else a if a==b else "X"
            self.assertEqual(mux(Bits(a),Bits(b),Bits(s)).text,expected)
            self.assertEqual(tri(Bits(a),Bits(s)).text,"Z" if s=="0" else a if s=="1" else "Z" if a=="Z" else "X")

    def test_resolution_permutations(self):
        for values in itertools.product("01XZ",repeat=3):
            count0=values.count("0");count1=values.count("1");countx=values.count("X")
            expected="X" if countx or count0 and count1 else "0" if count0 else "1" if count1 else "Z"
            for p in itertools.permutations(values):
                self.assertEqual(resolve(1,map(Bits,p)).text,expected)
        self.assertEqual(resolve(4096,[]).text,"Z"*4096)

    def test_arithmetic_integer_oracle(self):
        for w in range(1,6):
            n=1<<w
            for a,b,c,sub in itertools.product(range(n),range(n),range(2),(False,True)):
                result,flag,overflow=arithmetic(Bits.unsigned(w,a),Bits.unsigned(w,b),Bits(str(c)),sub)
                raw=a-b-c if sub else a+b+c
                self.assertEqual(result.number,raw%n)
                self.assertEqual(flag.number,int(a<b+c if sub else raw>=n))
                sa=a-n if a>=n//2 else a;sb=b-n if b>=n//2 else b
                signed=sa-sb-c if sub else sa+sb+c
                self.assertEqual(overflow.number,int(signed not in range(-n//2,n//2)))

    def test_width_and_order(self):
        self.assertEqual(Bits("10110").slice(3,1),Bits("011"))
        self.assertEqual(concat(Bits("10"),Bits("XZ")).text,"10XZ")
        self.assertEqual(Bits("1X").resize(4,"sign").text,"111X")
        for w in [0,4097,True]:
            with self.assertRaises(ValueError):Bits.fill(w)
        with self.assertRaises(ValueError):Bits.parse(2,"101")
        with self.assertRaises(ValueError):gate("and",Bits("1"),Bits("11"))

    def test_ram_unknown_write(self):
        p={"width":2,"addr_width":2,"depth":4,"initial":["00","01","10","11"]}
        state=initial_state("ram",p)
        i={"addr":Bits("0X"),"d":Bits("11"),"we":Bits("1"),"clk":Bits("1")}
        out,new,diag=evaluate("ram",p,i,state,Bits("0"))
        self.assertEqual([x.text for x in new],["XX","XX","10","11"])
        self.assertEqual([x.text for x in state],["00","01","10","11"])
        self.assertIn("UNKNOWN_WRITE_ADDRESS",diag)
