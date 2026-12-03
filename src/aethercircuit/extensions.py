"""Explicit trusted Python component adapters; projects cannot load executable code."""
from dataclasses import dataclass
from typing import Callable,Mapping
import re
from .logic import Bits,integer

SDK_VERSION=1

@dataclass(frozen=True)
class Adapter:
    kind:str
    version:str
    inputs:Mapping[str,int]
    outputs:Mapping[str,int]
    evaluate:Callable[[Mapping[str,Bits]],Mapping[str,Bits]]
    sdk_version:int=SDK_VERSION

_registry={}

def register(adapter):
    if not isinstance(adapter,Adapter) or adapter.sdk_version!=SDK_VERSION:raise ValueError("extension SDK mismatch")
    if not re.fullmatch(r"ext_[a-z][a-z0-9_]{0,60}",adapter.kind) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",adapter.version):raise ValueError("extension identity")
    if adapter.kind in _registry or not callable(adapter.evaluate):raise ValueError("extension already registered or invalid")
    ins=dict(adapter.inputs);outs=dict(adapter.outputs)
    if not ins or not outs or set(ins)&set(outs) or len(ins)+len(outs)>64:raise ValueError("extension port map")
    for k,w in {**ins,**outs}.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}",k):raise ValueError("extension pin")
        integer(w,1,256,"extension width")
    from types import MappingProxyType
    _registry[adapter.kind]=Adapter(adapter.kind,adapter.version,MappingProxyType(ins),MappingProxyType(outs),adapter.evaluate)

def get(kind,params):
    a=_registry.get(kind)
    if a is None:raise ValueError("trusted extension not registered: "+kind)
    if set(params)-{"version","delay"} or params.get("version")!=a.version:raise ValueError("extension version/params mismatch")
    integer(params.get("delay",0),0,2**53-1,"delay")
    return a

def port_specs(kind,params):
    from .components import Port
    a=get(kind,params)
    return {**{k:Port("in",w) for k,w in a.inputs.items()},**{k:Port("out",w) for k,w in a.outputs.items()}}

def evaluate(kind,params,inputs):
    from types import MappingProxyType
    a=get(kind,params)
    if set(inputs)!=set(a.inputs) or any(not isinstance(v,Bits) or v.width!=a.inputs[k] for k,v in inputs.items()):raise ValueError("extension input contract")
    out=dict(a.evaluate(MappingProxyType(dict(inputs))))
    if set(out)!=set(a.outputs) or any(not isinstance(v,Bits) or v.width!=a.outputs[k] for k,v in out.items()):raise ValueError("extension output contract")
    return out,None,[]

def sample_majority():
    """Example trusted host registration, not automatically installed."""
    def fn(i):
        from .logic import gate
        return {"out":gate("or",gate("and",i["a"],i["b"]),gate("and",i["a"],i["c"]),gate("and",i["b"],i["c"]))}
    return Adapter("ext_majority","1.0.0",{"a":1,"b":1,"c":1},{"out":1},fn)
