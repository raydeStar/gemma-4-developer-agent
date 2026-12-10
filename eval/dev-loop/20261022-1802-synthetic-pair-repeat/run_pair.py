"""Run both predeclared conditions once, keeping known cap errors distinct from grades."""
import json
import os
import subprocess
import time
import urllib.request
from common import OUT, ROOT, load, save, sha, members
from diagnostic import Counter, run_one


def can_continue(row, transports):
    actual=[r for r in transports if r.get('attempts')]
    if not actual or len(actual)>12:
        return False
    if any(r.get('status')!=200 or not isinstance(r.get('response',{}).get('usage',{}).get('completion_tokens'),int) for r in actual):
        return False
    errors=[r for r in transports if r.get('status')!=200]
    if not errors:
        return row.get('state') in ('PASS','FAIL')
    return (row.get('state')=='AGENT_INFRASTRUCTURE_ERROR' and len(actual)==12 and len(errors)==1
            and errors[0].get('attempts')==0 and errors[0].get('error')=='Physical request cap reached')


def ready_between_arms(upstream, key, arm, deadline):
    assert time.time()+630<deadline,'Whole condition plus release reserve must fit'
    tasks=subprocess.check_output(['/mnt/c/Windows/System32/tasklist.exe','/FI','IMAGENAME eq UnrealEditor.exe','/FO','CSV','/NH'],text=True)
    assert 'UnrealEditor.exe' not in tasks,'Unreal resumed; preserve its work and stop before this arm'
    url=upstream.rsplit('/v1/chat/completions',1)[0]+'/health'
    req=urllib.request.Request(url,headers={'Authorization':'Bearer '+key})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req,timeout=3) as response:
        assert json.load(response).get('status')=='ok'
    save(OUT/f'{arm}-admission.json',{'at':time.time(),'unreal_active':False,'server_healthy':True,'remaining_seconds':deadline-time.time()})


def main():
    continuation=load(OUT/'continuation.json')
    plan=load(OUT/'plan.json')
    runtime=load(OUT/'local-runtime.json')
    assert continuation['schedule']==['compacted','retained']
    assert load(OUT/'startup-preflight.json')['ready']
    upstream=os.environ.pop('BODY_AGENT_LOCAL_URL')+'/chat/completions'
    key=os.environ.pop('BODY_AGENT_LOCAL_KEY')
    counter=Counter()
    rows=[]
    stopped=None
    for arm in continuation['schedule']:
        try:
            for rel,digest in load(OUT/'code-freeze.json').items(): assert sha(ROOT/rel)==digest,rel
            assert members(ROOT/plan['bundle'])==plan['bundle_members']
            assert members(ROOT/'submissions/v2-locator-activation-20261022')==plan['parked_candidate_members']
            assert members(OUT/'fixture')==plan['fixture_members']
            ready_between_arms(upstream,key,arm,runtime['stop_at_epoch'])
        except Exception as exc:
            stopped={'before_arm':arm,'type':type(exc).__name__,'reason':str(exc)}
            break
        row=run_one(arm,OUT/'local'/arm,upstream,key,runtime['stop_at_epoch']-30,counter)
        rows.append(row)
        save(OUT/f'{arm}-completed.json',{'row':row,'at':time.time()})
        print(json.dumps({k:row.get(k) for k in ['arm','state','physical_model_calls','compaction_requests','first_edit_call','recovery_pass']}),flush=True)
        if arm!=continuation['schedule'][-1]:
            transports=[json.loads(line) for line in (OUT/'local'/arm/'transport/calls.jsonl').read_text().splitlines()]
            if not can_continue(row,transports):
                stopped={'after_arm':arm,'reason':'Shared readiness or accounting gate failed; preserve scheduled missing arm'}
                break
    save(OUT/'pair-readout.json',{'rows':rows,'scheduled':2,'attempted':len(rows),'retries':0,'stop':stopped,'complete':len(rows)==2,'full_panel_parked':True})


if __name__=='__main__': main()
