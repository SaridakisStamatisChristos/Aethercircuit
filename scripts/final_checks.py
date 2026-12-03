import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
out=Path("out");out.mkdir(exist_ok=True)
r=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-v"],capture_output=True,text=True)
(out/"tests.log").write_text(r.stdout+r.stderr,encoding="utf-8")
print(r.stdout+r.stderr)
if r.returncode:raise SystemExit(r.returncode)
for cmd in ([sys.executable,"-m","ruff","check","src","tests","scripts","benchmarks","--select","E9,F63,F7,F82"],[sys.executable,"-m","mypy","--strict","--follow-imports=silent","src/aethercircuit/logic.py"]):
    subprocess.run(cmd,check=True)
subprocess.run([sys.executable,"scripts/mutation_check.py"],check=True)
subprocess.run([sys.executable,"scripts/evidence.py"],check=True)
subprocess.run([sys.executable,"benchmarks/run.py"],check=True)
subprocess.run([sys.executable,"tests/ui/browser.py"],check=True)
subprocess.run([sys.executable,"scripts/verify_package.py"],check=True)
subprocess.run([sys.executable,"scripts/expansion_evidence.py"],check=True)
subprocess.run([sys.executable,"benchmarks/expansion.py"],check=True)
(out/"license-inventory.txt").write_text(Path("THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8"),encoding="utf-8")
(out/"dependencies.txt").write_text(subprocess.check_output([sys.executable,"-m","pip","freeze"],text=True),encoding="utf-8")
paths=sorted(p for p in out.rglob("*") if p.is_file() and not any(x.startswith(".aether-video-") or x=="offline-venv" for x in p.parts))
manifest={"head_sha":os.getenv("CANDIDATE_SHA",os.getenv("GITHUB_SHA")),"files":{p.relative_to(out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}
(out/"checksums.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
