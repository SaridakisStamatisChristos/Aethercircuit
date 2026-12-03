import tempfile
import time
import unittest
from pathlib import Path
from aethercircuit.studio import Studio
from aethercircuit.examples import catalog
from aethercircuit import Simulator,compile_design
from aethercircuit.model import load_project
from test_sim import project,inst,net

class StudioClosure(unittest.TestCase):
    def test_explicit_live_stimulus_replays(self):
        p=project([inst("s","switch")],[net("q",("s","out"))])
        sim=Simulator(compile_design(p));sim.step()
        sim.set_switch("main/s","1",2);sim.run(2)
        self.assertEqual(sim.value_at("main/q",2),"1");h=sim.trace_hash()
        sim.reset();sim.run(2);self.assertEqual(sim.trace_hash(),h)

    def test_example_catalog_and_export_worker(self):
        with tempfile.TemporaryDirectory() as td:
            s=Studio(td)
            name=next(x["id"] for x in catalog() if "half-adder" in x["id"])
            s.load_example(0,name)
            j=s.export_start(1,{"format":"svg","name":"circuit.svg"})
            deadline=time.monotonic()+10
            while s.exports.status()["state"]=="running" and time.monotonic()<deadline:time.sleep(.02)
            result=s.exports.status();self.assertEqual(result["state"],"done",result)
            self.assertTrue((Path(td)/"circuit.svg").is_file())
            with self.assertRaises(FileExistsError):s.export_start(1,{"format":"svg","name":"circuit.svg"})
            with self.assertRaises(ValueError):s.export_start(1,{"format":"svg","name":"../escape.svg"})
            s.exports.close()

    def test_job_failure_navigation_and_switch(self):
        p=project([inst("s","switch")],[net("q",("s","out"))])
        with tempfile.TemporaryDirectory() as td:
            s=Studio(td);s.edit(p,0);j=s.start(1,10)
            s.action(j["id"],"step")
            s.set_switch(j["id"],"main/s","1",3)
            s.action(j["id"],"resume");s.action(j["id"],"advance")
            self.assertEqual(s.trace_next("main/q",0,"next")["tick"],3)
            self.assertEqual(s.trace("main/q",3,3)["value"],"1")
