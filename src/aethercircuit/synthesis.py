"""Bounded Boolean expression parser, editable graph synthesis and exact small minimization."""
import itertools
import re
from .logic import integer
from .compiler import compile_design
from .geometry import auto_layout
from .model import ident

TOKEN=re.compile(r"\s*(?:(?P<id>[A-Za-z_][A-Za-z0-9_]*)|(?P<num>[0-9]+)|(?P<sym>[\[\]:()~&|^]))")
OPS={"AND":2,"&":2,"XOR":1,"^":1,"OR":0,"|":0}
RESERVED={"NOT","AND","OR","XOR"}

def parse_expression(source,variables):
    if not isinstance(source,str) or len(source)>8192:raise ValueError("expression length cap")
    if not isinstance(variables,dict) or len(variables)>64:raise ValueError("invalid variable declarations")
    for name,w in variables.items():
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",name) or name in RESERVED or name=="out":raise ValueError("invalid variable name")
        ident(name);integer(w,1,256,"variable width")
    tokens=[];pos=0
    while pos<len(source):
        if not source[pos:].strip():break
        m=TOKEN.match(source,pos)
        if not m:raise ValueError(f"invalid expression token at column {pos+1}")
        tokens.append((m.group(m.lastgroup),m.start(m.lastgroup)+1));pos=m.end()
        if len(tokens)>512:raise ValueError("expression token cap")
    i=0
    def peek():return tokens[i][0] if i<len(tokens) else None
    def take(expected=None):
        nonlocal i
        if i>=len(tokens):raise ValueError("unexpected end of expression")
        value,col=tokens[i];i+=1
        if expected is not None and value!=expected:raise ValueError(f"expected {expected!r} at column {col}")
        return value
    def atom(depth):
        if depth>64:raise ValueError("expression nesting cap")
        v=take()
        if v in ("NOT","~"):return ("not",atom(depth+1))
        if v=="(":
            node=expr(0,depth+1);take(")");return node
        if v in ("0","1"):return ("const",v)
        if v not in variables:raise ValueError(f"undefined variable or unsupported token {v!r}")
        node=("var",v)
        if peek()=="[":
            take("[");hi=take()
            if not hi.isdecimal() or len(hi)>3:raise ValueError("invalid slice index")
            lo=hi
            if peek()==":":take(":");lo=take()
            if not lo.isdecimal() or len(lo)>3:raise ValueError("invalid slice index")
            take("]");lo=int(lo);hi=int(hi)
            integer(lo,0,variables[v]-1,"slice lo");integer(hi,lo,variables[v]-1,"slice hi")
            node=("slice",node,hi,lo)
        return node
    def expr(minimum,depth):
        node=atom(depth)
        while peek() in OPS and OPS[peek()]>=minimum:
            op=take();rhs=expr(OPS[op]+1,depth+1)
            node=({"&":"and","AND":"and","|":"or","OR":"or","^":"xor","XOR":"xor"}[op],node,rhs)
        return node
    root=expr(0,0)
    if i!=len(tokens):raise ValueError(f"unexpected token {tokens[i][0]!r} at column {tokens[i][1]}")
    return root

def synthesize(source,variables):
    ast=parse_expression(source,variables)
    instances=[];nets=[];cache={}
    def new_net(width,endpoint):
        k="n"+str(len(nets));nets.append({"id":k,"width":width,"endpoints":[endpoint]});return nets[-1]
    declared=[]
    for name,w in sorted(variables.items()):
        declared.append({"id":name,"direction":"in","width":w});cache[("var",name)]=new_net(w,["@ ",name])
        cache[("var",name)]["endpoints"][0][0]="@"
    def build(node):
        if node in cache:return cache[node]
        op=node[0];params={};inputs={}
        if op=="const":params={"width":1,"initial":node[1]};kind="constant"
        elif op=="slice":
            n=build(node[1]);params={"width":n["width"],"hi":node[2],"lo":node[3]};inputs={"a":n};kind="split"
        else:
            a=build(node[1]);inputs={"a":a};params={"width":a["width"]};kind=op
            if op!="not":
                b=build(node[2])
                if a["width"]!=b["width"]:raise ValueError("expression operand width mismatch")
                inputs["b"]=b
        iid="g"+str(len(instances));instances.append({"id":iid,"kind":kind,"params":params})
        for pin,n in inputs.items():n["endpoints"].append([iid,pin])
        w=node[2]-node[3]+1 if op=="slice" else params["width"]
        cache[node]=new_net(w,[iid,"out"]);return cache[node]
    output=build(ast);output["endpoints"].append(["@","out"])
    declared.append({"id":"out","direction":"out","width":output["width"]})
    p={"schema_version":1,"project_id":"expression","name":"Boolean expression","top_module":"main",
       "modules":[{"id":"main","ports":declared,"instances":instances,"nets":nets}],"layout":{},"simulation":{},"testbenches":[]}
    compile_design(p)
    p["layout"]["main"]={"positions":auto_layout(p,"main")}
    return p

def _term(pattern,names,product=True):
    atoms=[]
    for bit,name in zip(pattern,names):
        if bit=="-":continue
        atoms.append(name if (bit=="1")==product else "NOT "+name)
    return (" AND " if product else " OR ").join(atoms) or ("1" if product else "0")

def _formula(patterns,names,product):
    if not patterns:return "0" if product else "1"
    return (" OR " if product else " AND ").join("("+_term(p,names,product)+")" for p in patterns)

def minimize(names,minterms,*,work_cap=200000):
    """Exact minimum (term count, literal count, lexical order), or labeled canonical fallback."""
    if not isinstance(names,list) or len(names)>8 or len(set(names))!=len(names):raise ValueError("minimization input cap/duplicate name")
    for name in names:
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",name) or name in RESERVED:raise ValueError("invalid minimization variable")
    integer(work_cap,1,2000000,"minimization work cap")
    n=len(names);limit=1<<n
    if not isinstance(minterms,list) or len(minterms)>limit:raise ValueError("invalid minterms")
    for m in minterms:integer(m,0,limit-1,"minterm")
    on=set(minterms);off=set(range(limit))-on
    if len(on)!=len(minterms):raise ValueError("duplicate minterm")
    def pattern(m):return format(m,f"0{n}b") if n else ""
    canonical_on=sorted(pattern(m) for m in on);canonical_off=sorted(pattern(m) for m in off)
    work=0
    class Limit(Exception):pass
    def step():
        nonlocal work
        work+=1
        if work>work_cap:raise Limit()
    def exact(values):
        if not values:return []
        active={pattern(m):frozenset([m]) for m in values};primes={}
        while active:
            combined=set();nxt={}
            for a,cover in sorted(active.items()):
                for i,c in enumerate(a):
                    if c!="0":continue
                    step();b=a[:i]+"1"+a[i+1:]
                    if b in active:
                        p=a[:i]+"-"+a[i+1:];combined.update((a,b));nxt[p]=cover|active[b]|nxt.get(p,frozenset())
            primes.update({p:c for p,c in active.items() if p not in combined})
            active=nxt
        options={v:sorted(p for p,c in primes.items() if v in c) for v in values}
        best=None;seen={}
        def solve(remaining,chosen):
            nonlocal best
            step()
            cost=(len(chosen),sum(n-p.count("-") for p in chosen))
            if best is not None and (cost[0]>best[0] or cost[0]==best[0] and remaining):return
            if not remaining:
                candidate=(*cost,tuple(sorted(chosen)))
                if best is None or candidate<best:best=candidate
                return
            prev=seen.get(remaining)
            if prev is not None and prev<cost:return
            seen[remaining]=cost
            v=min(remaining,key=lambda x:(len(options[x]),x))
            for p in options[v]:solve(remaining-primes[p],chosen+(p,))
        solve(frozenset(values),())
        return list(best[2])
    try:
        sop=exact(on);pos=exact(off);optimal=True
    except Limit:
        sop=canonical_on;pos=canonical_off;optimal=False
    return {"variables":names,"minterms":sorted(on),"maxterms":sorted(off),"canonical_sop":_formula(canonical_on,names,True),
        "canonical_pos":_formula(canonical_off,names,False),"sop":_formula(sop,names,True),"pos":_formula(pos,names,False),
        "sop_patterns":sop,"pos_patterns":pos,"optimal":optimal,"work":work,"method":"exact_prime_cover" if optimal else "canonical_nonoptimal_fallback"}
