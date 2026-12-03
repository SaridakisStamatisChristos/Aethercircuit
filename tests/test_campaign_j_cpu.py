"""Independent interpreter oracle for every extended CPU retirement."""
import itertools
import random
import unittest
from aethercircuit.isa import assemble,disassemble,encode,decode,OPS
from aethercircuit.cpu_extended import build_cpu,from_assembly,retirements
from aethercircuit import Simulator,compile_design
from aethercircuit.sim import SimulationError

def oracle(words,w,limit=256):
    pc=0;sp=0;regs=[0]*4;mem=[0]*256;stack=[0]*256;z=0;mask=(1<<w)-1;halted=0
    for k in range(limit):
        old=pc;word=words[pc];op=word>>(w+4);a=(word>>(w+2))&3;b=(word>>w)&3;imm=word&mask
        pc=(pc+1)%256;writes=[];stack_writes=[];updated=False
        if op==1:regs[a]=imm;updated=True
        elif op==2:regs[a]=regs[b];updated=True
        elif op==3:regs[a]=(regs[a]+regs[b])&mask;updated=True
        elif op==4:regs[a]=(regs[a]-regs[b])&mask;updated=True
        elif op==5:regs[a]&=regs[b];updated=True
        elif op==6:regs[a]^=regs[b];updated=True
        elif op==7:regs[a]=mem[imm];updated=True
        elif op==8:mem[imm]=regs[a];writes=[(imm,regs[a])]
        elif op==9:pc=imm
        elif op==10:
            if z:pc=imm
        elif op==11:stack[sp]=regs[a];stack_writes=[(sp,regs[a])];sp+=1
        elif op==12:sp-=1;regs[a]=stack[sp];updated=True
        elif op==13:stack[sp]=pc;stack_writes=[(sp,pc)];sp+=1;pc=imm
        elif op==14:sp-=1;pc=stack[sp]
        elif op==15:halted=1;pc=old
        if updated:z=int(regs[a]==0)
        yield {"pc":old,"word":word,"next_pc":pc,"registers":list(regs),"z":z,"sp":sp,"halted":halted,"writes":writes,"stack_writes":stack_writes,"tick":15+20*k}
        if halted:return

class CampaignJCPU(unittest.TestCase):
    def test_assembly_roundtrip_all_ops_and_invalid(self):
        for w in (8,16):
            rows=[encode(w,op,**({"ra":2,"imm":7} if op in ("LDI","LOAD","STORE") else {"ra":1,"rb":3} if op in ("MOV","ADD","SUB","AND","XOR") else {"imm":17} if op in ("JMP","JZ","CALL") else {"ra":3} if op in ("PUSH","POP") else {})) for op in OPS]
            rows.append(1) # raw invalid reserved fields in NOP
            self.assertEqual(assemble(disassemble(rows,w),w)["words"],rows)
            for op,word in zip(OPS,rows):self.assertEqual(decode(w,word)["op"],op)
        for text in ("label: NOP\nlabel: HALT","JMP missing","LDI R4, 1","CALL 256","LDI R0, 256",".include path","LDI R0, __import__()"):
            with self.assertRaises(ValueError):assemble(text)
    def test_every_opcode_graph_retirement_both_widths(self):
        source="""NOP
LDI R0, 5
LDI R1, 3
MOV R2, R0
ADD R2, R1
AND R2, R0
XOR R2, R2
JZ taken
LDI R3, 99
taken: SUB R0, R1
STORE R0, 9
LOAD R3, 9
PUSH R3
POP R1
CALL func
JMP end
func: ADD R3, R1
RET
end: HALT
"""
        for w in (8,16):
            result=from_assembly(source,w);p=result["project"];words=result["assembly"]["words"]
            self.assertEqual(list(retirements(p)),list(oracle(words,w)))
            self.assertEqual({m["id"] for m in p["modules"]},{"main","core","regfile"})
            self.assertTrue(any(i["kind"]=="ram" for i in p["modules"][1]["instances"]))
    def test_seeded_arithmetic_and_wrap(self):
        rng=random.Random(44)
        for w in (8,16):
            words=[encode(w,"LDI",ra=i,imm=rng.randrange(1<<w)) for i in range(4)]
            for _ in range(20):words.append(encode(w,rng.choice(("ADD","SUB","AND","XOR","MOV")),ra=rng.randrange(4),rb=rng.randrange(4)))
            words.append(encode(w,"HALT"))
            self.assertEqual(list(retirements(build_cpu(words,w))),list(oracle(words,w)))
    def test_unknown_fetch_invalid_word_stack_underflow(self):
        for words in ([1],[encode(8,"POP",ra=0)],[encode(8,"NOP")]):
            p=build_cpu(list(words),8)
            s=Simulator(compile_design(p),[{"tick":1,"driver":"main/rst","value":"0"}])
            with self.assertRaisesRegex(SimulationError,"CPU_UNKNOWN_CONTROL"):s.run(35)
        p=build_cpu([encode(8,"HALT")],8)
        sim=Simulator(compile_design(p),[{"tick":1,"driver":"main/rst","value":"0"}]).run(35)
        self.assertEqual(sim.value_at("main/halted",35),"1")
        self.assertEqual(sim.value_at("main/pc",35),"00000000")
