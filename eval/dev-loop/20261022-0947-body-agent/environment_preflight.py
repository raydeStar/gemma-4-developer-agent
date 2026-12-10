"""Read and pin existing task environments before any repository inference."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[2]
prior=json.loads((ROOT/'eval/dev-loop/20261022-0901-context-pair/plan.json').read_text())
rows=[]
code='''import hashlib,importlib.metadata as m,inspect,json,sys
from pathlib import Path
from swegemma.harness import agent_runner,verification,container_setup
from swegemma.sandbox.subprocess import SubprocessManager
from swegemma.tools import base
from adk_eval_core.plugins import ModelRetryPlugin
files={n:Path(inspect.getfile(x)) for n,x in [('agent_runner',agent_runner),('verifier',verification),('setup',container_setup),('sandbox',SubprocessManager),('tool_base',base),('retry',ModelRetryPlugin)]}
names=set(sys.argv[1:])|{'swegemma','adk-submission','adk-eval-core','google-adk','litellm'}
print(json.dumps({'python':sys.version,'packages':{n:m.version(n) for n in sorted(names)},'source_hashes':{n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in files.items()}}))
'''
for row in prior['rows']:
    lock=ROOT/'eval/lora-rft-20261016/pool/env'/row['environment']/'requirements.lock'
    assert hashlib.sha256(lock.read_bytes()).hexdigest()==row['requirements_sha256']
    required=dict(re.findall(r'^([A-Za-z0-9_.-]+)==([^\s]+)',lock.read_text(),re.M))
    done=subprocess.run([row['python'],'-c',code,*required],capture_output=True,text=True,check=True,timeout=90)
    identity=json.loads(done.stdout)
    mismatches={n:{'expected':v,'actual':identity['packages'].get(n)} for n,v in required.items() if identity['packages'].get(n)!=v}
    rows.append({'task':row['task'],'python':row['python'],'identity':identity,'lock_mismatches':mismatches})
    print(json.dumps({'task':row['task'],'matched':not mismatches}),flush=True)
result={'rows':rows,'ready':not any(r['lock_mismatches'] for r in rows),'inference_calls':0}
with (OUT/'environment-preflight.json').open('x') as f:json.dump(result,f,indent=2)
assert result['ready']
