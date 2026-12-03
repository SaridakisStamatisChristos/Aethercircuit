"""Actual G–I public commands and visual artifacts; invoked by integration."""
import json
from pathlib import Path
from aethercircuit.analysis_cli import run_file
from aethercircuit.analog_cli import run_file as analog_run
from aethercircuit.hdl import import_verilog,export_verilog
from aethercircuit.render import svg,raster
from aethercircuit.analog_plot import schematic,plot
from aethercircuit.model import load_project,loads
from aethercircuit.storage import save_project
from jsonschema import Draft202012Validator

out=Path("out");out.mkdir(exist_ok=True)
run_file("examples/analysis/expression.json",out/"g-carry.acircuit.json",True)
result=run_file("examples/analysis/minimize.json",out/"g-minimize.json",True)
assert result["optimal"]
source=Path("examples/hdl/carry.v").read_text(encoding="utf-8")
parsed=import_verilog(source);save_project(out/"h-carry.acircuit.json",parsed["project"],overwrite=True)
(out/"h-source-map.json").write_text(json.dumps(parsed["source_map"],indent=2),encoding="utf-8")
exp=export_verilog(parsed["project"])
(out/"h-export.v").write_text(exp["source"],encoding="utf-8")
p=loads(Path("examples/analog/rc.analog.json").read_text(encoding="utf-8"))
schema=loads(Path("schemas/analog-v1.schema.json").read_text(encoding="utf-8"));Draft202012Validator(schema).validate(p)
pic=schematic(p);(out/"i-rc-schematic.svg").write_text(svg(pic),encoding="utf-8");raster(pic).save(out/"i-rc-schematic.png")
trans=analog_run("examples/analog/rc-transient.json",out/"i-transient.json",out/"i-transient.svg","out","voltage",True)
raster(plot(trans,"out")).save(out/"i-transient.png")
freq=analog_run("examples/analog/rc-ac.json",out/"i-ac.json",out/"i-bode.svg",None,"db",True)
raster(plot(freq,quantity="db")).save(out/"i-bode.png")
assert trans["status"]==freq["status"]=="SOLVED"
