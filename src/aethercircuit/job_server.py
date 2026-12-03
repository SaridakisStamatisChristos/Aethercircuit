"""Explicit authenticated independent experiment endpoint (loopback only by default).
No filesystem, executable, extension import, or shared mutable simulation state.
"""
from http.server import HTTPServer,BaseHTTPRequestHandler
import secrets
from .model import loads,canonical
from .experiments import run_jobs

def make_server(token,port=0):
    if not isinstance(token,str) or len(token)<32:raise ValueError("explicit token at least 32 characters")
    class Handler(BaseHTTPRequestHandler):
        def setup(self):super().setup();self.connection.settimeout(10)
        def log_message(self,*args):pass
        def reply(self,status,data):
            b=canonical(data);self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
        def do_POST(self):
            if self.path!="/v1/jobs":return self.reply(404,{"error":"unknown endpoint"})
            if self.headers.get("Host")!=f"127.0.0.1:{self.server.server_port}" or self.headers.get("Origin") is not None or not secrets.compare_digest(self.headers.get("Authorization",""),"Bearer "+token):return self.reply(403,{"error":"unauthorized"})
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 1<=n<=4*1024*1024 or self.headers.get_content_type()!="application/json":raise ValueError("request cap/type")
                doc=loads(self.rfile.read(n).decode("utf-8"))
                self.reply(200,{"jobs":run_jobs(doc,workers=2,timeout=30)})
            except (ValueError,RuntimeError,TimeoutError,KeyError,TypeError) as e:self.reply(400,{"error":str(e)})
    return HTTPServer(("127.0.0.1",port),Handler)
