"""Prepare one explicit official experiment exception; read-only remote calls."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import zipfile

import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREP=ROOT/'scratch/challenger-prep-20261007T1848'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, data):
    with (HERE/name).open('x',encoding='utf-8') as stream:
        json.dump(data,stream,indent=2)
        stream.write('\n')


def main():
    identity=json.loads((PREP/'candidate-identity.json').read_bytes())
    archive=PREP/'reproducer-fidelity-v1/submission.zip'
    assert sha(archive)==identity['archive_sha256']
    with zipfile.ZipFile(archive) as z:
        assert sorted(z.namelist())==['agent.yaml','eval_config.yaml']
        assert z.testzip() is None
        member_map={n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()}
        assert member_map==identity['member_sha256']
        agent=yaml.safe_load(z.read('agent.yaml'))
    base=PREP/'../local-lane-20261007T1801/B00/agent.yaml'
    baseline=yaml.safe_load(base.read_bytes())
    assert [k for k in set(agent)|set(baseline) if agent.get(k)!=baseline.get(k)]==['instruction']
    # Actual retained V25 source declares instruction:str and a1M character limit.
    assert isinstance(agent['instruction'],str) and len(agent['instruction'])<1_000_000
    assert len(agent['tools'])==6
    api=KaggleApi()
    api.authenticate()
    remote={'checked_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'mutations':0}
    q=api.quota_view().gpu_quota
    remote['gpu_quota_seconds']={k:getattr(q,k).total_seconds() for k in ('time_used','time_reserved','total_time_allowed')}
    remote['submission_allowance']=api.competition_get_submission_limits('gemma-4-developer-agent').num_allowed_now
    rows=api.competition_submissions('gemma-4-developer-agent') or []
    remote['replicate']=[{k:str(getattr(r,k,'')) for k in ('ref','status','public_score','error_description')} for r in rows if str(r.ref)=='56895341']
    remote['nonterminal_submission_count']=sum(str(r.status) not in ('SubmissionStatus.COMPLETE','SubmissionStatus.ERROR','SubmissionStatus.CANCELLED') for r in rows)
    write('fresh-account.json',remote)
    decision={
        'schema_version':1,'experiment_id':'reproducer-fidelity-v1-official-exploratory-once',
        'status':'PREPARED_AWAITING_EXPLICIT_EXCEPTION_AND_UPLOAD_APPROVAL',
        'destination':'gemma-4-developer-agent','candidate':identity['candidate'],
        'archive':{'path':archive.relative_to(ROOT).as_posix(),'sha256':sha(archive)},
        'member_sha256':member_map,'maximum_submission_attempts':1,'automatic_retries':0,
        'baseline':{'submission_ref':'56596078','saved_public_score':'0.12','archive_sha256':identity['baseline_archive_sha256'],
            'comparison_scope':'Historical control score; not a contemporaneous paired estimate'},
        'hypothesis':'Preserving the issue-relevant triggering input and asserting expected behavior reduces misleading successful reproductions and produces more correct completed repairs.',
        'changed_fields':['agent.yaml:instruction'],'instruction_added':identity['instruction_added'],
        'evaluation_limits_unchanged':identity['evaluation'],
        'evidence':['Exposed local Rich4006 reproducer reachability/input drift and false success diagnostics, documented before this candidate was frozen',
            'Same model,six tools,sampling and generation settings as scored B00; exact config-only archive identities verified'],
        'disconfirming_evidence':['Grounded was faster in the original local screen but scored lower hosted',
            'Some prior repairs passed with saturated budgets; more verification can regress late fixes',
            'One prior formal suite pass accompanied a failed repair; assertions alone do not establish a sufficient acceptance contract'],
        'missing_normal_gates':['No candidate repair screen or exact repeat','No disjoint validation/confirmation',
            'No candidate-level target-model benefit or mechanism evidence','No full V25 compilation receipt: Windows CPU venv lacks ADK,GenAI,Swegemma,Pydantic; no installation/alternate runtime attempted',
            'No verified execution/setup/task-count headroom'],
        'cpu_validation_scope':'ZIP integrity/root members, exact hashes, one changed YAML field, six tools and unchanged evaluation; source instruction type/character bound. This is not full compilation or repair validation.',
        'normal_upload_qualified':False,'exploratory_exception_required':True,
        'policy_reference':{'path':'PROMOTION_POLICY.md','sha256':sha(ROOT/'PROMOTION_POLICY.md'),
            'section':'Exploratory exceptions'},
        'local_screen_reference':{'path':(PREP/'paired-screen-manifest.json').relative_to(ROOT).as_posix(),
            'sha256':sha(PREP/'paired-screen-manifest.json'),'status':'FROZEN_NOT_RUN_NOT_READY_TO_TEST'},
        'smallest_learning_question':'Does this exact one-factor archive receive a complete public score above the saved B00 0.12 on the official runtime?',
        'why_not_blocked_on_probe':'The selected instruction hypothesis does not require thinking/throughput measurements. A private notebook image is not supplied in this two-YAML competition archive. Organizer scoring owns its runtime; hosted runtime identity is not independently certified here.',
        'resource_scope':{'submission_slots':1,'hosted_scoring_budget_ceiling_minutes':720,
            'ceiling_provenance':'User-stated12-hour competition budget; no participant override requested',
            'expected_execution_minutes':'UNKNOWN','setup_minutes':'UNKNOWN','hidden_task_count':'UNKNOWN',
            'participant_notebook_quota_cost':'UNKNOWN; do not equate official scoring time with L4 notebook quota',
            'new_private_notebook_sessions':0,'new_local_GPU_sessions':0},
        'outcome_rule':{'COMPLETE_above_0_12':'Evidence of a public score improvement only. Request further review; retain B00/final selection until explicitly authorized. No variance/mechanism/private-set claim.',
            'COMPLETE_at_or_below_0_12':'Reject advancement for this exact candidate; no automatic edits or resubmission.',
            'ERROR_or_unscored':'Infrastructure/unknown outcome, not a repair loss; preserve metadata and stop. No automatic resubmission.',
            'PENDING_or_RUNNING':'Read-only follow-up of the exact returned submission ref until terminal; never upload again merely because polling times out.'},
        'approval_scope':'Approve one exploratory exception covering all listed missing normal gates and one upload of the exact archive. PROBE retry, local GPU, graders, extra submissions and promotion are excluded.',
        'user_approval_received':False,'submissions_executed':0}
    write('decision.json',decision)
    print(json.dumps({'decision_sha256':sha(HERE/'decision.json'),'archive_sha256':sha(archive),
        'status':decision['status'],'submission_allowance':remote['submission_allowance'],
        'quota_used_minutes':remote['gpu_quota_seconds']['time_used']/60,'GPU_launches':0,'uploads':0},indent=2))


if __name__=='__main__':
    main()
