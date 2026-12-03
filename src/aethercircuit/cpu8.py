"""CPU8 observation and ROM authoring. Execution is exclusively the circuit graph."""
from copy import deepcopy
from .logic import Bits
from .compiler import compile_design
from .sim import Simulator,SimulationError

OPS={"NOP":0,"LDI":1,"LDA":2,"STA":3,"ADD":4,"SUB":5,"AND":6,"OR":7,"XOR":8,"JMP":9,"JZ":10,"JNZ":11,"HALT":255}

def rom_words(program):
    if len(program)>256:raise ValueError("program too long")
    words=[]
    for op,arg in program:
        if isinstance(op,str):op=OPS[op]
        words.append(Bits.unsigned(8,op).text+Bits.unsigned(8,arg).text)
    return words

def with_program(project,program,ram=None):
    p=deepcopy(project)
    core=next(m for m in p["modules"] if m["id"]=="core")
    nodes={n["id"]:n for n in core["instances"]}
    nodes["program"]["params"]["initial"]=rom_words(program)
    if ram is not None:nodes["data"]["params"]["initial"]=[Bits.unsigned(8,v).text for v in ram]
    return p

def retirements(project,limit=256):
    """Observe settled pre-edge and post-edge values; reject unknown control before rising edge."""
    s=Simulator(compile_design(project),[{"tick":1,"driver":"main/reset","value":"0"}])
    s.run(4)
    for k in range(limit):
        edge=5+10*k
        old=s.snapshot()
        def get(snap,n):return Bits(snap["main/"+n]).number
        pc,op,arg,z,valid=(get(old,n) for n in ("pc","opcode","operand","z","valid"))
        if pc is None or op is None or arg is None or valid!=1 or op in (10,11) and z is None:
            raise SimulationError("CPU_UNKNOWN_CONTROL",edge,{"pc":pc,"opcode":op,"operand":arg,"z":z})
        if get(old,"halted")==1:return
        if get(old,"active")!=1 or get(old,"write") not in (0,1):
            raise SimulationError("CPU_UNKNOWN_CONTROL",edge,"active/write control")
        before=tuple(s.states["main/cpu/data"])
        we=get(old,"write")
        s.run(edge)
        new=s.snapshot()
        after=tuple(s.states["main/cpu/data"])
        writes=[]
        if we:
            if after[arg].text!=old["main/acc"].replace("Z","X") or any(a!=b for i,(a,b) in enumerate(zip(before,after)) if i!=arg):
                raise SimulationError("CPU_MEMORY_CONTRACT",edge,"write address/data mismatch")
            writes=[(arg,after[arg].number)]
        elif before!=after:raise SimulationError("CPU_MEMORY_CONTRACT",edge,"write without enable")
        if get(new,"retired")!=1 or we!=int(op==3):
            raise SimulationError("CPU_RETIREMENT_CONTRACT",edge,"control mismatch")
        yield (pc,op,arg,get(new,"pc"),get(new,"acc"),get(new,"z"),get(new,"halted"),writes)
        if get(new,"halted")==1:return
        s.run(edge+9)
