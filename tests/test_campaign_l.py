import itertools,random,unittest,threading,urllib.request,urllib.error,json
from pathlib import Path
from copy import deepcopy
from aethercircuit.logic import Bits,gate,resolve,mux
from aethercircuit import packed,Simulator,compile_design
from aethercircuit.model import load_project
from aethercircuit.lab import run_testbench
from aethercircuit.experiments import DesignCache,run_jobs
from aethercircuit.extensions import Adapter,register,sample_majority
from aethercircuit.gpu import batch_gate
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]/"examples"

class CampaignL(unittest.TestCase):
    def test_packed_exhaustive_and_random(self):
        for row in itertools.product("01XZ",repeat=3):
            values=tuple(Bits(x) for x in row)
            for k in ("and","or","xor","nand","nor","xnor"):self.assertEqual(packed.gate(k,*values),gate(k,*values))
            self.assertEqual(packed.resolve(1,values),resolve(1,values))
            self.assertEqual(packed.mux(*values),mux(*values))
        rng=random.Random(9001)
        for w in (1,8,64,256,4096):
            for _ in range(10):
                values=[Bits("".join(rng.choices("01XZ",k=w))) for _ in range(3)]
                for k in ("and","or","xor","nand","nor","xnor"):self.assertEqual(packed.gate(k,*values),gate(k,*values))
                self.assertEqual(packed.resolve(w,values),resolve(w,values))
        for p in ROOT.rglob("*.acircuit.json"):
            q=load_project(p);d=compile_design(q)
            for b in q["testbenches"]:
                self.assertEqual(run_testbench(d,b).trace_data(),run_testbench(d,b,backend="packed").trace_data())
    def test_cache_identity_and_process_order(self):
        p=load_project(ROOT/"arithmetic/half-adder.acircuit.json");cache=DesignCache(2);d=cache.compile(p)
        q=deepcopy(p);q["name"]="changed presentation";self.assertIs(cache.compile(q),d)
        q["simulation"]["max_events"]=500;self.assertIsNot(cache.compile(q),d)
        q=deepcopy(p);q["modules"][0]["instances"][2]["kind"]="or";self.assertNotEqual(cache.compile(q).hash,d.hash)
        doc={"schema_version":1,"jobs":[{"id":"a","project":p,"bench":"truth"},{"id":"b","project":p,"bench":"truth","backend":"packed"}]}
        a=run_jobs(doc,workers=1);b=run_jobs(doc,workers=2)
        self.assertEqual(a,b);self.assertEqual([x["id"] for x in b],["a","b"])
        self.assertEqual(b[0]["trace_hash"],b[1]["trace_hash"])
    def test_trusted_extension(self):
        from aethercircuit.components import evaluate,ports
        register(sample_majority())
        for row in itertools.product("01",repeat=3):
            v=evaluate("ext_majority",{"version":"1.0.0"},{k:Bits(x) for k,x in zip("abc",row)})[0]
            self.assertEqual(v["out"].text,str(int(row.count("1")>=2)))
        for k,p in (("ext_uninstalled",{"version":"1.0.0"}),("ext_majority",{"version":"2.0.0"}),("ext_majority",{"version":"1.0.0","path":"evil.py"})):
            with self.assertRaises(ValueError):ports(k,p)
        p=load_project(ROOT/"arithmetic/half-adder.acircuit.json")
        p["modules"][0]["instances"]=[{"id":k,"kind":"switch","params":{"initial":"1"}} for k in "abc"]+[{"id":"m","kind":"ext_majority","params":{"version":"1.0.0"}}]
        p["modules"][0]["nets"]=[{"id":k,"width":1,"endpoints":[[k,"out"],["m",k]]} for k in "abc"]+[{"id":"out","width":1,"endpoints":[["m","out"]]}]
        p["layout"]={};p["testbenches"]=[]
        self.assertEqual(Simulator(compile_design(p)).run(0).snapshot()["main/out"],"1")
        with self.assertRaises(ValueError):register(Adapter("ext_bad","1.0.0",{"a":1},{"out":1},lambda i:i,sdk_version=2))
    def test_gpu_fallback(self):
        rows=[(Bits("01XZ"*16),Bits("XZ01"*16))]
        with patch("aethercircuit.gpu.capabilities",return_value={"available":False,"reason":"no GPU"}):
            self.assertEqual(batch_gate("and",rows)["values"],[gate("and",*rows[0]).text])
            with self.assertRaises(RuntimeError):batch_gate("and",rows,require_gpu=True)
    def test_authenticated_job_endpoint(self):
        from aethercircuit.job_server import make_server
        p=load_project(ROOT/"arithmetic/half-adder.acircuit.json")
        token="a"*40
        with make_server(token) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            url=f"http://127.0.0.1:{server.server_port}/v1/jobs"
            data=json.dumps({"schema_version":1,"jobs":[{"id":"local","project":p,"bench":"truth"}]}).encode()
            try:
                with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(urllib.request.Request(url,data=data,headers={"Content-Type":"application/json"}),timeout=10)
                self.assertEqual(e.exception.code,403)
                with urllib.request.urlopen(urllib.request.Request(url,data=data,headers={"Content-Type":"application/json","Authorization":"Bearer "+token}),timeout=30) as f:self.assertEqual(json.load(f)["jobs"][0]["status"],"PASS")
            finally:server.shutdown();t.join()
