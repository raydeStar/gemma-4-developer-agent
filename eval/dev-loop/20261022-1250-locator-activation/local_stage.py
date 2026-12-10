"""WSL stage runner: use existing per-task environments, clean snapshots, exact schedule."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from readout import gate,metrics,stable

OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[2];POOL=ROOT/'eval/lora-rft-20261016/pool'

def task_data(iid):
    for line in (POOL/'tasks.jsonl').read_bytes().splitlines():
        hit=re.search(rb'"instance_id"\s*:\s*"([^"\\]+)"',line)
        if hit and hit[1].decode()==iid:
            d=json.loads(line);d['patch']=''
            return d,hashlib.sha256(line).hexdigest()
    raise KeyError(iid)

def launch(spec,python,folder,deadline):
    folder.mkdir(parents=True,exist_ok=False)
    p=folder/'spec.json';p.write_text(json.dumps(spec))
    with (folder/'console.log').open('w') as log:
        proc=subprocess.Popen([python,str(OUT/'episode.py'),str(p)],stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:proc.wait(timeout=min(900,max(1,deadline-time.time())))
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGTERM)
            try:proc.wait(timeout=15)
            except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
    return proc.returncode

if __name__=='__main__':
    raise SystemExit('Import the launch helper from the bounded driver; this module does not dispatch a panel itself.')
