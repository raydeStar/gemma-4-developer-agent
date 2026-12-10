"""Freeze a metadata-only prospective development screen. No task content/run."""
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def main():
    candidate=json.loads((HERE/'candidate-identity.json').read_bytes())
    source=ROOT/'benchmarks/dev-v2.json'
    data=json.loads(source.read_bytes())
    policy=json.loads((ROOT/'experiments/process-v1/policy.json').read_bytes())
    selected=[]
    for task_id in ('rich_4006','fastapi_14786'):
        row=next(r for r in data['tasks'] if r['task_id']==task_id)
        assert task_id not in policy['excluded_task_ids']
        assert row['independent_verifier_qualified'] is True
        selected.append({k:row[k] for k in ('task_id','repository','independent_verifier_qualified','negative_control_kind','verifier_control_receipt','sandbox_profile')})
        selected[-1].update(exposure='PREVIOUSLY_CONSUMED; DEVELOPMENT ONLY',
            design_role='Design task with reproducer drift' if task_id=='rich_4006' else 'Exposed baseline-solved regression control',
            fresh_validation=False)
    metadata_sources=['benchmarks/dev-v2.json','experiments/process-v1/policy.json',
        'experiments/b00-localization-audit/manifest.json','experiments/correction-opportunity-2026-10-03/manifest.json',
        'experiments/correction-opportunity-2026-10-03/REPORT.md',
        'scratch/local-lane-20261007T1801/original-screen-summary-r2.json']
    result={
        'id':'reproducer-fidelity-v1-first-paired-development-screen','status':'FROZEN_NOT_RUN_NOT_READY_TO_TEST',
        'candidate':candidate,'tasks':selected,'task_count':2,'repository_count':2,
        'hypothesis':'Holding B00 settings fixed, faithful triggering inputs plus explicit expected-behavior assertions reduce misleading successful reproductions and improve completed repairs on the design failure without losing the baseline-solved control.',
        'not_a_hosted_loss_explanation':True,
        'first_pass_schedule':[
            {'task_id':'rich_4006','arm':'B00','seed':17},
            {'task_id':'rich_4006','arm':'reproducer-fidelity-v1','seed':17},
            {'task_id':'fastapi_14786','arm':'reproducer-fidelity-v1','seed':17},
            {'task_id':'fastapi_14786','arm':'B00','seed':17}],
        'both_arms':{'evaluation':candidate['evaluation'],'tool_schema':'Exact B00 six tools',
            'model_and_sampling':'Exact B00 agent member except instruction','environment':'Same pinned runtime and evaluator for both arms; receipt required before launch',
            'prompts':'Same archived public task prompt/snapshot per pair; preserve prompt hashes without copying content'},
        'outcomes':['resolved-task win/loss/tie','regression','setup/infrastructure error','malformed-call budget cost','termination reason','physical model requests','completion tokens','thinking/answer tokens UNKNOWN unless reliable accounting','solve wall seconds','startup and verification wall seconds'],
        'first_pass_gate':'At least one resolved-task win, zero losses, complete gradeable pairs, no protocol/context errors; on jointly solved pairs wall/calls/tokens each <=1.25x baseline. Cleaner calls alone cannot pass.',
        'next_stage':'If the entire first pass clears, request an exact full-panel repeat with unchanged tasks/seeds/bytes/order. No automatic repeat. Normal upload additionally requires disjoint six-task validation and confirmation under current policy.',
        'rejection':'A paired loss rejects this candidate. No improvement stops expansion. Infrastructure errors leave the scheduled panel incomplete; preserve them, do not count them as repair failures or retry automatically.',
        'hard_first_pass_cap_seconds':2700,'estimated_max_solve_seconds':4*4*60,
        'startup_planning_allowance_seconds':1200,'verification_planning_allowance_seconds':540,
        'cost_estimate_status':'PLANNING CAPS ONLY; hosted throughput and verification duration unmeasured',
        'four_GPU_physical_arithmetic_minutes_at_cap':180,
        'provider_quota_minutes_at_cap':'UNKNOWN; if Kaggle charges L4x4 at2x wall,90 projected; actual receipt required',
        'blockers':['No compute authorization for this candidate screen',
            'Existing Tier1 v6 batch entrypoint schedules broad qualification; it does not safely express only these four attempts. Do not invoke it for this screen.',
            'Current runtime/evaluator freeze and opaque holdout/exclusion reconciliation for this new screen are absent'],
        'smallest_alternative':'After setup-path verification, propose one explicitly authorized exploratory official score test of the exact frozen archive instead of building another broad local qualification campaign. It bypasses missing normal qualification only through a separately named user-approved exception; never promotion.',
        'metadata_sources':[{'path':p,'sha256':hashlib.sha256((ROOT/p).read_bytes()).hexdigest()} for p in metadata_sources],
        'protected_task_content_read':False,'inference':False,'graders':False,'submission':False}
    with (HERE/'paired-screen-manifest.json').open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2)
        f.write('\n')
    print(json.dumps({'status':result['status'],'scheduled_attempts':4,'repair_benefit':'UNMEASURED','task_content_read':False}))


if __name__=='__main__':
    main()
