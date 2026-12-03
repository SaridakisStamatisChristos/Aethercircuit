"""Build a wheelhouse and rehearse a network-free install in a fresh venv."""
import os
import subprocess
import sys
import venv
from pathlib import Path
out=Path("out");out.mkdir(exist_ok=True)
wheelhouse=out/"wheelhouse";wheelhouse.mkdir(exist_ok=True)
subprocess.run([sys.executable,"-m","pip","wheel",".","--wheel-dir",str(wheelhouse)],check=True)
target=out/"offline-venv";venv.EnvBuilder(with_pip=True).create(target)
python=target/("Scripts/python.exe" if os.name=="nt" else "bin/python")
subprocess.run([str(python),"-m","pip","install","--no-index","--find-links",str(wheelhouse),"aethercircuit"],check=True)
subprocess.run([str(python),"-m","aethercircuit.cli","doctor"],check=True)
subprocess.run([str(python),"-m","aethercircuit.cli","test","examples/arithmetic/half-adder.acircuit.json","--bench","truth"],check=True)
