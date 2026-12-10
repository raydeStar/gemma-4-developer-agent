"""Close the initial CPU environment screen without changing any prior receipt."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil

import docker

ROOT=Path(__file__).resolve().parents[2]
ROSTER=ROOT/'eval/lora/recovery-review-20261012/prospective-roster'


def main():
    hashes={}
    def sha(path):
        path=Path(path)
        if str(path) not in hashes:hashes[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
        return hashes[str(path)]
    batch_path=ROSTER/'remaining-environment-batch-20261012-r2/result.json'
    batch=json.loads(batch_path.read_text())
    if batch['state']!='BATCH_FINISHED' or batch['remaining_owned_containers']:
        raise ValueError('Batch is not closed')
    snapshot_path=ROOT/'eval/lora/recovery-review-20261012/collection-environment-checkpoint-20261012T222106.json'
    snapshot=json.loads(snapshot_path.read_text())
    if snapshot['batch_process_live_observed']:raise ValueError('Worker was still live at checkpoint')
    prepared=json.loads((batch_path.parent/'prepared.json').read_text())
    plans=list(ROSTER.glob('initial-controls-v2/*/plan.json'))+[ROSTER/'initial-controls-frictionless1047-r1/plan.json',
        ROSTER/'remaining-environment-batch-20261012/plan.json',ROSTER/'remaining-environment-batch-20261012-r2/plan.json']
    binding_count=0
    for path in plans:
        plan=json.loads(path.read_text())
        for name,expected in plan['source_hashes'].items():
            if sha(ROOT/name)!=expected:raise ValueError('Frozen source binding changed')
            binding_count+=1
    for row in prepared['rows']:
        if row['exit_code']==0 and sha(ROSTER/'initial-controls-v2'/row['instance_id']/'plan.json')!=row['plan_sha256']:
            raise ValueError('Prepared task plan changed')
    rows=snapshot['rows'];passed=[r for r in rows if r['initial_controls_passed']]
    containers=set();test_invocations=0;terminal=[]
    for row in rows:
        if 'terminal_receipt' not in row:continue
        path=ROOT/row['terminal_receipt'];receipt=json.loads(path.read_text());terminal.append(path)
        for arm in receipt.get('rows',[]):
            if arm.get('container_id'):containers.add(arm['container_id'])
            test_invocations+=int('process_exit_code' in arm)
    client=docker.from_env()
    try:
        remaining=client.containers.list(all=True,filters={'label':['gemma.recovery.owner=gemma-recovery-control-v2-20261012']})
        if remaining:raise ValueError('Owned containers remain')
    finally:client.close()
    evidence=[snapshot_path,batch_path,ROSTER/'patch-framing-audit-20261012-r2/result.json',
        ROSTER/'opaque-diagnostics-20261012.json',ROSTER/'source-environment-docs/patch-application-audit-20261012.json',
        ROOT/'eval/lora/recovery-review-20261012/git-patch-path-probe-20261012.json',Path(__file__),*terminal]
    result={'at_utc':datetime.now(timezone.utc).isoformat(),'state':'INITIAL_CPU_ENVIRONMENT_SCREEN_CLOSED_NOT_COLLECTION_READY',
        'previous_goal_turn':'PROGRESS: metadata identity correction and frozen preflight failure preserved.',
        'scheduled_roster_tasks':16,'initial_controls_passed':len(passed),
        'passing_repositories':sorted({r['repository'] for r in passed}),
        'passing_task_ids':[r['instance_id'] for r in passed],
        'task_test_invocations':test_invocations,'containers_created_and_removed':len(containers),
        'distinct_tasks_with_test_invocations':sum(any('expected' in a for a in r.get('arms',[])) for r in rows),
        'remaining_owned_containers':[],'batch_session_id':79742,'batch_worker_exited':True,
        'batch_scheduled_slots':batch['scheduled_tasks'],'batch_started_workers':batch['started_tasks'],
        'batch_preparation_failures':batch['preparation_failed_slots'],'batch_unstarted':batch['unstarted'],
        'source_bindings_verified':binding_count,'frozen_plans_verified':len(plans),
        'repeat_stability_verified':False,'training_release':False,'campaign_launchable':False,
        'limitations':{'missing_image_tasks':3,'reference_syntax_rejections':3,'unsupported_patch_header_tasks':2,
            'unclassified_repeated_phase_tasks':2,'original_image_preflight_code_errors':1,
            'categories_overlap':'schedule_pr64 has both missing image and malformed reference patch.'},
        'cpu_validation':{'unit_tests_passed_this_turn':14,'upstream_partial_patch_probe':1,'synthetic_git_path_probes':3,
            'first_patch_audit':'32 exit129 tool-usage errors from unsupported --allow-empty; preserved and corrected in r2, not patch failures.',
            'batch_preparation':'First stopped at unsupported patch header; seven prepared plans reused unchanged, failed slot retained, final untouched slot attempted once and failed the same format admission.'},
        'free_c_drive_bytes':shutil.disk_usage('/mnt/c').free,'inference_calls':0,'gpu_calls':0,'paid_calls':0,
        'owner_gpu_hold':'Active. No local model job or automatic GPU restart authorized.',
        'next':['Implement and synthetically verify Git path handling and pytest subtest/report provenance without changing frozen attempts.',
                'Bind full container environment capture/restore rather than only repository files.',
                'Prepare exact CPU remediation plans for failed/unavailable environments; no automatic retries or roster replacements.',
                'Resolve collection engine, teacher/provider and hard cost bounds before generation or training.'],
        'evidence_sha256':{str(path.relative_to(ROOT)):sha(path) for path in evidence}}
    target=ROOT/'eval/lora/recovery-review-20261012/collection-environment-closeout-20261012.json'
    with target.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps({k:result[k] for k in ('state','scheduled_roster_tasks','initial_controls_passed','passing_repositories',
        'task_test_invocations','containers_created_and_removed','distinct_tasks_with_test_invocations','source_bindings_verified','free_c_drive_bytes')}))


if __name__=='__main__':main()
