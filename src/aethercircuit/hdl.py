"""A deliberately limited structural Verilog grammar. No preprocessing or execution."""
import re
from .compiler import compile_design
from .geometry import auto_layout
from .model import indexed,ident
from .logic import integer
from .components import ports

GATES={"not","buf","and","or","xor","nand","nor","xnor"}
KEYWORDS=GATES|{"module","endmodule","input","output","wire","assign","reg","always","initial","inout","signed","parameter","generate","endgenerate"}
LEX=re.compile(r"\s+|//[^\n]*|/\*[\s\S]*?\*/|[0-9]+'[bB][01xXzZ]+|[A-Za-z_][A-Za-z0-9_]*|[0-9]+|[~&|^()\[\]:,.=;]")

class HDLError(ValueError):
    def __init__(self,message,line,col):
        self.line=line;self.column=col
        super().__init__(f"line {line}, column {col}: {message}")

class Parser:
    def __init__(self,source):
        if not isinstance(source,str) or len(source.encode("utf-8"))>262144:raise ValueError("HDL byte cap")
        self.tokens=[];pos=0;line=1;col=1;self.i=0
        while pos<len(source):
            m=LEX.match(source,pos)
            if not m:raise HDLError("unsupported token",line,col)
            v=m.group()
            if not v.isspace() and not v.startswith(("//","/*")):self.tokens.append((v,line,col))
            lines=v.count("\n")
            if lines:line+=lines;col=len(v.rsplit("\n",1)[1])+1
            else:col+=len(v)
            pos=m.end()
            if len(self.tokens)>20000:raise HDLError("token cap",line,col)
        self.tokens.append(("<eof>",line,col))
    def peek(self):return self.tokens[self.i][0]
    def fail(self,message,loc=None):
        _,line,col=loc or self.tokens[self.i];raise HDLError(message,line,col)
    def take(self,v=None):
        token=self.tokens[self.i]
        if token[0]=="<eof>" or v is not None and token[0]!=v:self.fail(f"expected {v or 'token'}")
        self.i+=1;return token[0]
    def name(self):
        loc=self.tokens[self.i];v=self.take()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}",v) or v in KEYWORDS:self.fail("unsupported identifier",loc)
        return v
    def number(self):
        loc=self.tokens[self.i];v=self.take()
        if not v.isdecimal() or len(v)>4:self.fail("expected bounded integer",loc)
        return int(v)
    def width(self):
        if self.peek()!="[":return 1
        self.take("[");hi=self.number();self.take(":");lo=self.number();self.take("]")
        if lo!=0 or not 0<=hi<256:self.fail("only descending [width-1:0] ranges supported")
        return hi+1
    def expression(self,minprec=0,depth=0):
        if depth>64:self.fail("expression depth cap")
        loc=self.tokens[self.i];v=self.peek()
        if v=="~":self.take();node=("not",self.expression(3,depth+1))
        elif v=="(":self.take();node=self.expression(0,depth+1);self.take(")")
        elif re.fullmatch(r"[0-9]+'[bB][01xXzZ]+",v):
            self.take();w,lit=re.split("'[bB]",v)
            if len(w)>3 or not 1<=int(w)<=256 or len(lit)!=int(w):self.fail("literal must have exact explicit width",loc)
            node=("literal",lit.upper())
        else:
            node=("net",self.name())
            if self.peek()=="[":
                self.take();hi=self.number();lo=hi
                if self.peek()==":":self.take();lo=self.number()
                self.take("]");node=("slice",node,hi,lo)
        prec={"|":0,"^":1,"&":2}
        while self.peek() in prec and prec[self.peek()]>=minprec:
            op=self.take();node=({"&":"and","|":"or","^":"xor"}[op],node,self.expression(prec[op]+1,depth+1))
        return node
    def module(self):
        self.take("module");mid=self.name();self.take("(");ps=[];decl={}
        def add(name,w,loc):
            if name in decl:self.fail("duplicate net declaration",loc)
            decl[name]=w
        if self.peek()!=")":
            while True:
                loc=self.tokens[self.i];direction=self.take()
                if direction not in ("input","output"):self.fail("explicit input/output declaration required",loc)
                if self.peek()=="wire":self.take()
                w=self.width();name=self.name();add(name,w,loc);ps.append({"id":name,"direction":"in" if direction=="input" else "out","width":w})
                if self.peek()!=",":break
                self.take(",")
        self.take(")");self.take(";");stmts=[];names=set()
        while self.peek()!="endmodule":
            loc=self.tokens[self.i];kind=self.take()
            if kind=="wire":
                w=self.width()
                while True:
                    name=self.name();add(name,w,loc)
                    if self.peek()!=",":break
                    self.take(",")
                self.take(";");continue
            if kind=="assign":
                target=self.name();self.take("=");expr=self.expression();self.take(";");stmts.append(("assign",target,expr,loc));continue
            if kind in KEYWORDS-GATES or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}",kind):self.fail("unsupported structural statement",loc)
            name=self.name()
            if name in names:self.fail("duplicate instance",loc)
            names.add(name);self.take("(");args=[]
            if self.peek()!=")":
                while True:
                    if kind in GATES:args.append(self.name())
                    else:
                        self.take(".");pin=self.name();self.take("(");value=self.name();self.take(")");args.append((pin,value))
                    if self.peek()!=",":break
                    self.take(",")
            self.take(")");self.take(";");stmts.append((kind,name,args,loc))
            if len(stmts)>500:self.fail("module statement cap")
        self.take("endmodule")
        return {"id":mid,"ports":ps,"decl":decl,"statements":stmts}

def import_verilog(source,top=None):
    parser=Parser(source);asts={}
    while parser.peek()!="<eof>":
        loc=parser.tokens[parser.i];m=parser.module()
        if m["id"] in asts:parser.fail("duplicate module",loc)
        asts[m["id"]]=m
        if len(asts)>64:parser.fail("module cap",loc)
    if not asts:parser.fail("empty HDL")
    if top is None:
        children={k for m in asts.values() for k,_,_,_ in m["statements"] if k in asts}
        roots=sorted(set(asts)-children)
        if len(roots)!=1:parser.fail("select exactly one top module")
        top=roots[0]
    if top not in asts:parser.fail("unknown top module")
    modules=[];source_map={};layouts={}
    for mid,m in sorted(asts.items()):
        ns={k:{"id":k,"width":w,"endpoints":[]} for k,w in m["decl"].items()};instances=[]
        for p in m["ports"]:ns[p["id"]]["endpoints"].append(["@",p["id"]])
        used={s[1] for s in m["statements"] if s[0]!="assign"}
        serial=0
        def name():
            nonlocal serial
            while True:
                k="_ac"+str(serial);serial+=1
                if k not in used and k not in ns:return k
        def lookup(n,loc):
            if n not in ns:parser.fail("undeclared net "+n,loc)
            return ns[n]
        def add(kind,params,pins,loc,iid=None):
            iid=iid or name()
            if len(instances)>=500:parser.fail("expanded module instance cap",loc)
            instances.append({"id":iid,"kind":kind,"params":params});source_map[mid+"/"+iid]={"line":loc[1],"column":loc[2]}
            for pin,n in pins.items():n["endpoints"].append([iid,pin])
            return iid
        def expression(node,loc):
            op=node[0]
            if op=="net":return lookup(node[1],loc)
            params={};inputs={}
            if op=="literal":w=len(node[1]);params={"width":w,"initial":node[1]};kind="constant"
            elif op=="slice":
                a=expression(node[1],loc);hi,lo=node[2:]
                if not 0<=lo<=hi<a["width"]:parser.fail("slice outside declared width",loc)
                w=hi-lo+1;params={"width":a["width"],"hi":hi,"lo":lo};inputs={"a":a};kind="split"
            else:
                a=expression(node[1],loc);w=a["width"];params={"width":w};inputs={"a":a};kind=op
                if op!="not":
                    b=expression(node[2],loc)
                    if w!=b["width"]:parser.fail("implicit resize forbidden",loc)
                    inputs["b"]=b
            iid=add(kind,params,inputs,loc);key=name();ns[key]={"id":key,"width":w,"endpoints":[[iid,"out"]]};return ns[key]
        for kind,iid,args,loc in m["statements"]:
            if kind=="assign":
                target=lookup(iid,loc);value=expression(args,loc)
                if target["width"]!=value["width"]:parser.fail("assignment width mismatch",loc)
                add("wire",{"width":target["width"]},{"a":value,"out":target},loc)
            elif kind in GATES:
                if kind in ("not","buf") and len(args)!=2 or kind not in ("not","buf") and not 3<=len(args)<=27:parser.fail("invalid primitive arity",loc)
                ns2=[lookup(k,loc) for k in args]
                if any(n["width"]!=1 for n in ns2):parser.fail("primitive gate instances are scalar; use vector assign",loc)
                params={} if kind in ("not","buf") else {"inputs":len(args)-1}
                add(kind,params,{"out":ns2[0],**{chr(97+j):n for j,n in enumerate(ns2[1:])}},loc,iid)
            else:
                if kind not in asts:parser.fail("unknown module "+kind,loc)
                spec={p["id"]:p["width"] for p in asts[kind]["ports"]}
                if len(args)!=len(spec) or {k for k,_ in args}!=set(spec):parser.fail("named port map must be complete and unique",loc)
                conn={k:lookup(v,loc) for k,v in args}
                if any(n["width"]!=spec[k] for k,n in conn.items()):parser.fail("module port width mismatch",loc)
                add("module",{"module":kind},conn,loc,iid)
        modules.append({"id":mid,"ports":m["ports"],"instances":instances,"nets":list(ns.values())})
    p={"schema_version":1,"project_id":"verilog_import","name":"Structural Verilog import","top_module":top,"modules":modules,"layout":layouts,"simulation":{},"testbenches":[]}
    try:
        compile_design(p)
        for m in modules:layouts[m["id"]]={"positions":auto_layout(p,m["id"])}
    except ValueError as e:parser.fail(str(e))
    return {"project":p,"source_map":source_map,"model":"structural subset; settled logic only, no Verilog scheduling equivalence"}

def export_verilog(project):
    """Emit deterministic names and explicit port maps. Only zero-delay structural subset."""
    design=compile_design(project)
    modules=indexed(project["modules"]);mnames={k:"m"+str(i) for i,k in enumerate(sorted(modules))}
    pmaps={k:{p["id"]:"p"+str(i) for i,p in enumerate(sorted(m["ports"],key=lambda p:p["id"]))} for k,m in modules.items()}
    text=[]
    def decl(w):return "" if w==1 else f"[{w-1}:0] "
    for mid,m in sorted(modules.items()):
        pn=pmaps[mid];nets=indexed(m["nets"]);nn={k:"n"+str(i) for i,k in enumerate(sorted(nets))}
        link={tuple(e):nn[n["id"]] for n in m["nets"] for e in n["endpoints"]}
        for p in m["ports"]:
            if p["direction"] not in ("in","out") or ("@",p["id"]) not in link:raise ValueError("unsupported unconnected or bidirectional boundary port")
        header=[("input" if p["direction"]=="in" else "output")+" wire "+decl(p["width"])+pn[p["id"]] for p in sorted(m["ports"],key=lambda p:p["id"])]
        text.append("module "+mnames[mid]+"("+", ".join(header)+");")
        for k,n in sorted(nets.items()):text.append("  wire "+decl(n["width"])+nn[k]+";")
        for p in sorted(m["ports"],key=lambda p:p["id"]):
            a,b=pn[p["id"]],link["@",
p["id"]]
            if p["direction"]=="in":a,b=b,a
            text.append(f"  assign {a} = {b};")
        for j,i in enumerate(sorted(m["instances"],key=lambda i:i["id"])):
            kind=i["kind"];p=i["params"];iid=i["id"]
            if p.get("delay",0):raise ValueError("transport delay not representable in common subset")
            if kind=="module":
                target=p["module"]
                try:args=", ".join(f".{alias}({link[iid,pin]})" for pin,alias in sorted(pmaps[target].items()))
                except KeyError as e:raise ValueError("unconnected module pin") from e
                text.append(f"  {mnames[target]} i{j}({args});");continue
            if kind not in GATES|{"wire","constant","split"}:raise ValueError("nonrepresentable component "+kind)
            spec=ports(kind,p)
            try:pins={pin:link[iid,pin] for pin in spec}
            except KeyError as e:raise ValueError("unconnected component pin") from e
            w=p.get("width",1)
            if kind=="constant":
                from .logic import Bits
                expr=f"{w}'b"+Bits.parse(w,p.get("initial","0"*w)).text.lower()
            elif kind=="wire":expr=pins["a"]
            elif kind=="split":
                hi=p.get("hi",w-1);lo=p.get("lo",0);expr=pins["a"]+(f"[{hi}:{lo}]" if hi!=lo else f"[{hi}]")
            elif kind in ("not","buf"):
                expr="~"+pins["a"] if kind=="not" else pins["a"]
                if kind=="buf":
                    # Bitwise OR with zero preserves known states, maps Z to X.
                    expr=f"({pins['a']} | {w}'b"+"0"*w+")"
            else:
                op={"and":"&","nand":"&","or":"|","nor":"|","xor":"^","xnor":"^"}[kind]
                expr="("+f" {op} ".join(pins[k] for k in sorted(pins) if k!="out")+")"
                if kind in ("nand","nor","xnor"):expr="~"+expr
            text.append(f"  assign {pins['out']} = {expr};")
        text.append("endmodule")
    return {"source":"\n".join(text)+"\n","top":mnames[project["top_module"]],"ports":pmaps[project["top_module"]],
            "module_names":mnames,"design_hash":design.hash,"model":"structural settled values only; no transport, state, or scheduler equivalence"}
