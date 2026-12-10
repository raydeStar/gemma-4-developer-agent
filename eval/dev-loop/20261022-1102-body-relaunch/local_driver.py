"""Authorized local fallback: synthetic readiness, screen, conditional exact repeat."""
from datetime import datetime, timezone
import hashlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from freeze import build
from local_stage import task_data,launch
from prepare import OUT,ROOT,BASE,CAND,members,sha
from readout import SCHEDULE,gate,metrics,stable
from strict_proxy import Proxy

def save(p,obj):
    with Path(p).open('x') as f:json.dump(obj,f,indent=2)

def one(folder,task,arm,python,snapshot,bundle,upstream,key,requests,deadline):
    # launch() owns the episode folder; transport has its own sibling directory.
    transport=folder.parent/(folder.name+'-transport')
    proxy=Proxy(upstream,key,'local',transport,0,requests,min(deadline,time.time()+700))
    spec={'task':task,'arm':arm,'out':str(folder/'episode'),'base_url':proxy.start(),'tasks_path':str(ROOT/'eval/lora-rft-20261016/pool/tasks.jsonl'),
          'snapshot':str(snapshot),'bundle':str(bundle),'max_model_requests':requests,'sandbox_root':'/tmp/body-agent-relaunch-20261022/'+folder.parent.name+'/'+folder.name}
    try:
        exitcode=launch(spec,python,folder,deadline)
    finally:proxy.close()
    result_path=folder/'episode/result.json'
    if result_path.exists():r=metrics(folder/'episode',transport)
    else:r={'task':task['instance_id'],'arm':arm,'state':'PROCESS_ERROR','exit':exitcode,'transport_errors':len(proxy.rows)}
    r['transport_failure']=proxy.gate.failed
    save(folder/'metrics.json',r)
    print(json.dumps({k:r.get(k) for k in ['task','arm','state','physical_model_calls','output_tokens','first_edit_call','locator_before_edit']}),flush=True)
    return r

def main():
    upstream=os.environ.pop('BODY_AGENT_LOCAL_URL')+'/chat/completions'
    key=os.environ.pop('BODY_AGENT_LOCAL_KEY')
    runtime=json.loads((OUT/'local-runtime.json').read_text())
    runtime['serving_observation']=json.loads((OUT/'local-serving-observation.json').read_text())
    local_deadline=runtime['stop_at_epoch']-60
    authorization=json.loads((OUT/'authorization.json').read_text())
    prior=ROOT/authorization['prior_path']
    smoke=json.loads((prior/'local-smoke/readout.json').read_text())
    assert smoke['ready'] and len(smoke['rows'])==2
    assert all(r['state']=='PASS' and not r['transport_errors'] and not r['protocol_errors'] for r in smoke['rows'])
    original=json.loads((prior/'local-runtime.json').read_text())
    assert runtime['files']==original['files'] and runtime['command']==original['command']
    before=json.loads((prior/'local-serving-observation.json').read_text())
    assert runtime['serving_observation']['props']['default_generation_settings']==before['props']['default_generation_settings'],'Serving defaults changed'
    save(OUT/'reused-smoke.json',{'source':str(prior/'local-smoke/readout.json'),'sha256':sha(prior/'local-smoke/readout.json'),'new_smoke_calls':0,'locator_adoption_proven':False})
    plan=build('local',runtime)
    # Existing dependency locks must match before the first real task is dispatched.
    identities={}
    for row in plan['rows']:
        lock=ROOT/'eval/lora-rft-20261016/pool/env'/row['environment']/'requirements.lock'
        required=dict(re.findall(r'^([A-Za-z0-9_.-]+)==([^\s]+)',lock.read_text(),re.M))
        code='import importlib.metadata as m,json; names='+repr(list(required))+'; print(json.dumps({n:m.version(n) for n in names}))'
        p=subprocess.run([row['python'],'-c',code],capture_output=True,text=True,check=True,timeout=60)
        actual=json.loads(p.stdout);assert actual==required,'Per-task dependency mismatch: '+row['task']
        identities[row['task']]=actual
    plan['dependency_identities']=identities
    plan['execution_driver']={n:sha(OUT/n) for n in ['local_driver.py','local_stage.py','local_launch.py','panel_preflight.py','freeze.py']}
    plan['relaunch_authorization_sha256']=sha(OUT/'authorization.json')
    save(OUT/'local-plan.json',plan)
    all_rows={}
    for stage,stage_deadline in [('screen',datetime(2026,10,22,21,0,tzinfo=timezone.utc).timestamp()),('repeat',datetime(2026,10,23,0,0,tzinfo=timezone.utc).timestamp())]:
        if stage=='repeat' and not gate(all_rows['screen'])['pass']:break
        dest=OUT/('local-'+stage);dest.mkdir(exist_ok=False)
        deadline=min(stage_deadline,local_deadline)
        results=[]
        if time.time()+8*900>deadline:
            save(dest/'readout.json',{'rows':[],'gate':gate([]),'reason':'Insufficient full-panel time reserve'});break
        for i,(iid,arm) in enumerate(SCHEDULE):
            for name,digest in plan['code'].items():assert sha(OUT/name)==digest
            assert members(BASE)==plan['baseline'] and members(CAND)==plan['candidate']
            row=next(r for r in plan['rows'] if r['task']==iid)
            task,digest=task_data(iid);assert digest==row['task_row_sha256']
            folder=dest/(str(i+1)+'-'+iid+'-'+arm)
            result=one(folder,task,arm,row['python'],ROOT/'eval/lora-rft-20261016/pool/snapshots'/f'{iid}.tgz',CAND if arm=='candidate' else BASE,upstream,key,80,deadline)
            results.append(result)
            (dest/'progress.json').write_text(json.dumps({'rows':results},indent=2))
            if result['state'] not in ('PASS','FAIL') or result.get('transport_failure'):break
        all_rows[stage]=results
        report={'rows':results,'gate':gate(results)};save(dest/'readout.json',report)
        print(json.dumps({'stage':stage,'gate':report['gate']}),flush=True)
    if 'repeat' in all_rows:
        decision=stable(all_rows['screen'],all_rows['repeat'])
    elif 'screen' in all_rows:
        decision={'screen':gate(all_rows['screen']),'earns_runtime_confirmation':False}
    else:decision={'decision':'INCONCLUSIVE','reason':'Deadline admission failed','earns_runtime_confirmation':False}
    save(OUT/'local-decision.json',decision)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        if not (OUT/'local-decision.json').exists():
            save(OUT/'local-decision.json',{'decision':'INCONCLUSIVE','reason':'Driver infrastructure failure','error_type':type(exc).__name__,'error':str(exc)[:500],'earns_runtime_confirmation':False,'automatic_relaunch':False})
        raise
