import copy
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from aethercircuit import compile_design,Simulator
from aethercircuit.cli import main
from aethercircuit.lab import inspect_net,export_trace
from aethercircuit.model import load_project,project_hash,layout_hash,execution_hash
from aethercircuit.storage import export_bundle,import_bundle,load_bundle,save_project
from aethercircuit.studio import Studio
from test_sim import project,inst,net,stim
ROOT=Path(__file__).resolve().parents[1]
EXAMPLE=ROOT/"examples/arithmetic/half-adder.acircuit.json"

class LabClosure(unittest.TestCase):
    def test_canonical_reorder_and_digest_domains(self):
        p=load_project(EXAMPLE);q=copy.deepcopy(p)
        for m in q["modules"]:
            m["instances"].reverse();m["nets"].reverse()
            for n in m["nets"]:n["endpoints"].reverse()
        q["testbenches"][0]["stimuli"].reverse();q["testbenches"][0]["expect"].reverse()
        self.assertEqual(project_hash(p),project_hash(q))
        self.assertEqual(compile_design(p).hash,compile_design(q).hash)
        self.assertEqual(execution_hash(p,p["testbenches"][0]),execution_hash(q,q["testbenches"][0]))
        q["name"]="Different title"
        self.assertNotEqual(layout_hash(p),layout_hash(q))
        self.assertEqual(compile_design(p).hash,compile_design(q).hash)
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/"a.json";b=Path(td)/"b.json"
            save_project(a,p);q["name"]=p["name"];save_project(b,q)
            self.assertEqual(a.read_bytes(),b.read_bytes())

    def test_cone_and_selected_interchange(self):
        p=load_project(EXAMPLE);d=compile_design(p)
        info=inspect_net(d,"main/sum_wire")
        self.assertEqual(info["width"],1)
        self.assertTrue({"main/a","main/b"}<=set(info["upstream"]["nodes"]))
        s=Simulator(d,p["testbenches"][0]["stimuli"]).run(1)
        selected=["main/sum_wire"]
        j=json.loads(export_trace(s,"json",selected));self.assertEqual(list(j["aliases"]),selected)
        self.assertTrue(all(c["signal"] in j["initial"] for c in j["changes"]))
        rows=list(csv.DictReader(io.StringIO(export_trace(s,"csv",selected))))
        self.assertEqual({row["signal"] for row in rows},set(selected))
        v=export_trace(s,"vcd",selected);self.assertEqual(v.count("$var "),1)
        self.assertIn("delta indices not representable",v)

    def test_bundle_import_and_invalid_zip(self):
        p=load_project(EXAMPLE)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);bundle=root/"project.zip";export_bundle(p,bundle,root)
            restored=import_bundle(bundle,root,"imported")
            self.assertEqual(project_hash(load_project(restored)),project_hash(p))
            with self.assertRaises(FileExistsError):import_bundle(bundle,root,"imported")
            bad=root/"bad.zip";bad.write_bytes(b"not a zip")
            with self.assertRaises(ValueError):load_bundle(bad)
            with self.assertRaises(ValueError):import_bundle(bundle,root,"../bad")
            self.assertEqual(project_hash(load_project(restored)),project_hash(p))

    def test_failed_edit_preserves_history(self):
        with tempfile.TemporaryDirectory() as td:
            s=Studio(td);p=load_project(EXAMPLE)
            before=copy.deepcopy(s.project)
            with patch("aethercircuit.studio.atomic_write",side_effect=OSError("injected")):
                with self.assertRaises(OSError):s.edit(p,0)
            self.assertEqual(s.project,before);self.assertEqual(s.undo,[]);self.assertEqual(s.revision,0)
            with self.assertRaises(ValueError):s.new(0,{})
            self.assertEqual(s.project,before);self.assertEqual(s.revision,0)

    def test_cli_error_codes_and_json(self):
        def invoke(args):
            output=io.StringIO();errors=io.StringIO()
            with contextlib.redirect_stdout(output),contextlib.redirect_stderr(errors):
                rc=main(args)
            return rc,output.getvalue(),errors.getvalue()
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/"bad.acircuit.json";f.write_text("not JSON")
            rc,_,err=invoke(["--json","validate",str(f)])
            self.assertEqual(rc,2);self.assertEqual(json.loads(err)["code"],"INVALID_INPUT")
            p=load_project(EXAMPLE);p["testbenches"][0]["expect"][0]["value"]="0"
            save_project(f,p)
            rc,_,err=invoke(["test",str(f),"--bench",p["testbenches"][0]["id"],"--json"])
            self.assertEqual(rc,1);self.assertEqual(json.loads(err)["code"],"ASSERTION_FAILED")
            p["simulation"]["max_events"]=1;save_project(f,p)
            rc,_,err=invoke(["simulate",str(f),"--until","1","--json"])
            self.assertEqual(rc,3);self.assertEqual(json.loads(err)["code"],"EVENT_LIMIT")
            rc,_,err=invoke(["--json","validate",str(Path(td)/"absent.json")])
            self.assertEqual(rc,4);self.assertEqual(json.loads(err)["code"],"DEPENDENCY_OR_IO")

    def test_failure_retains_exact_trace_for_navigation(self):
        p=load_project(EXAMPLE);p["testbenches"][0]["expect"][0]["value"]="0"
        with tempfile.TemporaryDirectory() as td:
            s=Studio(td);s.edit(p,0);res=s.test_bench(1,p["testbenches"][0]["id"])
            self.assertFalse(res["pass"]);fail=res["failures"][0]
            self.assertEqual(s.trace(fail["signal"],fail["tick"],fail["tick"])["value"],fail["actual"])
