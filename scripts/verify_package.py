"""Build a wheelhouse and rehearse a network-free install in a fresh venv."""
import os
import subprocess
import sys
import venv
from pathlib import Path
out=Path("out");out.mkdir(exist_ok=True)
wheelhouse=out/"wheelhouse";wheelhouse.mkdir(exist_ok=True)
subprocess.run([sys.executable,"-m","pip","wheel",".[analog]","--wheel-dir",str(wheelhouse)],check=True)
target=out/"offline-venv";venv.EnvBuilder(with_pip=True).create(target)
python=target/("Scripts/python.exe" if os.name=="nt" else "bin/python")
subprocess.run([str(python),"-m","pip","install","--no-index","--find-links",str(wheelhouse),"aethercircuit"],check=True)
subprocess.run([str(python),"-m","aethercircuit.cli","doctor"],check=True)
subprocess.run([str(python),"-m","aethercircuit.cli","test","examples/arithmetic/half-adder.acircuit.json","--bench","truth"],check=True)
subprocess.run([str(python),"-m","pip","install","--no-index","--find-links",str(wheelhouse),"aethercircuit[analog]"],check=True)
subprocess.run([str(python),"-c","import numpy; assert numpy.__version__=='2.2.6'"],check=True)
import tempfile
with tempfile.TemporaryDirectory() as isolated:
    listing=subprocess.check_output([str(python.resolve()),"-m","aethercircuit.cli","examples","list"],cwd=isolated,text=True)
    assert "half-adder.acircuit.json" in listing and "cpu8.acircuit.json" in listing,listing
