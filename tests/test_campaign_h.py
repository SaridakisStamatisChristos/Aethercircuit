"""HDL known-state round trips, structural validation and adapter boundaries."""
import copy
import itertools
import unittest
from unittest.mock import patch
from aethercircuit import Simulator,compile_design
from aethercircuit.hdl import import_verilog,export_verilog,HDLError
from aethercircuit.interchange import export_netlist,import_netlist,dot,diff
from aethercircuit.external import compare_icarus
from aethercircuit.logisim_subset import import_logisim
from aethercircuit.synthesis import synthesize
from aethercircuit.model import canonical_project,project_hash

HDL="""module inv(input wire [1:0] a, output wire [1:0] y);
assign y = ~a;
endmodule
module top(input [1:0] x, input [1:0] z, output [1:0] y);
wire [1:0] t;
inv child(.a(x), .y(t));
assign y = t ^ z;
endmodule
"""
def eval_known(p,inputs,output):
    top=p["top_module"]
    return Simulator(compile_design(p),[{"tick":0,"driver":top+"/@"+k,"value":v} for k,v in inputs.items()]).run(0).value_at(top+"/@"+output,0)

class CampaignH(unittest.TestCase):
    def test_hierarchy_roundtrip_and_source_map(self):
        result=import_verilog(HDL);p=result["project"]
        self.assertEqual(p["top_module"],"top")
        self.assertEqual(result["source_map"]["top/child"]["line"],6)
        exp=export_verilog(p);q=import_verilog(exp["source"],exp["top"])["project"]
        for x,z in itertools.product(range(4),repeat=2):
            values={"x":format(x,"02b"),"z":format(z,"02b")};want=format(((~x)&3)^z,"02b")
            self.assertEqual(eval_known(p,values,"y"),want)
            self.assertEqual(eval_known(q,{exp["ports"][k]:v for k,v in values.items()},exp["ports"]["y"]),want)
        self.assertEqual(export_verilog(p),exp)

    def test_reject_unsupported_hdl(self):
        for text in (chr(96)+'include "evil.v"','module top(input a,output y); initial $display("x"); endmodule',
                     "module top(input [0:2] a, output y); assign y=a; endmodule",
                     "module top(input a, output y); assign y=missing; endmodule",
                     "module top(input a, output [1:0] y); assign y=a; endmodule",
                     "module top(input a, output y); assign y=2'b1; endmodule",
                     "module top(input a, output y); top self(.a(a),.y(y)); endmodule"):
            with self.assertRaises((HDLError,ValueError),msg=text):import_verilog(text)
        with self.assertRaisesRegex(HDLError,"line 2, column"):
            import_verilog("module top(input a, output y);\n$evil; endmodule")
        p=synthesize("a",{"a":1})
        self.assertEqual(eval_known(import_verilog("module top(input a,output y); assign y=a; endmodule")["project"],{"a":"Z"},"y"),"Z")
        p["modules"][0]["instances"].append({"id":"clock","kind":"clock","params":{}})
        with self.assertRaises(ValueError):export_verilog(p)

    def test_neutral_roundtrip_layout_diff(self):
        p=synthesize("a XOR b",{"a":1,"b":1})
        restored=import_netlist(export_netlist(p))
        self.assertEqual(canonical_project(restored),canonical_project(p))
        self.assertEqual(project_hash(restored),project_hash(p))
        self.assertEqual(restored["layout"],p["layout"])
        for a,b in itertools.product("01",repeat=2):
            self.assertEqual(eval_known(restored,{"a":a,"b":b},"out"),str(int(a!=b)))
        n=export_netlist(p);n["project"]["name"]="corrupt"
        with self.assertRaisesRegex(ValueError,"digest"):import_netlist(n)
        q=copy.deepcopy(p);q["layout"]["main"]["positions"]["g0"]=[12,34]
        self.assertFalse(diff(p,q)["electrical_changed"])
        self.assertTrue(diff(p,q)["layout_changed"])
        self.assertIn('"node:main/g0"',dot(p))
        self.assertEqual(dot(p),dot(copy.deepcopy(p)))

    def test_logisim_known_pins_bus_and_crossing(self):
        def pin(name,loc,output=False,width=2):
            return f'<comp lib="0" name="Pin" loc="{loc}"><a name="label" val="{name}"/><a name="width" val="{width}"/><a name="output" val="{str(output).lower()}"/></comp>'
        header='<project source="5.0.0" version="1.0"><lib name="0" desc="#Wiring"/><main name="main"/><circuit name="main">'
        body=pin("a","(0,20)")+pin("y","(40,20)",True)+pin("b","(20,0)")+pin("z","(20,40)",True)+'<wire from="(0,20)" to="(40,20)"/><wire from="(20,0)" to="(20,40)"/>'
        text=header+body+"</circuit></project>"
        p=import_logisim(text)["project"]
        self.assertEqual(len(p["modules"][0]["nets"]),2)
        self.assertEqual(eval_known(p,{"a":"01","b":"10"},"y"),"01")
        self.assertEqual(eval_known(p,{"a":"01","b":"10"},"z"),"10")
        for bad in (text.replace('val="2"','val="3"',1),text.replace('name="Pin"','name="AND Gate"',1),
            "<!DOCTYPE a [<!ENTITY x SYSTEM 'file:///etc/passwd'>]>"+text,
            text.replace('to="(40,20)"','to="(20,20)"')):
            with self.assertRaises(ValueError):import_logisim(bad)

    def test_unavailable_adapter(self):
        p=import_verilog(HDL)["project"]
        with patch("aethercircuit.external.capabilities",return_value={"icarus":None,"vvp":None,"resource_limiter":True}):
            self.assertEqual(compare_icarus(p)["status"],"UNAVAILABLE")
