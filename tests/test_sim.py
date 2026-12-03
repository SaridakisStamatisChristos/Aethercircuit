import copy
import itertools
import json
import random
import unittest
from pathlib import Path
from aethercircuit import compile_design,Simulator,run_testbench
from aethercircuit.sim import SimulationError
from aethercircuit.model import load_project,loads
from aethercircuit.lab import truth_table,export_trace,AssertionFailure

ROOT=Path(__file__).resolve().parents[1]
def project(instances,nets,modules=(),simulation=None):
    return {"schema_version":1,"project_id":"test","name":"Test","top_module":"main",
        "modules":[{"id":"main","ports":[],"instances":instances,"nets":nets},*modules],
        "layout":{},"simulation":simulation or {},"testbenches":[]}
def inst(id,kind,**params):return {"id":id,"kind":kind,"params":params}
def net(id,*eps,width=1):return {"id":id,"width":width,"endpoints":[list(e) for e in eps]}
def stim(t,id,v):return {"tick":t,"driver":"main/"+id,"value":v}

class SimTests(unittest.TestCase):
    def test_half_adder_and_reorder(self):
        p=load_project(ROOT/"examples/arithmetic/half-adder.acircuit.json")
        d=compile_design(p); bench=p["testbenches"][0]; s=run_testbench(d,bench)
        self.assertEqual(s.value_at("main/carry_wire",1),"1")
        q=copy.deepcopy(p);q["modules"][0]["instances"].reverse();q["modules"][0]["nets"].reverse()
        for n in q["modules"][0]["nets"]:n["endpoints"].reverse()
        d2=compile_design(q)
        self.assertEqual(d.hash,d2.hash)
        self.assertEqual(s.trace_hash(),Simulator(d2,reversed(bench["stimuli"])).run(1).trace_hash())
        rows=list(truth_table(d,["main/a","main/b"],["main/sum_wire","main/carry_wire"]))
        for row in rows:
            a,b=map(int,row["inputs"].values())
            self.assertEqual(list(row["outputs"].values()),[str(a^b),str(a&b)])
        bad=copy.deepcopy(bench);bad["expect"][0]["value"]="0"
        with self.assertRaises(AssertionFailure):run_testbench(d,bad)

    def test_transport(self):
        p=project([inst("s","switch"),inst("b","buf",delay=5)],
            [net("a",("s","out"),("b","a")),net("z",("b","out"))])
        s=Simulator(compile_design(p),[stim(10,"s","1"),stim(11,"s","0")]).run(16)
        self.assertEqual(s.value_at("main/z",14),"0")
        self.assertEqual(s.value_at("main/z",15),"1")
        self.assertEqual(s.value_at("main/z",16),"0")

    def test_same_batch_and_initial_edge(self):
        p=project([inst("d","switch"),inst("c","switch",initial="1"),inst("e","constant",initial="1"),inst("r","constant"),inst("q","dff")],
            [net("data",("d","out"),("q","d")),net("clk",("c","out"),("q","clk")),net("en",("e","out"),("q","en")),net("rst",("r","out"),("q","reset")),net("q",("q","out"))])
        s=Simulator(compile_design(p),[stim(1,"c","0"),stim(2,"c","1"),stim(2,"d","1")]).run(2)
        self.assertEqual(s.value_at("main/q",0),"X")
        self.assertEqual(s.value_at("main/q",2),"1")

    def test_hierarchy(self):
        child={"id":"inverter","ports":[{"id":"i","direction":"in","width":1},{"id":"o","direction":"out","width":1}],
            "instances":[inst("g","not")],"nets":[net("in",("@","i"),("g","a")),net("out",("@","o"),("g","out"))]}
        p=project([inst("s","switch"),inst("x","module",module="inverter"),inst("y","module",module="inverter")],
            [net("a",("s","out"),("x","i")),net("b",("x","o"),("y","i")),net("z",("y","o"))],[child])
        s=Simulator(compile_design(p),[stim(2,"s","1")]).run(2)
        self.assertEqual(s.value_at("main/z",2),"1")
        self.assertEqual(s.value_at("main/x/out",2),"0")
        child["instances"].append(inst("cycle","module",module="inverter"))
        with self.assertRaisesRegex(ValueError,"recursive"):compile_design(p)

    def test_sparse_and_conflict(self):
        p=project([inst("s","switch")],[net("a",("s","out"))])
        d=compile_design(p);s=Simulator(d,[stim(10**12,"s","1")]).run(10**12)
        self.assertEqual(s.events,2)
        with self.assertRaises(ValueError):Simulator(d,[stim(1,"s","0"),stim(1,"s","1")])
        self.assertIn("#1000000000000",export_trace(s,"vcd"))

    def test_validation(self):
        with self.assertRaises(ValueError):loads('{"a":1,"a":2}')
        p=project([inst("s","switch")],[net("a",("s","out"),width=2)])
        with self.assertRaisesRegex(ValueError,"width mismatch"):compile_design(p)
        p=project([inst("s","switch")],[net("a",("s","out")),net("b",("s","out"))])
        with self.assertRaisesRegex(ValueError,"double-connected"):compile_design(p)

    def test_random_dag_against_full_sweep(self):
        rng=random.Random(741)
        for case in range(30):
            nodes=[inst("a","switch"),inst("b","switch")]
            nets=[net("a",("a","out")),net("b",("b","out"))]
            equations=[]
            for j in range(12):
                k=f"g{j}";op=rng.choice(["and","or","xor"])
                i1,i2=rng.choices(range(len(nets)),k=2)
                nodes.append(inst(k,op));nets[i1]["endpoints"].append([k,"a"]);nets[i2]["endpoints"].append([k,"b"])
                nets.append(net(k,(k,"out")));equations.append((op,i1,i2))
            d=compile_design(project(nodes,nets))
            for a,b in itertools.product(range(2),repeat=2):
                reference=[a,b]
                for op,i,j in equations:
                    x,y=reference[i],reference[j];reference.append({"and":x&y,"or":x|y,"xor":x^y}[op])
                s=Simulator(d,[stim(0,"a",str(a)),stim(0,"b",str(b))]).run(0)
                for n,v in zip(nets,reference):self.assertEqual(s.value_at("main/"+n["id"],0),str(v))
