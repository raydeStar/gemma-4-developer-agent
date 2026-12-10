"""Freeze five concrete CPU remediation plans; this script never executes them."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
ROSTER=ROOT/'eval/lora/recovery-review-20261012/prospective-roster'
OUT=ROSTER/'environment-remediation-v3-20261012'
RUNNER=Path(__file__).with_name('collection_environment_control_v3.py')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    tasks=['frictionlessdata_frictionless-py_pr1047','more-itertools_more-itertools_pr1095',
           'more-itertools_more-itertools_pr503','dbt-labs_dbt-common_pr314','dbt-labs_dbt-common_pr323']
    prior={iid:{} for iid in tasks}
    for marker in ROSTER.glob('**/execution-start.json'):
        plan=json.loads((marker.parent/'plan.json').read_text());iid=plan.get('instance_id')
        if iid in prior:prior[iid][str(marker.relative_to(ROOT))]=sha(marker)
    if [len(prior[iid]) for iid in tasks]!=[1,1,1,0,0]:
        raise ValueError('Prior attempt state differs from intended remediation')
    OUT.mkdir(exist_ok=False)
    bindings=[RUNNER,Path(__file__),Path(__file__).with_name('collection_patch_paths.py'),
              Path(__file__).with_name('recovery_verification_v2.py'),Path(__file__).with_name('collection_image_identity.py'),
              ROSTER/'roster.json',ROSTER/'input-staging/result.json',ROSTER/'path-filter-v3-20261012/result.json',
              ROOT/'eval/lora/recovery-review-20261012/collection-environment-closeout-20261012.json']
    plan={'at_utc':datetime.now(timezone.utc).isoformat(),'state':'PROPOSED_AWAITING_EXPLICIT_OWNER_CPU_REMEDIATION_APPROVAL',
        'task_ids':tasks,'prior_execution_markers':prior,'source_hashes':{str(p.relative_to(ROOT)):sha(p) for p in bindings},
        'purpose':'One separately authorized environment verification attempt per listed task after identified tooling corrections. No agent inference, candidate selection or training.',
        'corrections':['Verified Docker manifest/config identity binding for frictionless1047.',
                       'Record explicit report classes/subtest contexts for both more-itertools tasks.',
                       'Use Git-parsed paths in both directions for dbt patch filtering.'],
        'unchanged':['Original task IDs, source bytes, image digests, base commits, test identities, setup scripts and 300-second test cap.',
                     'All earlier failed and incomplete attempts remain in the original sixteen-task denominator.'],
        'cpu_cores_per_container':1,'memory_bytes_per_container':4294967296,'max_concurrent_containers':1,
        'max_new_task_containers':10,'max_test_invocations':10,'test_timeout_seconds':300,
        'gpu_devices':0,'model_calls':0,'paid_calls':0,'training':False,'network_inside_containers':'none',
        'automatic_retries':False,'cohort_replacements':False,
        'time_estimate':'Approximately 10-20 minutes including remaining image downloads; an estimate, not a promised wall-time cap.',
        'approval_reason':'AGENTS.md says: No automatic retries. These are explicit revisits of prior infrastructure/preparation failures.',
        'owner_gpu_hold':'Unchanged; no local GPU access.',
        'execution_condition':'Execution CLI requires a separate owner-authorization.json matching this proposal hash and exact task list, written only after the owner explicitly approves.'}
    with (OUT/'proposal.json').open('x') as stream:json.dump(plan,stream,indent=2);stream.write('\n')
    rows=[]
    for iid in tasks:
        with (OUT/(iid+'.prepare.log')).open('xb') as log:
            result=subprocess.run([sys.executable,'-u',str(RUNNER),'prepare',iid],stdout=log,stderr=subprocess.STDOUT,timeout=60)
        row={'instance_id':iid,'prepare_exit_code':result.returncode};rows.append(row)
        if result.returncode:raise SystemExit('Remediation preparation failed; inspect log; no execution authorized')
        child=ROSTER/'initial-controls-v3'/iid/'plan.json';row['plan_sha256']=sha(child)
    ready={'state':'FIVE_CPU_REMEDIATION_PLANS_PREPARED_NOT_AUTHORIZED','proposal_sha256':sha(OUT/'proposal.json'),
           'rows':rows,'task_execution_count':0,'owner_authorization_exists':(OUT/'owner-authorization.json').exists()}
    with (OUT/'prepared.json').open('x') as stream:json.dump(ready,stream,indent=2);stream.write('\n')
    print(json.dumps({'state':ready['state'],'proposal_sha256':ready['proposal_sha256'],'prepared_tasks':len(rows),
                      'owner_authorization_exists':ready['owner_authorization_exists']}))


if __name__=='__main__':main()
