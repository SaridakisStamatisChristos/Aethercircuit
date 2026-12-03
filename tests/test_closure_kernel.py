"""R7 regressions: distinct stable/debug observations and transactional deltas."""
import unittest
from pathlib import Path
from aethercircuit import Simulator,compile_design
from aethercircuit.model import load_project
from aethercircuit.cpu8 import with_program
from aethercircuit.sim import SimulationError
from test_sim import project,inst,net,stim

class ClosureKernel(unittest.TestCase):
    def test_trace_limit_preflight_does_not_publish_partial_delta(self):
        p=project([inst("a","switch"),inst("b","switch")],
            [net("a",("a","out")),net("b",("b","out"))],
            simulation={"max_trace_bytes":60})
        s=Simulator(compile_design(p))
        with self.assertRaisesRegex(SimulationError,"TRACE_LIMIT"):s.run(0)
        self.assertEqual(s.snapshot(),{"main/a":"Z","main/b":"Z"})
        self.assertEqual(s.events,0)
        self.assertEqual(s.trace,[])
        self.assertEqual(s.trace_bytes,0)
        self.assertFalse(s.settled)
        self.assertFalse(s.complete)
        with self.assertRaises(ValueError):s.value_at("main/a",0)
        with self.assertRaises(SimulationError):s.step_delta()

    def test_debug_step_and_clock_edge(self):
        p=project([inst("c","clock",high=5,low=5),inst("b","not")],
            [net("clk",("c","out"),("b","a")),net("q",("b","out"))])
        s=Simulator(compile_design(p)).run(0)
        self.assertEqual(s.value_at("main/q",0),"1")
        s.step_delta()
        self.assertFalse(s.settled)
        self.assertEqual(s.value_at("main/clk",5,0),"1")
        with self.assertRaises(ValueError):s.value_at("main/q",5)
        self.assertTrue(s.step_clock(20))
        self.assertEqual(s.tick,5)
        self.assertEqual(s.value_at("main/q",5),"0")
        self.assertTrue(s.settled)
        self.assertTrue(s.step_clock(20))
        self.assertEqual(s.tick,10)

    def test_cpu8_generic_run_rejects_bad_instruction_without_retirement(self):
        p=with_program(load_project(Path(__file__).resolve().parents[1]/"examples/cpu8/cpu8.acircuit.json"),[(42,0)])
        s=Simulator(compile_design(p),[stim(1,"reset","0")])
        with self.assertRaisesRegex(SimulationError,"CPU_UNKNOWN_CONTROL"):s.run(5)
        self.assertEqual(s.snapshot()["main/pc"],"00000000")
        self.assertEqual(s.snapshot()["main/retired"],"0")
        self.assertFalse(s.complete)
        self.assertEqual(s.last_settled_tick,1)

    def test_cpu8_contract_part_of_design_identity(self):
        p=load_project(Path(__file__).resolve().parents[1]/"examples/cpu8/cpu8.acircuit.json")
        a=compile_design(p).hash
        del p["metadata"]["execution_contract"]
        self.assertNotEqual(a,compile_design(p).hash)
