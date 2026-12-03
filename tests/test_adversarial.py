"""Counterexamples and independent four-state full-sweep trace oracle."""
import copy
import itertools
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import zipfile
import json
from aethercircuit import Simulator,compile_design
from aethercircuit.sim import SimulationError
from aethercircuit.logic import Bits
from aethercircuit.model import load_project,design_hash,expand_stimuli
from aethercircuit.storage import save_project,load_bundle,export_bundle,workspace_path
from aethercircuit.studio import Studio
from aethercircuit.lab import vcd
from test_sim import project,inst,net,stim
ROOT=Path(__file__).resolve().parents[1]

class BoundaryTests(unittest.TestCase):
    def test_seeded_feedback_nonconvergence_and_delayed(self):
        p=project([inst("s","switch"),inst("zero","constant"),inst("m","mux"),inst("n","not")],
            [net("sel",("s","out"),("m","sel")),net("zero",("zero","out"),("m","a")),net("feedback",("n","out"),("m","b")),net("q",("m","out"),("n","a"))],simulation={"max_delta":20})
        s=Simulator(compile_design(p),[stim(1,"s","1")])
        with self.assertRaisesRegex(SimulationError,"NON_CONVERGENT"):s.run(2)
        self.assertFalse(s.complete)
        self.assertTrue(s.design.scc)
        with self.assertRaises(SimulationError):s.run(2)
        p["modules"][0]["instances"][-1]["params"]["delay"]=1
        s=Simulator(compile_design(p),[stim(3,"s","1")]).run(12)
        self.assertTrue(s.complete)
        self.assertGreater(len([c for c in s.trace if c.signal=="main/q"]),5)

    def test_clock_data_next_delta(self):
        p=project([inst("d","switch"),inst("c","switch"),inst("e","constant",initial="1"),inst("r","constant"),inst("b","buf"),inst("q","dff")],
            [net("raw",("d","out"),("b","a")),net("data",("b","out"),("q","d")),net("clk",("c","out"),("q","clk")),net("en",("e","out"),("q","en")),net("reset",("r","out"),("q","reset")),net("q",("q","out"))])
        s=Simulator(compile_design(p),[stim(1,"d","1"),stim(1,"c","1"),stim(2,"c","0"),stim(3,"c","1")]).run(3)
        self.assertEqual(s.value_at("main/q",1),"0")
        self.assertEqual(s.value_at("main/q",3),"1")

    def test_ram_read_after_write(self):
        p=project([inst("d","switch"),inst("c","switch"),inst("e","constant",initial="1"),inst("r","constant"),inst("w","switch",initial="1"),inst("addr","constant",width=1),inst("mem","ram",width=1,addr_width=1,fill="0"),inst("q","dff")],
            [net("data",("d","out"),("mem","d")),net("clk",("c","out"),("mem","clk"),("q","clk")),net("we",("w","out"),("mem","we")),net("en",("e","out"),("q","en")),net("rst",("r","out"),("q","reset")),net("addr",("addr","out"),("mem","addr")),net("read",("mem","out"),("q","d")),net("q",("q","out"))])
        s=Simulator(compile_design(p),[stim(1,"d","1"),stim(1,"c","1"),stim(2,"c","0"),stim(2,"w","0"),stim(3,"c","1")]).run(3)
        self.assertEqual(s.value_at("main/read",1),"1")
        self.assertEqual(s.value_at("main/q",1),"0")
        self.assertEqual(s.value_at("main/q",3),"1")

    def test_ambiguous_clock_and_reset(self):
        p=project([inst("d","constant",initial="1"),inst("c","switch"),inst("e","constant",initial="1"),inst("r","switch"),inst("q","dff",initial="0")],
            [net("d",("d","out"),("q","d")),net("c",("c","out"),("q","clk")),net("e",("e","out"),("q","en")),net("r",("r","out"),("q","reset")),net("q",("q","out"))])
        s=Simulator(compile_design(p),[stim(1,"c","X"),stim(2,"r","1"),stim(3,"c","1")]).run(3)
        self.assertEqual(s.value_at("main/q",1),"X")
        self.assertEqual(s.value_at("main/q",2),"0")
        self.assertEqual(s.value_at("main/q",3),"0")

    def test_caps_cancel_and_atomic_batch(self):
        p=project([inst("a","switch"),inst("b","switch")],[net("a",("a","out")),net("b",("b","out"))],simulation={"max_events":2})
        d=compile_design(p)
        s=Simulator(d,[stim(1,"a","1")])
        with self.assertRaisesRegex(SimulationError,"EVENT_LIMIT"):s.run(1)
        self.assertEqual(s.snapshot()["main/a"],"0")
        self.assertFalse(s.complete)
        s=Simulator(d);s.cancel()
        with self.assertRaisesRegex(SimulationError,"CANCELLED"):s.run(0)
        self.assertFalse(s.complete)

    def test_reference_full_sweep_exact_delta_trace(self):
        rng=random.Random(81273)
        alpha="01XZ";tables={"and":["0000","01XX","0XXX","0XXX"],"or":["01XX","1111","X1XX","X1XX"],"xor":["01XX","10XX","XXXX","XXXX"]}
        for _ in range(50):
            nodes=[inst("a","switch"),inst("b","switch")];nets=[net("a",("a","out")),net("b",("b","out"))];eq=[]
            for j in range(9):
                k=f"g{j}";op=rng.choice(list(tables));a,b=rng.choices(range(len(nets)),k=2)
                nodes.append(inst(k,op));nets[a]["endpoints"].append([k,"a"]);nets[b]["endpoints"].append([k,"b"]);nets.append(net(k,(k,"out")));eq.append((k,op,nets[a]["id"],nets[b]["id"]))
            initial=[rng.choice(alpha) for _ in range(2)];later=[rng.choice(alpha) for _ in range(2)]
            d=compile_design(project(nodes,nets))
            s=Simulator(d,[stim(t,k,v) for t,values in ((0,initial),(5,later)) for k,v in zip(("a","b"),values)]).run(5)
            state={n["id"]:"Z" for n in nets};last={};trace=[]
            for tick,values in ((0,initial),(5,later)):
                pending=dict(zip(("a","b"),values));delta=0
                while pending:
                    for k,v in sorted(pending.items()):
                        old=state[k]
                        if v!=old:trace.append((tick,delta,"main/"+k,old,v));state[k]=v
                    pending={}
                    for k,op,a,b in eq:
                        v=tables[op][alpha.index(state[a])][alpha.index(state[b])]
                        if last.get(k)!=v:pending[k]=v;last[k]=v
                    delta+=1
                self.assertLess(delta,12)
            self.assertEqual([(c.tick,c.delta,c.signal,c.old,c.new) for c in s.trace],trace)

    def test_vcd_independent_parser(self):
        p=load_project(ROOT/"examples/cpu8/cpu8.acircuit.json");s=Simulator(compile_design(p),p["testbenches"][0]["stimuli"]).run(45)
        names={};values={};ticks=[];widths={}
        for line in vcd(s).splitlines():
            if line.startswith("$var "):
                _,_,width,id,name,_=line.split();names[id]=name[1:];widths[id]=int(width)
            elif line.startswith("#"):ticks.append(int(line[1:]))
            elif line.startswith("b"):
                value,id=line[1:].split();values[id]=value.upper()
            elif line and line[0] in "01xz" and not line.startswith("$"):values[line[1:]]=line[0].upper()
        self.assertEqual(ticks,sorted(set(ticks)))
        self.assertEqual({names[k]:v for k,v in values.items()},s.snapshot())
        self.assertTrue(all(len(v)==widths[k] for k,v in values.items()))

    def test_persistence_failure_and_recovery(self):
        p=load_project(ROOT/"examples/arithmetic/half-adder.acircuit.json")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"project.acircuit.json";save_project(path,p);old=path.read_bytes()
            p["name"]="changed"
            with patch("aethercircuit.storage.os.replace",side_effect=OSError("injected")):
                with self.assertRaises(OSError):save_project(path,p)
            self.assertEqual(path.read_bytes(),old)
            bundle=root/"project.zip";export_bundle(p,bundle,root)
            restored,assets=load_bundle(bundle)
            self.assertEqual(design_hash(restored),design_hash(p));self.assertEqual(assets,{})
            with zipfile.ZipFile(root/"bad.zip","w") as z:z.writestr("../bad","evil")
            with self.assertRaises(ValueError):load_bundle(root/"bad.zip")
            for bad in ["../bad","/etc/passwd","C:/temp/file","NUL","abc:stream","a//b"]:
                with self.assertRaises(ValueError):workspace_path(root,bad)
            studio=Studio(root);studio.edit(p,0)
            restarted=Studio(root);self.assertTrue(restarted.snapshot()["recovery_available"]);restarted.recover(0)
            self.assertEqual(restarted.project,p)

    def test_pulse_clock_stimuli(self):
        events=[{"op":"pulse","tick":1,"driver":"main/a","duration":2,"value":"1","restore":"0"},
                {"op":"clock","tick":4,"driver":"main/b","initial":"0","high":2,"low":1,"cycles":2}]
        rows=expand_stimuli(events,10)
        self.assertEqual([x["tick"] for x in rows],[1,3,4,5,7,8,10])
        with self.assertRaises(ValueError):expand_stimuli(events,9)

    def test_input_direction_and_unused_invalid_module(self):
        bad={"id":"bad","ports":[{"id":"i","direction":"in","width":1}],"instances":[inst("s","switch")],"nets":[net("n",("@","i"),("s","out"))]}
        p=project([],[],[bad])
        with self.assertRaisesRegex(ValueError,"driven internally"):compile_design(p)
