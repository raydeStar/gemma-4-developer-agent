"""Two synthetic full-agent episodes, one per arm, no retries or repository tasks."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from strict_proxy import Proxy

ROOT=Path(__file__).resolve().parent

def main():
    assert os.environ['SELECTED_BENCHMARK_MODEL']=='google/gemma-4-31b'
    assert time.time()<datetime(2026,10,22,18,0,tzinfo=timezone.utc).timestamp(), 'API readiness window closed'
    upstream=os.environ['MODEL_PROXY_URL'].rstrip('/')+'/chat/completions'
    key=os.environ['MODEL_PROXY_API_KEY']
    task=json.loads((ROOT/'synthetic/task.json').read_text())
    spent=0.; rows=[]
    for arm in ['control','candidate']:
        proxy=Proxy(upstream,key,'kaggle',ROOT/arm/'transport',0.25-spent,8,min(time.time()+700,datetime(2026,10,22,18,0,tzinfo=timezone.utc).timestamp()))
        base=proxy.start()
        spec={'task':task,'arm':arm,'out':str(ROOT/arm/'episode'),'base_url':base,'tasks_path':str(ROOT/'synthetic/task.json'),
              'snapshot':str(ROOT/'synthetic/toy.tgz'),'bundle':str(ROOT/'bundles'/arm),'max_model_requests':8,'sandbox_root':f'/tmp/body-agent-smoke-20261022/{arm}'}
        path=ROOT/(arm+'-spec.json');path.write_text(json.dumps(spec))
        with (ROOT/(arm+'-console.log')).open('w') as log:
            worker_env={k:v for k,v in os.environ.items() if k not in ('MODEL_PROXY_API_KEY','MODEL_PROXY_URL','KAGGLE_API_TOKEN','KAGGLE_KEY')}
            try: proc=subprocess.run([sys.executable,str(ROOT/'episode.py'),str(path)],env=worker_env,stdout=log,stderr=subprocess.STDOUT,timeout=700)
            except subprocess.TimeoutExpired:proc=None
        proxy.close();spent+=proxy.gate.spent
        result_path=ROOT/arm/'episode/result.json'
        result=json.loads(result_path.read_text()) if result_path.exists() else {'arm':arm,'state':'PROCESS_ERROR'}
        result.update(model_calls=proxy.gate.calls,cost_usd=proxy.gate.spent,transport_failure=proxy.gate.failed)
        rows.append(result)
        # The second arm is scheduled only while transport accounting remains safe.
        if proxy.gate.failed:break
    ready=len(rows)==2 and all(r['state']=='PASS' and not r.get('transport_failure') and r['model_calls']<=8 for r in rows)
    (ROOT/'smoke-results.json').write_text(json.dumps({'rows':rows,'spent_usd':spent,'ready':ready},indent=2))
    print(json.dumps({'ready':ready,'calls':sum(r['model_calls'] for r in rows),'spent_usd':spent}),flush=True)

if __name__=='__main__':main()
