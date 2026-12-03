"""Optional CuPy uint64 bit-plane batch prototype. CPU reference on explicit fallback."""
from .logic import Bits,gate as reference_gate
from .packed import planes,unpack
from .model import digest

def capabilities():
    try:
        import cupy as cp
        n=cp.cuda.runtime.getDeviceCount()
        return {"available":n>0,"devices":n,"backend":"cupy","version":cp.__version__}
    except Exception as e:return {"available":False,"reason":f"{type(e).__name__}: {e}","backend":"cupy"}

def batch_gate(kind,rows,*,require_gpu=False):
    if kind not in ("and","or","xor") or not isinstance(rows,list) or not 1<=len(rows)<=100000:raise ValueError("GPU batch scope")
    if any(not isinstance(row,(list,tuple)) or len(row)!=2 or not all(isinstance(v,Bits) and v.width==64 for v in row) for row in rows):raise ValueError("GPU expects independent pairs of 64-bit vectors")
    c=capabilities()
    if not c["available"]:
        if require_gpu:raise RuntimeError("GPU unavailable: "+c.get("reason","no device"))
        return {"backend":"reference-fallback","reason":c.get("reason","no device"),"values":[reference_gate(kind,*r).text for r in rows]}
    import cupy as cp
    a=cp.asarray([planes(r[0]) for r in rows],dtype=cp.uint64);b=cp.asarray([planes(r[1]) for r in rows],dtype=cp.uint64)
    if kind=="and":z=a[:,0]|b[:,0];o=a[:,1]&b[:,1]
    elif kind=="or":z=a[:,0]&b[:,0];o=a[:,1]|b[:,1]
    else:
        known=(a[:,0]|a[:,1])&(b[:,0]|b[:,1]);o=(a[:,1]^b[:,1])&known;z=known&~o
    x=~(z|o);values=[unpack(64,int(zz),int(oo),int(xx),0).text for zz,oo,xx in cp.asnumpy(cp.stack((z,o,x),axis=1))]
    expected=[reference_gate(kind,*r).text for r in rows]
    if values!=expected:raise RuntimeError("GPU parity failure")
    return {"backend":"cupy","values":values,"parity_hash":digest(values),"devices":c["devices"]}
