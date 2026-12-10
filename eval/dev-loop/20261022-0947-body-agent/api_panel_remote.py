"""One frozen paired panel on Kaggle's selected Gemma model; no inference retries."""
from datetime import datetime, timezone
import hashlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from readout import gate,metrics
from strict_proxy import Proxy

ROOT=Path(__file__).resolve().parent

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
    return h.hexdigest()

def main():
    assert os.environ['SELECTED_BENCHMARK_MODEL']=='google/gemma-4-31b'
    plan=json.loads((ROOT/'plan.json').read_text());stage=plan['stage']
    deadline=datetime.fromisoformat(plan['deadline_utc'].replace('Z','+00:00')).timestamp()
    assert time.time()+8*900<deadline,'Full panel cannot fit remaining wall time'
    roots=list(Path('/kaggle/input').glob('**/pool__tasks.jsonl'))
    assert len(roots)==1,'Expected exactly one explicitly attached training pool'
    data=roots[0].parent
    wanted={r['task'] for r in plan['rows']};tasks={}
    for line in roots[0].read_bytes().splitlines():
        match=re.search(rb'"instance_id"\s*:\s*"([^"\\]+)"',line)
        if match and match[1].decode() in wanted:
            iid=match[1].decode();row=next(r for r in plan['rows'] if r['task']==iid)
            assert hashlib.sha256(line).hexdigest()==row['task_row_sha256']
            task=json.loads(line);task['patch']='';tasks[iid]=task
    assert set(tasks)==wanted
    runtimes={}
    # Environment installation is complete for the entire roster before any model request.
    for row in plan['rows']:
        iid=row['task'];env=row['environment']
        snapshot=data/f'pool__snapshots-SLASH-{iid}.tgz'
        lock=data/f'pool__env-SLASH-{env}-SLASH-requirements.lock'
        assert sha(snapshot)==row['snapshot_sha256'] and sha(lock)==row['requirements_sha256']
        venv=Path('/tmp/body-panel-envs')/iid
        subprocess.run([sys.executable,'-m','venv','--system-site-packages',str(venv)],check=True,timeout=90)
        python=str(venv/'bin/python')
        with (ROOT/(iid+'-install.log')).open('w') as f:
            subprocess.run([python,'-m','pip','install','--retries','0','--disable-pip-version-check','--no-deps','-r',str(lock)],stdout=f,stderr=subprocess.STDOUT,check=True,timeout=500)
        sites=list(venv.glob('lib/python*/site-packages'));assert len(sites)==1
        (sites[0]/'_heldout_src_shim.py').write_bytes((ROOT/'workspace_source_shim.py').read_bytes())
        (sites[0]/'_zzz_heldout_src_shim.pth').write_text('import _heldout_src_shim\n')
        required=dict(re.findall(r'^([A-Za-z0-9_.-]+)==([^\s]+)',lock.read_text(),re.M))
        code='import importlib.metadata as m,json; names='+repr(list(required))+'; print(json.dumps({n:m.version(n) for n in names}))'
        check=subprocess.run([python,'-c',code],capture_output=True,text=True,check=True,timeout=60)
        actual=json.loads(check.stdout);assert actual==required,iid+' dependency mismatch'
        runtimes[iid]={'python':python,'packages':actual,'snapshot':str(snapshot)}
    (ROOT/'task-environment-receipt.json').write_text(json.dumps(runtimes,indent=2))
    assert time.time()+8*900<deadline,'Setup consumed full-panel reserve'
    upstream=os.environ['MODEL_PROXY_URL'].rstrip('/')+'/chat/completions';key=os.environ['MODEL_PROXY_API_KEY']
    worker_env={k:v for k,v in os.environ.items() if k not in ('MODEL_PROXY_API_KEY','MODEL_PROXY_URL','KAGGLE_API_TOKEN','KAGGLE_KEY')}
    rows=[];spent=0.
    for i,s in enumerate(plan['schedule']):
        iid,arm=s['task'],s['arm'];folder=ROOT/'runs'/f'{i+1}-{iid}-{arm}'
        folder.mkdir(parents=True,exist_ok=False)
        proxy=Proxy(upstream,key,'kaggle',folder/'transport',plan['spend_cap_usd']-spent,80,min(deadline,time.time()+700))
        spec={'task':tasks[iid],'arm':arm,'out':str(folder/'episode'),'base_url':proxy.start(),'tasks_path':str(roots[0]),
              'snapshot':runtimes[iid]['snapshot'],'bundle':str(ROOT/'bundles'/arm),'max_model_requests':80,
              'sandbox_root':f'/tmp/body-panel-{stage}/{i+1}'}
        p=folder/'spec.json';p.write_text(json.dumps(spec))
        with (folder/'console.log').open('w') as f:
            proc=subprocess.Popen([runtimes[iid]['python'],str(ROOT/'episode.py'),str(p)],env=worker_env,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
            try:proc.wait(timeout=min(900,max(1,deadline-time.time())))
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGTERM)
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
        proxy.close();spent+=proxy.gate.spent
        r=metrics(folder/'episode',folder/'transport') if (folder/'episode/result.json').exists() else {**s,'state':'PROCESS_ERROR','exit':proc.returncode}
        r['transport_failure']=proxy.gate.failed;rows.append(r)
        (folder/'metrics.json').write_text(json.dumps(r,indent=2))
        (ROOT/'progress.json').write_text(json.dumps({'rows':rows,'spent_usd':spent},indent=2))
        print('PANEL_PROGRESS '+json.dumps({k:r.get(k) for k in ['task','arm','state','physical_model_calls','output_tokens','first_edit_call','locator_before_edit']}),flush=True)
        if proxy.gate.failed or r['state'] not in ('PASS','FAIL'):break
    report={'rows':rows,'gate':gate(rows),'spent_usd':spent,'stage':stage}
    (ROOT/'panel-readout.json').write_text(json.dumps(report,indent=2))
    print('PANEL_READOUT '+json.dumps({'gate':report['gate'],'spent_usd':spent}),flush=True)

if __name__=='__main__':main()
