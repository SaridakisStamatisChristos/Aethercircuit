"""Separate SI-unit educational MNA engine (optional NumPy dependency).

Branch current is positive from p to n. Independent current source injects
negative current at p and positive at n. Ground is the literal node '0'.
"""
import bisect
import math
from .model import keys,ident,indexed,seq,digest
from .logic import integer

class AnalogError(ValueError):
    def __init__(self,code,detail):
        self.code=code;self.detail=detail
        super().__init__(f"{code}: {detail}")

def numpy():
    try:import numpy as np
    except ImportError as e:raise AnalogError("DEPENDENCY_UNAVAILABLE","install aethercircuit[analog]") from e
    return np

def number(v,name,lo=-1e18,hi=1e18):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError(f"{name}: finite number in [{lo},{hi}] required")
    return float(v)

def validate(project):
    keys(project,("schema_version","kind","name","nodes","components"),("layout",))
    if type(project["schema_version"]) is not int or project["schema_version"]!=1 or project["kind"]!="aether-analog":raise ValueError("unsupported analog schema")
    if not isinstance(project["name"],str) or not 1<=len(project["name"])<=256:raise ValueError("invalid analog name")
    nodes=seq(project["nodes"],128)
    if not nodes or nodes.count("0")!=1:raise ValueError("exactly one reference node '0' required")
    for n in nodes:
        if n!="0":ident(n)
    if len(set(nodes))!=len(nodes):raise ValueError("duplicate node")
    for c in indexed(seq(project["components"],512)).values():
        k=c.get("kind")
        if k in ("R","C","L"):
            keys(c,("id","kind","p","n","value"),("initial",) if k in ("C","L") else ())
            number(c["value"],"positive SI component value",1e-18,1e18)
            if "initial" in c:number(c["initial"],"initial condition")
        elif k in ("V","I"):
            keys(c,("id","kind","p","n","dc"),("ac_magnitude","ac_phase_deg","steps"))
            number(c["dc"],"DC value");number(c.get("ac_magnitude",0),"AC magnitude",0,1e18);number(c.get("ac_phase_deg",0),"AC phase",-360000,360000)
            prev=0
            for step in seq(c.get("steps",[]),1024):
                keys(step,("time","value"));t=number(step["time"],"step time",1e-18,1e18)
                if t<=prev:raise ValueError("source steps must strictly increase after zero")
                number(step["value"],"step value");prev=t
        elif k=="D":
            keys(c,("id","kind","p","n","is","nvt"))
            number(c["is"],"saturation current",1e-30,1)
            number(c["nvt"],"ideality times thermal voltage",1e-6,1)
        else:raise ValueError("unsupported analog component")
        if c["p"] not in nodes or c["n"] not in nodes or c["p"]==c["n"]:raise ValueError("invalid branch endpoints")
    if "layout" in project:
        if not isinstance(project["layout"],dict) or set(project["layout"])-set(nodes):raise ValueError("invalid analog layout")
        for p in project["layout"].values():
            if not isinstance(p,list) or len(p)!=2:raise ValueError("invalid analog position")
            for x in p:number(x,"position",-1000000,1000000)
    return project

def _source(c,t,mode,overrides):
    if c["id"] in overrides:return overrides[c["id"]]
    if mode=="ac":
        phi=math.radians(c.get("ac_phase_deg",0))
        return c.get("ac_magnitude",0)*complex(math.cos(phi),math.sin(phi))
    steps=c.get("steps",[]);i=bisect.bisect_right([x["time"] for x in steps],t)
    return c["dc"] if i==0 else steps[i-1]["value"]

class Network:
    def __init__(self,project):
        from copy import deepcopy
        self.project=deepcopy(validate(project));self.np=numpy()
        self.nodes=sorted(n for n in project["nodes"] if n!="0");self.idx={n:i for i,n in enumerate(self.nodes)}
        self.components=sorted(self.project["components"],key=lambda c:c["id"])
        self.by_id={c["id"]:c for c in self.components}
    def branches(self,mode):
        return [c["id"] for c in self.components if c["kind"]=="V" or c["kind"]=="L" and mode!="initial" or c["kind"]=="C" and mode=="initial"]
    def matrix(self,mode,t=0,dt=None,history=None,frequency=None,overrides=None):
        np=self.np;history=history or {};overrides=overrides or {}
        for k,v in overrides.items():
            if k not in self.by_id or self.by_id[k]["kind"] not in ("V","I"):raise ValueError("override must name independent source")
            number(v,"source override")
        branches=self.branches(mode);idx={k:len(self.nodes)+i for i,k in enumerate(branches)}
        dim=len(self.nodes)+len(branches)
        if dim>256:raise ValueError("MNA dimension cap")
        dtype=complex if mode=="ac" else float
        A=np.zeros((dim,dim),dtype=dtype);b=np.zeros(dim,dtype=dtype)
        def stamp_g(p,n,g):
            i,j=self.idx.get(p),self.idx.get(n)
            if i is not None:A[i,i]+=g
            if j is not None:A[j,j]+=g
            if i is not None and j is not None:A[i,j]-=g;A[j,i]-=g
        def stamp_i(p,n,current):
            if p!="0":b[self.idx[p]]-=current
            if n!="0":b[self.idx[n]]+=current
        def branch(c,z,v):
            k=idx[c["id"]];p,n=c["p"],c["n"]
            if p!="0":i=self.idx[p];A[i,k]+=1;A[k,i]+=1
            if n!="0":j=self.idx[n];A[j,k]-=1;A[k,j]-=1
            A[k,k]-=z;b[k]+=v
        for c in self.components:
            k=c["kind"];p,n=c["p"],c["n"];cid=c["id"]
            if k=="R":stamp_g(p,n,1/c["value"])
            elif k=="I":stamp_i(p,n,_source(c,t,mode,overrides))
            elif k=="V":branch(c,0,_source(c,t,mode,overrides))
            elif k=="C":
                if mode=="ac":stamp_g(p,n,complex(0,2*math.pi*frequency*c["value"]))
                elif mode=="transient":
                    g=c["value"]/dt;stamp_g(p,n,g);stamp_i(p,n,-g*history[cid])
                elif mode=="initial":branch(c,0,c["initial"])
            elif k=="L":
                if mode=="ac":branch(c,complex(0,2*math.pi*frequency*c["value"]),0)
                elif mode=="transient":
                    z=c["value"]/dt;branch(c,z,-z*history[cid])
                elif mode=="initial":stamp_i(p,n,c["initial"])
                else:branch(c,0,0)
            elif k=="D" and mode!="dc":raise ValueError("diode supported only in DC operating point")
        if not np.all(np.isfinite(A)) or not np.all(np.isfinite(b)):raise AnalogError("NUMERIC_RANGE","nonfinite stamp")
        return A,b,branches
    def _linear(self,A,b):
        np=self.np
        if not len(b):return np.zeros(0,dtype=A.dtype),{"condition":1.0,"residual":0.0,"normalized_residual":0.0}
        try:x=np.linalg.solve(A,b)
        except np.linalg.LinAlgError as e:
            rank=int(np.linalg.matrix_rank(A));aug=int(np.linalg.matrix_rank(np.column_stack((A,b))))
            raise AnalogError("INCONSISTENT" if aug>rank else "SINGULAR",{"rank":rank,"augmented_rank":aug,"dimension":len(b)}) from e
        if not np.all(np.isfinite(x)):raise AnalogError("NUMERIC_RANGE","nonfinite solution")
        cond=float(np.linalg.cond(A));res=float(np.linalg.norm(A@x-b,ord=np.inf))
        denom=max(1e-30,float(np.linalg.norm(A,ord=np.inf))*float(np.linalg.norm(x,ord=np.inf))+float(np.linalg.norm(b,ord=np.inf)))
        if not math.isfinite(cond) or not math.isfinite(res) or res/denom>1e-9:raise AnalogError("NUMERIC_RESIDUAL","unreliable linear solution")
        return x,{"condition":cond,"residual":res,"normalized_residual":res/denom,"ill_conditioned":cond>1e12}
    def _voltage(self,x,node):return 0.0 if node=="0" else x[self.idx[node]]
    def _diodes(self,A,b,*,max_iterations=100,tolerance=1e-9,initial=None):
        np=self.np;diodes=[c for c in self.components if c["kind"]=="D"]
        integer(max_iterations,1,1000,"Newton iteration cap");number(tolerance,"Newton tolerance",1e-14,1e-3)
        x=np.zeros(len(b)) if initial is None else np.asarray(initial,dtype=float)
        if x.shape!=b.shape or not np.all(np.isfinite(x)):raise ValueError("invalid Newton initial vector")
        def residual(x,jacobian):
            f=A@x-b;J=A.copy() if jacobian else None
            for c in diodes:
                u=float(self._voltage(x,c["p"])-self._voltage(x,c["n"]));z=u/c["nvt"]
                if z>80:raise OverflowError("diode exponential exceeds declared limit")
                iz=c["is"]*math.expm1(z);g=c["is"]*math.exp(z)/c["nvt"]
                p,n=self.idx.get(c["p"]),self.idx.get(c["n"])
                if p is not None:
                    f[p]+=iz
                    if jacobian:J[p,p]+=g
                if n is not None:
                    f[n]-=iz
                    if jacobian:J[n,n]+=g
                if jacobian and p is not None and n is not None:J[p,n]-=g;J[n,p]-=g
            return f,J
        log=[]
        for i in range(max_iterations):
            try:f,J=residual(x,True)
            except OverflowError:return None,{"status":"NONCONVERGENT","reason":"initial/exponent limit","history":log}
            norm=float(np.linalg.norm(f,ord=np.inf)) if len(f) else 0.0
            log.append({"iteration":i,"residual":norm})
            if norm<=tolerance:
                cond=float(np.linalg.cond(J)) if len(f) else 1.0
                if not math.isfinite(cond):return None,{"status":"NONCONVERGENT","reason":"singular Jacobian","history":log}
                return x,{"status":"CONVERGED","residual":norm,"condition":cond,"history":log}
            try:delta=np.linalg.solve(J,-f)
            except np.linalg.LinAlgError:return None,{"status":"NONCONVERGENT","reason":"singular Jacobian","history":log}
            scale=1.0;accepted=False
            for _ in range(40):
                trial=x+scale*delta
                try:ft,_=residual(trial,False);next_norm=float(np.linalg.norm(ft,ord=np.inf))
                except OverflowError:next_norm=float("inf")
                if math.isfinite(next_norm) and next_norm<norm:
                    x=trial;log[-1]["damping"]=scale;accepted=True;break
                scale*=.5
            if not accepted:return None,{"status":"NONCONVERGENT","reason":"line search exhausted","history":log}
        return None,{"status":"NONCONVERGENT","reason":"iteration cap","history":log}
    def observe(self,x,branches,mode,t=0,dt=None,history=None,frequency=None,overrides=None):
        np=self.np;history=history or {};overrides=overrides or {}
        voltages={"0":0.0,**{n:x[i].item() for n,i in self.idx.items()}}
        currents={};energy=0.0;next_history={}
        branch_values={k:x[len(self.nodes)+i].item() for i,k in enumerate(branches)}
        for c in self.components:
            cid,k=c["id"],c["kind"];v=voltages[c["p"]]-voltages[c["n"]]
            if cid in branch_values:current=branch_values[cid]
            elif k=="R":current=v/c["value"]
            elif k=="I":current=_source(c,t,mode,overrides)
            elif k=="C":current=complex(0,2*math.pi*frequency*c["value"])*v if mode=="ac" else c["value"]/dt*(v-history[cid]) if mode=="transient" else 0.0
            elif k=="L" and mode=="initial":current=c["initial"]
            elif k=="D":current=c["is"]*math.expm1(v/c["nvt"])
            else:raise ValueError("unknown observation branch")
            currents[cid]=current
            if mode in ("initial","transient"):
                if k=="C":next_history[cid]=v;energy+=.5*c["value"]*v*v
                if k=="L":next_history[cid]=current;energy+=.5*c["value"]*current*current
        kcl={n:0 for n in self.project["nodes"]}
        for c in self.components:
            i=currents[c["id"]];kcl[c["p"]]+=i;kcl[c["n"]]-=i
        if not all(np.isfinite(v) for v in [*voltages.values(),*currents.values(),*kcl.values(),energy]):raise AnalogError("NUMERIC_RANGE","nonfinite observation")
        return voltages,currents,max(map(abs,kcl.values()),default=0),next_history,energy
    def dc(self,**kwargs):
        A,b,branches=self.matrix("dc")
        if any(c["kind"]=="D" for c in self.components):
            x,diag=self._diodes(A,b,**kwargs)
            if x is None:return {"status":"NONCONVERGENT","diagnostics":diag,"model":"Shockley DC operating point"}
        else:x,diag=self._linear(A,b)
        v,i,kcl,_,_=self.observe(x,branches,"dc")
        return {"status":"SOLVED","voltages":v,"currents":i,"kcl_residual":kcl,"diagnostics":diag,"model":"SI DC modified nodal analysis"}
    def ac(self,frequencies,output=None,reference=None):
        values=seq(frequencies,512);prev=0;rows=[]
        if not values:raise ValueError("nonempty frequency grid")
        if (output is None)!=(reference is None) or output is not None and (output not in self.project["nodes"] or reference not in self.project["nodes"]):raise ValueError("transfer requires valid output/reference nodes")
        def polar(z):
            mag=abs(z)
            return {"real":float(z.real),"imag":float(z.imag),"magnitude":float(mag),"phase_deg":math.degrees(math.atan2(z.imag,z.real)) if mag else None,"db":20*math.log10(mag) if mag else None}
        for f in values:
            f=number(f,"frequency",1e-12,1e12)
            if f<=prev:raise ValueError("frequency grid must strictly increase")
            prev=f;A,b,branches=self.matrix("ac",frequency=f);x,diag=self._linear(A,b)
            v,i,kcl,_,_=self.observe(x,branches,"ac",frequency=f)
            row={"frequency_hz":f,"voltages":{k:polar(complex(z)) for k,z in v.items()},"currents":{k:polar(complex(z)) for k,z in i.items()},"kcl_residual":float(kcl),"diagnostics":diag}
            if output is not None:row["transfer"]=polar(v[output]/v[reference]) if v[reference]!=0 else None
            rows.append(row)
        return {"status":"SOLVED","model":"linear complex MNA; dB=20log10 amplitude ratio; zero magnitude/undefined phase represented by null","samples":rows}

class Transient:
    def __init__(self,project,dt,*,overrides=None):
        self.network=Network(project);self.dt=number(dt,"fixed dt",1e-15,1e9);self.step=0
        for c in self.network.components:
            if c["kind"] in ("C","L") and "initial" not in c:raise ValueError("explicit initial C voltage / L current required")
        A,b,branches=self.network.matrix("initial",overrides=overrides)
        x,diag=self.network._linear(A,b)
        v,i,kcl,self.history,energy=self.network.observe(x,branches,"initial",overrides=overrides)
        self.initial={"time_s":0.0,"voltages":v,"currents":i,"kcl_residual":kcl,"energy_j":energy,"diagnostics":diag}
    def advance(self,overrides=None):
        self.step+=1;t=self.step*self.dt
        A,b,branches=self.network.matrix("transient",t,self.dt,self.history,overrides=overrides)
        x,diag=self.network._linear(A,b)
        v,i,kcl,self.history,energy=self.network.observe(x,branches,"transient",t,self.dt,self.history,overrides=overrides)
        return {"time_s":t,"voltages":v,"currents":i,"kcl_residual":kcl,"energy_j":energy,"diagnostics":diag}

def dc(project,**kwargs):return Network(project).dc(**kwargs)
def transient(project,dt,steps):
    integer(steps,1,10000,"transient step cap")
    validate(project);dim=len(project["nodes"])+len(project["components"])
    if steps*dim**3>250000000:raise ValueError("transient work cap")
    run=Transient(project,dt);rows=[run.initial]
    for _ in range(steps):rows.append(run.advance())
    return {"status":"SOLVED","model":"fixed-step backward Euler; approximate continuous-time solution","dt_s":run.dt,"samples":rows,"project_hash":digest(project)}
def ac(project,frequencies,output=None,reference=None):return Network(project).ac(frequencies,output,reference)
