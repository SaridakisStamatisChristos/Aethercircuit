import unittest
from pathlib import Path
from aethercircuit import load_project,compile_design,run_testbench
class ExampleTests(unittest.TestCase):
    def test_all_editable_examples(self):
        for path in sorted((Path(__file__).resolve().parents[1]/"examples").rglob("*.acircuit.json")):
            with self.subTest(path=path):
                p=load_project(path);d=compile_design(p)
                for b in p["testbenches"]:run_testbench(d,b)
