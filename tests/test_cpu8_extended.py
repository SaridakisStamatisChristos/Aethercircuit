import random
import unittest
from pathlib import Path
from aethercircuit import Simulator,compile_design
from aethercircuit.cpu8 import with_program,retirements
from aethercircuit.model import load_project
from test_cpu8 import oracle
PROJECT=Path(__file__).resolve().parents[1]/"examples/cpu8/cpu8.acircuit.json"

class ExtendedCPU(unittest.TestCase):
    def test_seeded_programs_and_pc_wrap(self):
        base=load_project(PROJECT);rng=random.Random(274)
        for _ in range(8):
            program=[(rng.randrange(9),rng.randrange(256)) for _ in range(25)]+[(255,0)]
            ram=[rng.randrange(256) for _ in range(256)]
            self.assertEqual(list(retirements(with_program(base,program,ram))),list(oracle(program,ram)))
        program=[(9,255)]+[(0,0)]*255
        self.assertEqual(list(retirements(with_program(base,program),4)),list(oracle(program,[],4)))

    def test_halt_stability_and_reset_preserves_ram(self):
        p=load_project(PROJECT);d=compile_design(p)
        s=Simulator(d,[{"tick":1,"driver":"main/reset","value":"0"},{"tick":80,"driver":"main/reset","value":"1"},{"tick":81,"driver":"main/reset","value":"0"}])
        s.run(45);before=s.snapshot();ram=tuple(s.states["main/cpu/data"])
        s.run(75)
        for k in ("pc","acc","z","halted"):self.assertEqual(before["main/"+k],s.snapshot()["main/"+k])
        self.assertEqual(ram,tuple(s.states["main/cpu/data"]))
        s.run(80);self.assertEqual([s.snapshot()["main/"+k] for k in ("pc","acc","z","halted")],["00000000","00000000","1","0"])
        self.assertEqual(ram,tuple(s.states["main/cpu/data"]))

    def test_memory_copy_program(self):
        base=load_project(PROJECT)
        # load source; store destination; reload destination; halt
        program=[(2,7),(3,33),(2,33),(255,0)]
        ram=[0]*256;ram[7]=173
        self.assertEqual(list(retirements(with_program(base,program,ram))),list(oracle(program,ram)))
