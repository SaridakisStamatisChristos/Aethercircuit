"""Editable AC-8v2 / AC-16v1 circuit generator. No software CPU in production datapath."""
from .isa import assemble,decode,word_width,OPS
from .logic import integer
from .compiler import compile_design
from .geometry import auto_layout
from .sim import Simulator,SimulationError

def binary(v,w):return format(v,f"0{w}b")

class Graph:
    def __init__(self,id):
        self.id=id;self.nets={};self.instances=[];self.ports=[];self.serial=0;self.constants={}
    def net(self,id,w):
        if id in self.nets:raise ValueError("duplicate internal net "+id)
        self.nets[id]={"id":id,"width":w,"endpoints":[]};return id
    def width(self,n):return self.nets[n]["width"]
    def attach(self,n,i,p):self.nets[n]["endpoints"].append([i,p])
    def inst(self,id,kind,p,connections):
        self.instances.append({"id":id,"kind":kind,"params":p})
        for pin,n in connections.items():self.attach(n,id,pin)
        return id
    def port(self,name,direction,w,n=None):
        self.ports.append({"id":name,"direction":direction,"width":w})
        if n is None:n=self.net(name,w)
        self.attach(n,"@",name);return n
    def unique(self,prefix):
        self.serial+=1;return f"{prefix}{self.serial}"
    def component(self,kind,p,inputs,w,name=None,pin="out"):
        id=name or self.unique(kind+"_")
        n=self.net(id,w);self.inst(id,kind,p,{**inputs,pin:n});return n
    def const(self,w,v):
        key=(w,v)
        if key not in self.constants:self.constants[key]=self.component("constant",{"width":w,"initial":binary(v,w)},{},w)
        return self.constants[key]
    def gate(self,kind,*args,name=None):
        w=self.width(args[0]);p={"width":w}
        if kind not in ("not","buf","wire"):p["inputs"]=len(args)
        return self.component(kind,p,{chr(97+i):v for i,v in enumerate(args)},w,name)
    def mux(self,a,b,s,name=None):
        w=self.width(a);return self.component("mux",{"width":w},{"a":a,"b":b,"sel":s},w,name)
    def slice(self,a,hi,lo=None,name=None):
        lo=hi if lo is None else lo
        return self.component("split",{"width":self.width(a),"hi":hi,"lo":lo},{"a":a},hi-lo+1,name)
    def resize(self,a,w,name=None):
        if w==self.width(a):return a
        return self.component("resize",{"width":self.width(a),"out_width":w,"mode":"zero" if w>self.width(a) else "truncate"},{"a":a},w,name)
    def reg(self,id,w,initial=0):
        n=self.net(id,w);self.inst(id,"register",{"width":w,"initial":binary(initial,w),"reset_value":binary(initial,w)},{"out":n});return n
    def control_reg(self,id,d,en,clk,rst):
        for p,n in (("d",d),("en",en),("clk",clk),("reset",rst)):self.attach(n,id,p)
    def add(self,a,b,sub=False,name=None):
        w=self.width(a);return self.component("sub" if sub else "add",{"width":w},{"a":a,"b":b,"cin":self.const(1,0)},w,name)
    def zero(self,a,name=None):return self.component("zero_detect",{"width":self.width(a)},{"a":a},1,name)
    def module(self):return {"id":self.id,"ports":self.ports,"instances":self.instances,"nets":list(self.nets.values())}

def register_file(w):
    g=Graph("regfile")
    ra=g.port("ra","in",2);rb=g.port("rb","in",2);wd=g.port("wd","in",w);we=g.port("we","in",1);clk=g.port("clk","in",1);rst=g.port("rst","in",1)
    dec=g.component("decoder",{"bits":2},{"a":ra},4,"write_decode")
    regs=[]
    for i in range(4):
        q=g.reg("r"+str(i),w);regs.append(q)
        en=g.gate("and",we,g.slice(dec,i))
        g.control_reg(q,wd,en,clk,rst);g.port(q,"out",w,q)
    def read(sel,name):
        lo=g.slice(sel,0);hi=g.slice(sel,1)
        return g.mux(g.mux(regs[0],regs[1],lo),g.mux(regs[2],regs[3],lo),hi,name)
    g.port("a","out",w,read(ra,"read_a"));g.port("b","out",w,read(rb,"read_b"))
    return g.module()

def build_cpu(words,width=8,*,name=None):
    iw=word_width(width);w=width
    if not isinstance(words,list) or not 1<=len(words)<=256:raise ValueError("program size")
    for v in words:integer(v,0,(1<<iw)-1,"instruction word")
    g=Graph("core");clk=g.port("clk","in",1);rst=g.port("rst","in",1)
    one=g.const(1,1);zero=g.const(1,0)
    phase=g.reg("phase",1);pc=g.reg("pc",8);sp=g.reg("sp",9);instruction=g.reg("instruction",iw);halted=g.reg("halted",1);z=g.reg("z",1);retired=g.reg("retired",1)
    active=g.gate("not",halted,name="active");fetch=g.gate("and",g.gate("not",phase),active,name="fetch");execute=g.gate("and",phase,active,name="execute")
    rom=g.component("rom",{"width":iw,"addr_width":8,"depth":256,"initial":[binary(x,iw) for x in words],"fill":"X"*iw},{"addr":pc},iw,"rom_word")
    g.control_reg(instruction,rom,fetch,clk,rst)
    opcode=g.slice(instruction,iw-1,iw-4,name="opcode")
    ra=g.slice(instruction,w+3,w+2,name="ra");rb=g.slice(instruction,w+1,w,name="rb")
    imm=g.slice(instruction,w-1,0,name="imm");addr=g.resize(imm,8)
    dec=g.component("decoder",{"bits":4},{"a":opcode},16,"decode")
    op={name:g.slice(dec,i,name="op_"+name.lower()) for i,name in enumerate(OPS)}
    def anyop(*names):return g.gate("or",*(op[k] for k in names)) if len(names)>1 else op[names[0]]
    def enabled(*names):return g.gate("and",execute,anyop(*names))
    write_reg=enabled("LDI","MOV","ADD","SUB","AND","XOR","LOAD","POP")
    reg_we=g.gate("wire",write_reg,name="reg_write")
    r_a=g.net("a",w);r_b=g.net("b",w);regs=[g.net("r"+str(i),w) for i in range(4)];wd=g.net("write_data",w)
    g.inst("registers","module",{"module":"regfile"},{"ra":ra,"rb":rb,"wd":wd,"we":reg_we,"clk":clk,"rst":rst,"a":r_a,"b":r_b,**{"r"+str(i):n for i,n in enumerate(regs)}})
    alu_op=g.const(3,0)
    for k,v in (("SUB",1),("AND",2),("XOR",4)):alu_op=g.mux(alu_op,g.const(3,v),op[k])
    alu=g.component("alu",{"width":w},{"a":r_a,"b":r_b,"op":alu_op},w,"alu_out")
    mem_write=g.gate("and",execute,op["STORE"],name="mem_write")
    data=g.net("data_read",w)
    g.inst("data","ram",{"width":w,"addr_width":8,"depth":256,"fill":"0"*w},{"addr":addr,"d":r_a,"we":mem_write,"clk":clk,"out":data})
    plus=g.add(sp,g.const(9,1),name="sp_plus");minus=g.add(sp,g.const(9,1),sub=True,name="sp_minus")
    pushing=anyop("PUSH","CALL");popping=anyop("POP","RET")
    stack_we=g.gate("and",execute,pushing,name="stack_write")
    stack_addr=g.resize(g.mux(minus,sp,pushing),8,name="stack_addr")
    pc_next=g.add(pc,g.const(8,1),name="pc_next")
    stack_data=g.mux(r_a,g.resize(pc_next,w),op["CALL"],name="stack_data")
    stack_read=g.net("stack_read",w)
    g.inst("stack","ram",{"width":w,"addr_width":8,"depth":256,"fill":"0"*w},{"addr":stack_addr,"d":stack_data,"we":stack_we,"clk":clk,"out":stack_read})
    g.control_reg(sp,g.mux(minus,plus,pushing),g.gate("and",execute,g.gate("or",pushing,popping)),clk,rst)
    value=imm
    value=g.mux(value,r_b,op["MOV"])
    value=g.mux(value,alu,anyop("ADD","SUB","AND","XOR"))
    value=g.mux(value,data,op["LOAD"])
    value=g.mux(value,stack_read,op["POP"])
    g.inst("writeback","wire",{"width":w},{"a":value,"out":wd})
    g.control_reg(z,g.zero(wd),reg_we,clk,rst)
    taken=g.gate("or",anyop("JMP","CALL"),g.gate("and",op["JZ"],z),name="jump_taken")
    next_pc=g.mux(pc_next,addr,taken)
    next_pc=g.mux(next_pc,g.resize(stack_read,8),op["RET"])
    g.control_reg(pc,next_pc,g.gate("and",execute,g.gate("not",op["HALT"])),clk,rst)
    g.control_reg(halted,one,enabled("HALT"),clk,rst)
    g.control_reg(phase,g.gate("not",phase),active,clk,rst)
    g.control_reg(retired,execute,one,clk,rst)
    debug=[phase,pc,sp,instruction,rom,opcode,ra,rb,imm,r_a,r_b,z,halted,active,fetch,execute,mem_write,stack_we,reg_we,data,stack_read,retired,wd,*regs]
    for n in debug:g.port(n,"out",g.width(n),n)
    main=Graph("main")
    c=main.component("clock",{"initial":"0","high":5,"low":5},{},1,"clk")
    reset=main.component("switch",{"initial":"1"},{},1,"rst")
    conn={"clk":c,"rst":reset}
    for n in debug:conn[n]=main.net(n,g.width(n))
    main.inst("core","module",{"module":"core"},conn)
    p={"schema_version":1,"project_id":"ac8_v2" if w==8 else "ac16_v1","name":name or f"AC-{w} two-phase teaching CPU",
       "top_module":"main","modules":[main.module(),g.module(),register_file(w)],"layout":{},"simulation":{"max_events":1000000},"testbenches":[],
       "metadata":{"execution_contract":"ac8-v2" if w==8 else "ac16-v1"}}
    compile_design(p)
    for m in p["modules"]:p["layout"][m["id"]]={"positions":auto_layout(p,m["id"])}
    return p

def from_assembly(source,width=8):
    program=assemble(source,width)
    return {"project":build_cpu(program["words"],width),"assembly":program}

def guard(design,read,edge):
    """Check observable control invariants only. Never computes next CPU state."""
    contract=design.execution_contract
    width=8 if contract=="ac8-v2" else 16
    values={k:read(k).number for k in ("rst","halted","phase","pc","sp","instruction","rom_word","z","a","b","data_read","stack_read","active","execute","mem_write","stack_write","reg_write")}
    if values["rst"]==1 or values["halted"]==1:return
    if edge!="1" or values["rst"]!=0 or values["halted"]!=0 or values["phase"] not in (0,1) or values["pc"] is None or values["sp"] is None:
        raise ValueError("unknown CPU control")
    if values["phase"]==0:
        if values["rom_word"] is None:raise ValueError("unknown instruction fetch")
        return
    if values["instruction"] is None or any(values[k] is None for k in ("z","a","b","active","execute","mem_write","stack_write","reg_write")):raise ValueError("unknown execution control")
    d=decode(width,values["instruction"]);op=d["op"]
    if op in ("PUSH","CALL") and values["sp"]>=256:raise ValueError("stack overflow")
    if op in ("POP","RET") and values["sp"]==0:raise ValueError("stack underflow")
    if op in ("POP","RET") and values["stack_read"] is None or op=="LOAD" and values["data_read"] is None:raise ValueError("unknown memory read")
    if op=="RET" and values["stack_read"]>255:raise ValueError("invalid return address")
    if values["active"]!=1 or values["execute"]!=1 or values["mem_write"]!=int(op=="STORE") or values["stack_write"]!=int(op in ("PUSH","CALL")) or values["reg_write"]!=int(op in ("LDI","MOV","ADD","SUB","AND","XOR","LOAD","POP")):raise ValueError("control decode mismatch")

def retirements(project,limit=256):
    integer(limit,1,4096,"retirement cap")
    d=compile_design(project)
    if d.execution_contract not in ("ac8-v2","ac16-v1"):raise ValueError("not extended CPU")
    width=8 if d.execution_contract=="ac8-v2" else 16
    sim=Simulator(d,[{"tick":1,"driver":"main/rst","value":"0"}])
    def number(snapshot,key):
        v=snapshot["main/"+key]
        if set(v)-{"0","1"}:raise SimulationError("CPU_UNKNOWN_STATE",sim.tick,key)
        return int(v,2)
    for k in range(limit):
        edge=15+20*k
        sim.run(edge-1);old=sim.snapshot()
        if number(old,"halted"):return
        word=number(old,"instruction")
        inst=decode(width,word);pc=number(old,"pc");sp=number(old,"sp");a=number(old,"a")
        before_data=tuple(sim.states["main/core/data"]);before_stack=tuple(sim.states["main/core/stack"])
        sim.run(edge);new=sim.snapshot()
        after_data=tuple(sim.states["main/core/data"]);after_stack=tuple(sim.states["main/core/stack"])
        writes=[];stack_writes=[]
        if inst["op"]=="STORE":writes=[(inst["imm"],a)]
        if inst["op"] in ("PUSH","CALL"):stack_writes=[(sp,(pc+1)%256 if inst["op"]=="CALL" else a)]
        for before,after,expected in ((before_data,after_data,writes),(before_stack,after_stack,stack_writes)):
            mapping=dict(expected)
            if any(after[i].number!=mapping[i] if i in mapping else after[i]!=before[i] for i in range(len(before))):raise SimulationError("CPU_MEMORY_CONTRACT",edge,"write mismatch")
        if number(new,"retired")!=1:raise SimulationError("CPU_RETIREMENT_CONTRACT",edge,"missing retirement")
        yield {"pc":pc,"word":word,"next_pc":number(new,"pc"),"registers":[number(new,"r"+str(i)) for i in range(4)],"z":number(new,"z"),"sp":number(new,"sp"),"halted":number(new,"halted"),"writes":writes,"stack_writes":stack_writes,"tick":edge}
        if number(new,"halted"):return
