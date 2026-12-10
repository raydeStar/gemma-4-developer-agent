"""Exercise the independent Windows cutoff with an owned sleeping CPU child."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

out=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix='body-watchdog-check-') as td:
    ready=Path(td)/'ready.json'
    child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'],creationflags=subprocess.CREATE_NO_WINDOW)
    start=time.monotonic()
    guard=subprocess.Popen([sys.executable,str(out/'owned_watchdog.py'),str(child.pid),str(time.time()+2),str(ready)],creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        child.wait(timeout=10);guard.wait(timeout=5)
        evidence={'handle':json.loads(ready.read_text()),'child_exit':child.returncode,'guard_exit':guard.returncode,'elapsed_seconds':time.monotonic()-start,'gpu_started':False}
        assert evidence['handle']['handle_opened'] and child.returncode==124 and guard.returncode==0
        (out/'watchdog-cpu-check.json').write_text(json.dumps(evidence,indent=2))
        print('Independent cutoff passed; this sleeper has been properly dismissed.')
    finally:
        if child.poll() is None:child.terminate();child.wait()
        if guard.poll() is None:guard.terminate();guard.wait()
