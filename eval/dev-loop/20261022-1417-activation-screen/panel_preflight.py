"""Validate the full real execution-host plan without consuming a task or model call."""
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import subprocess
import sys
from freeze import build,ledger_path
from prepare import OUT,ROOT,sha

def check():
    for value in ['../escape','/tmp/escape']:
        try:ledger_path(value)
        except AssertionError:pass
        else:raise AssertionError('Unsafe ledger path accepted')
    assert ledger_path('experiments\\process-v1\\policy.json')==ledger_path('experiments/process-v1/policy.json')
    plan=build('local',{'state':'CPU_ONLY_NO_ALLOCATION'})
    identities={}
    for row in plan['rows']:
        lock=ROOT/'eval/lora-rft-20261016/pool/env'/row['environment']/'requirements.lock'
        required=dict(re.findall(r'^([A-Za-z0-9_.-]+)==([^\s]+)',lock.read_text(),re.M))
        code='import importlib.metadata as m,json; names='+repr(list(required))+'; print(json.dumps({n:m.version(n) for n in names}))'
        p=subprocess.run([row['python'],'-c',code],capture_output=True,text=True,check=True,timeout=60)
        actual=json.loads(p.stdout);assert actual==required,row['task']+' dependency mismatch'
        identities[row['task']]=actual
    return {'ready':True,'at_utc':datetime.now(timezone.utc).isoformat(),'host_platform':sys.platform,'inference_calls':0,'repository_attempts':0,'plan':plan,'dependency_identities':identities,'preflight_sha256':sha(Path(__file__)),'freeze_sha256':sha(OUT/'freeze.py')}

if __name__=='__main__':
    name=sys.argv[1]
    assert Path(name).name==name and name.endswith('.json')
    result=check()
    with (OUT/name).open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps({'ready':result['ready'],'host':sys.platform,'tasks_checked':len(result['plan']['rows']),'inference_calls':0}))
