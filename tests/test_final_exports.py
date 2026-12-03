import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from aethercircuit import compile_design,run_testbench,load_project
from aethercircuit.atlas import export_atlas,detail_windows
from aethercircuit.geometry import geometry
from aethercircuit.video import publish_render,verify_render_manifest
from aethercircuit.storage import atomic_write
from test_sim import project,inst,net

ROOT=Path(__file__).resolve().parents[1]
def sha(data):return hashlib.sha256(data).hexdigest()

class FinalExports(unittest.TestCase):
    def test_cpu_atlas_coverage_and_manifest(self):
        p=load_project(ROOT/"examples/cpu8/cpu8.acircuit.json")
        sim=run_testbench(compile_design(p),p["testbenches"][0])
        g=geometry(p,"core")
        windows=detail_windows(g,1920,1080)
        expected=set(g["boxes"])|{"@"+q["pin"] for q in g["pins"] if q["instance"]=="@"}
        self.assertEqual({k for w in windows for k in w["objects"]},expected)
        for w in windows:self.assertGreaterEqual(w["scale"],1.0)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/"cpu.zip";meta=export_atlas(p,out,sim=sim,module="core")
            with zipfile.ZipFile(out) as z:
                self.assertEqual(set(z.namelist()),set(meta["files"])|{"manifest.json"})
                self.assertEqual(json.loads(z.read("manifest.json")),meta)
                for k,v in meta["files"].items():self.assertEqual(sha(z.read(k)),v)
                inv=json.loads(z.read("inventory.json"))
                self.assertEqual({n["id"] for n in inv["nets"]},set(g["routes"]))
                self.assertEqual({i["id"] for i in inv["components"]},set(g["boxes"]))
                self.assertTrue(z.read("detail-preview.png").startswith(b"\x89PNG"))
                self.assertGreater(meta["register_pages"],0)
            with self.assertRaises(FileExistsError):export_atlas(p,out,sim=sim,module="core")
            with self.assertRaisesRegex(RuntimeError,"CANCELLED"):export_atlas(p,Path(td)/"cancel.zip",sim=sim,module="core",cancel=lambda:True)
            self.assertFalse((Path(td)/"cancel.zip").exists())

    def test_empty_atlas(self):
        p=project([],[])
        with tempfile.TemporaryDirectory() as td:
            meta=export_atlas(p,Path(td)/"empty.zip",width=640,height=480)
            self.assertEqual(meta["details"],[])
            self.assertEqual(meta["register_pages"],0)

    def test_publication_rollback_and_integrity(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);out=root/"lesson.mp4";tmp=root/"staged.mp4";side=out.with_suffix(".manifest.json");subtitle=out.with_suffix(".srt")
            tmp.write_bytes(b"old media")
            first=publish_render(out,tmp,{"sha256":sha(b"old media")},b"old captions",False)
            self.assertEqual(verify_render_manifest(out),first)
            saved=tuple(p.read_bytes() for p in (out,side,subtitle))
            tmp.write_bytes(b"new media")
            def fail_marker(path,data,overwrite=True):
                if Path(path)==side:raise OSError("injected marker failure")
                atomic_write(path,data,overwrite=overwrite)
            with patch("aethercircuit.video.atomic_write",side_effect=fail_marker):
                with self.assertRaisesRegex(OSError,"injected marker failure"):
                    publish_render(out,tmp,{"sha256":sha(b"new media")},b"new captions",True)
            self.assertEqual(tuple(p.read_bytes() for p in (out,side,subtitle)),saved)
            self.assertEqual(verify_render_manifest(out),first)
            tmp.write_bytes(b"new media")
            second=publish_render(out,tmp,{"sha256":sha(b"new media")},None,True)
            self.assertFalse(subtitle.exists());self.assertEqual(verify_render_manifest(out),second)
            out.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError,"digest mismatch"):verify_render_manifest(out)
            subtitle.write_bytes(b"unrelated user file");tmp.write_bytes(b"third")
            with self.assertRaises(ValueError):publish_render(out,tmp,{"sha256":sha(b"third")},None,True)
            self.assertEqual(subtitle.read_bytes(),b"unrelated user file")

    def test_true_crossing_and_explicit_junction_semantics(self):
        from aethercircuit import Simulator
        p=project([inst("a","switch",initial="1"),inst("b","probe"),inst("c","switch",initial="0"),inst("d","probe")],
            [net("first",("a","out"),("b","in")),net("second",("c","out"),("d","in"))])
        p["layout"]["main"]={"positions":{"a":[0,150],"b":[650,150],"c":[300,-150],"d":[300,450]},"rotation":{"c":90,"d":90}}
        g=geometry(p,"main")
        h=g["routes"]["first"]["segments"][0];v=g["routes"]["second"]["segments"][0]
        self.assertTrue(h[0][0]<v[0][0]<h[1][0] and v[0][1]<h[0][1]<v[1][1])
        self.assertFalse(g["routes"]["first"]["junctions"]);self.assertFalse(g["routes"]["second"]["junctions"])
        s=Simulator(compile_design(p)).run(0)
        self.assertEqual((s.value_at("main/first",0),s.value_at("main/second",0)),("1","0"))
        m=p["modules"][0];m["nets"][0]["endpoints"].extend(m["nets"][1]["endpoints"]);m["nets"].pop()
        s=Simulator(compile_design(p)).run(0)
        self.assertEqual(s.value_at("main/first",0),"X")
        self.assertTrue(any("CONTENTION" in str(d) for d in s.diagnostics))
