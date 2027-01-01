"""Run the mock and offline tests in isolated Python processes on Windows."""
import subprocess
import sys
from pathlib import Path

base=Path(__file__).resolve().parent
tests=sorted(base.glob("test_*.py"))
for path in tests:
    subprocess.run([sys.executable,"-B","-X","utf8",path.name],cwd=base,check=True,timeout=50)
subprocess.run([sys.executable,"-B","smoke.py",sys.executable,"server.py"],cwd=base,check=True,timeout=90)
print("PASS",len(tests),"offline test scripts and stdio smoke tests")
