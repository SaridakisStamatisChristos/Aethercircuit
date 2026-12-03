"""Require independent regression tests to kill three deliberately injected faults."""
from pathlib import Path
import tempfile
import shutil
import subprocess
import sys
import os
import json

root=Path(__file__).resolve().parents[1]
mutations=[
    ("inverted_carry","logic.py",'flag = Bits(str(int(raw < 0 if subtract else raw >= 1<<w)))','flag = Bits(str(1-int(raw < 0 if subtract else raw >= 1<<w)))',"test_logic.py"),
    ("reversed_slice","logic.py",'return Bits(self.text[self.width-1-hi:self.width-lo])','return Bits(self.text[self.width-1-hi:self.width-lo][::-1])',"test_logic.py"),
    ("early_capture","sim.py",'inputs={pin:projected.get(net,self.values[net]) for pin,net in n.inputs.items()}','inputs={pin:(self.values[net] if n.kind=="dff" and pin=="d" else projected.get(net,self.values[net])) for pin,net in n.inputs.items()}',"test_sim.py"),
]
results=[]
for name,filename,before,after,pattern in mutations:
    with tempfile.TemporaryDirectory() as tmp:
        package=Path(tmp)/"aethercircuit";shutil.copytree(root/"src/aethercircuit",package)
        p=package/filename;source=p.read_text(encoding="utf-8")
        assert source.count(before)==1,(name,"mutation target drift")
        source=source.replace(before,after)
        p.write_text(source,encoding="utf-8")
        env={**os.environ,"PYTHONPATH":tmp}
        result=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",pattern],cwd=root,env=env,capture_output=True,text=True,timeout=60)
        # Syntax/import errors do not count as a killed semantic mutant.
        assert result.returncode!=0 and "AssertionError" in result.stderr and "FAILED (failures=" in result.stderr,(name,result.stdout,result.stderr)
        results.append({"mutant":name,"killed":True,"test":pattern,"exit":result.returncode})
Path("out").mkdir(exist_ok=True)
Path("out/mutations.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
print(json.dumps(results,indent=2))
