"""Explicit independent-tool acceptance lane. Fail if requested tool unavailable."""
import json
from pathlib import Path
from aethercircuit.hdl import import_verilog
from aethercircuit.external import compare_icarus,_run
import tempfile
import sys
import time

fixtures=[
"""module main(input a,input b,input c,output y);
assign y=(a & b) | (a & c) | (b & c);
endmodule""",
"""module child(input [2:0] a,output [2:0] y);
assign y=~a;
endmodule
module top(input [2:0] a,input [2:0] b,output [2:0] y);
wire [2:0] t;
child c(.a(a),.y(t));
assign y=t ^ b;
endmodule"""]
out=Path("out");out.mkdir(exist_ok=True)
reports=[]
for source in fixtures:
    result=compare_icarus(import_verilog(source)["project"])
    reports.append(result)
    if result["status"]!="MATCH":raise AssertionError(result)
with tempfile.TemporaryDirectory() as td:
    before=time.monotonic()
    try:_run([sys.executable,"-c","import time; time.sleep(20)"],Path(td),.1)
    except TimeoutError:pass
    else:raise AssertionError("timeout not enforced")
    assert time.monotonic()-before<5
    try:_run([sys.executable,"-c","import time; time.sleep(20)"],Path(td),5,lambda:True)
    except TimeoutError:pass
    else:raise AssertionError("cancellation not enforced")
(out/"icarus-comparison.json").write_text(json.dumps(reports,indent=2),encoding="utf-8")
print(json.dumps([{"status":r["status"],"rows":r["rows"],"version":r["tool_version"]} for r in reports]))
