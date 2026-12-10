"""One authorized missing condition, using the unchanged frozen episode implementation."""
import os
import time
from common import OUT, ROOT, load, save, sha, members
from diagnostic import Counter, run_one


def main():
    continuation=load(OUT/'continuation.json')
    plan=load(OUT/'plan.json')
    runtime=load(OUT/'local-runtime.json')
    assert continuation['schedule']==['retained']
    assert load(OUT/'startup-preflight.json')['ready']
    assert time.time()+600<runtime['stop_at_epoch'],'A whole episode must fit before release'
    for rel,digest in load(OUT/'code-freeze.json').items():
        assert sha(ROOT/rel)==digest,rel
    assert members(ROOT/plan['bundle'])==plan['bundle_members']
    assert members(ROOT/'submissions/v2-locator-activation-20261022')==plan['parked_candidate_members']
    assert members(OUT/'fixture')==plan['fixture_members']
    upstream=os.environ.pop('BODY_AGENT_LOCAL_URL')+'/chat/completions'
    key=os.environ.pop('BODY_AGENT_LOCAL_KEY')
    row=run_one('retained',OUT/'local/retained',upstream,key,runtime['stop_at_epoch']-30,Counter())
    save(OUT/'retained-readout.json',{'rows':[row],'scheduled':1,'attempted':1,'retries':0,'full_panel_parked':True})
    print({k:row.get(k) for k in ['arm','state','compaction_requests','physical_model_calls','first_edit_call','recovery_pass']},flush=True)


if __name__=='__main__': main()
