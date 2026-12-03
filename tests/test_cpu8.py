import unittest
from pathlib import Path
from aethercircuit.model import load_project
from aethercircuit.cpu8 import with_program,retirements
from aethercircuit import compile_design,run_testbench
from aethercircuit.sim import SimulationError

PROJECT=Path(__file__).resolve().parents[1]/"examples/cpu8/cpu8.acircuit.json"

def oracle(program,ram,limit=256):
    memory=[0]*256;memory[:len(ram)]=ram
    a=pc=0;z=1
    for _ in range(limit):
        old=pc;op,arg=program[pc];pc=(pc+1)%256;writes=[];halt=0
        if op==1:a=arg
        elif op==2:a=memory[arg]
        elif op==3:memory[arg]=a;writes=[(arg,a)]
        elif op==4:a=(a+memory[arg])%256
        elif op==5:a=(a-memory[arg])%256
        elif op==6:a&=memory[arg]
        elif op==7:a|=memory[arg]
        elif op==8:a^=memory[arg]
        elif op==9 or op==10 and z or op==11 and not z:pc=arg
        elif op==255:halt=1;pc=old
        if op in (1,2,4,5,6,7,8):z=int(a==0)
        yield old,op,arg,pc,a,z,halt,writes
        if halt:return

class CPU8Tests(unittest.TestCase):
    def test_editable_cpu_example(self):
        p=load_project(PROJECT)
        run_testbench(compile_design(p),p["testbenches"][0])
    def test_all_opcodes_against_independent_interpreter(self):
        p=load_project(PROJECT)
        programs=[
            [(1,250),(4,0),(5,1),(6,2),(7,3),(8,4),(3,5),(2,5),(0,0),(255,0)],
            [(1,0),(10,3),(255,0),(11,5),(1,3),(11,7),(255,0),(9,9),(255,0),(255,0)],
            [(1,1),(5,0),(11,1),(255,0)],
        ]
        for program in programs:
            ram=[7,3,15,16,2]
            self.assertEqual(list(retirements(with_program(p,program,ram),80)),list(oracle(program,ram,80)))
    def test_invalid_opcode(self):
        p=with_program(load_project(PROJECT),[(42,0)])
        with self.assertRaisesRegex(SimulationError,"CPU_UNKNOWN_CONTROL"):list(retirements(p))
