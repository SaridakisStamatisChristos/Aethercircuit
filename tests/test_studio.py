import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import re
from aethercircuit.studio import make_server,Studio,Conflict,registry
from aethercircuit.model import load_project
from aethercircuit.storage import workspace_path
ROOT=Path(__file__).resolve().parents[1]

class StudioTests(unittest.TestCase):
    def test_revision_and_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Studio(tmp)
            p=load_project(ROOT/"examples/arithmetic/half-adder.acircuit.json")
            s.edit(p,0)
            with self.assertRaises(Conflict):s.edit(p,0)
            job=s.start(1,1,"truth")
            s.edit(p,1)
            s.action(job["id"],"resume")
            done=s.action(job["id"],"advance")
            self.assertEqual(done["state"],"done")
            self.assertEqual(done["revision"],1)
            self.assertEqual(done["values"]["main/carry_wire"],"1")
            s.save("half.acircuit.json",2)
            s.new(2);s.open("half.acircuit.json",3)
            self.assertEqual(s.project,p)
            with self.assertRaises(ValueError):workspace_path(tmp,"../bad")
    def test_http_origin_and_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            server,_=make_server(tmp,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f"http://127.0.0.1:{server.server_port}"
            try:
                html=urlopen(base).read().decode()
                token=re.search(r'name="aether-token" content="([^"]+)"',html).group(1)
                for headers in ({},{"X-Aether-Token":token,"Origin":"http://evil.example"},{"X-Aether-Token":token,"Host":"evil.example"}):
                    with self.assertRaises(HTTPError) as err:urlopen(Request(base+"/api/v1/project",headers=headers))
                    self.assertEqual(err.exception.code,403)
                p=json.loads(urlopen(Request(base+"/api/v1/project",headers={"X-Aether-Token":token})).read())
                self.assertEqual(p["revision"],0)
                self.assertGreater(len(registry()),20)
            finally:server.shutdown();server.server_close();thread.join()
