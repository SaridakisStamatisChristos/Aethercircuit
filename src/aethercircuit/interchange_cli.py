"""Safe file-based HDL and neutral interchange commands."""
from pathlib import Path
from .model import canonical,loads,load_project
from .storage import atomic_write,save_project
from .hdl import import_verilog,export_verilog
from .logisim_subset import import_logisim
from .interchange import export_netlist,import_netlist,dot,diff
from .external import compare_icarus,capabilities

def run(action,source=None,output=None,top=None,other=None,overwrite=False,acknowledge_layout_loss=False):
    if action=="capabilities":return capabilities()
    if not source:raise ValueError("source required")
    path=Path(source)
    if path.stat().st_size>16*1024*1024:raise ValueError("source size cap")
    def write(data):
        if output is not None:atomic_write(output,data,overwrite=overwrite)
    if action=="import-verilog":
        result=import_verilog(path.read_text(encoding="utf-8"),top)
        if output:save_project(output,result["project"],overwrite=overwrite)
        return result
    if action=="import-logisim":
        result=import_logisim(path.read_text(encoding="utf-8"))
        if not acknowledge_layout_loss:raise ValueError("Logisim import loses authored layout; explicitly acknowledge")
        if output:save_project(output,result["project"],overwrite=overwrite)
        return result
    if action=="import-netlist":
        p=import_netlist(loads(path.read_text(encoding="utf-8")))
        if output:save_project(output,p,overwrite=overwrite)
        return p
    p=load_project(path)
    if action=="export-verilog":
        result=export_verilog(p);write(result["source"].encode());return result
    if action=="export-netlist":
        result=export_netlist(p);write(canonical(result)+b"\n");return result
    if action=="dot":
        result=dot(p);write(result.encode());return {"dot":result}
    if action=="diff":
        if not other:raise ValueError("second project required")
        return diff(p,load_project(other))
    if action=="compare-icarus":return compare_icarus(p)
    raise ValueError("unknown interchange action")
