"""One owner-approved exploratory official upload; no model or notebook launch."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import zipfile

from kaggle.api.kaggle_api_extended import KaggleApi

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ARCHIVE_SHA='50a4eacfaf871c387dce317b13510cb41757d1d6e209be618ab384b97208c417'
DECISION_SHA='19b96a03e799a21e60deb31c822bf14f19f23fd78400a0934f99735881b88aea'
COMPETITION='gemma-4-developer-agent'
MESSAGE='exploratory reproducer-fidelity-v1 | archive '+ARCHIVE_SHA
TERMINAL=('SubmissionStatus.COMPLETE','SubmissionStatus.ERROR','SubmissionStatus.CANCELLED')


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name,value):
    with (HERE/name).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,indent=2)
        stream.write('\n')


def fields(row):
    return {k:str(getattr(row,k,'')) for k in ('ref','status','public_score','private_score','error_description','description','date')}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--authorize-archive',required=True)
    p.add_argument('--approve-exception',required=True)
    a=p.parse_args()
    assert a.authorize_archive==ARCHIVE_SHA and a.approve_exception==DECISION_SHA, 'Exact owner-approved identities required.'
    assert not (HERE/'upload-attempt.json').exists() and not (HERE/'upload-receipt.json').exists(), 'Existing intent: reconcile, never retry.'
    decision_path=HERE/'decision.json'
    assert sha(decision_path)==DECISION_SHA, 'Decision changed after owner approval.'
    decision=json.loads(decision_path.read_bytes())
    archive=ROOT/decision['archive']['path']
    assert sha(archive)==ARCHIVE_SHA
    with zipfile.ZipFile(archive) as z:
        assert sorted(z.namelist())==['agent.yaml','eval_config.yaml'] and z.testzip() is None
        assert {n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()}==decision['member_sha256']
    assert decision['maximum_submission_attempts']==1 and decision['automatic_retries']==0
    write('owner-approval.json',{'utc':now(),'human_reply':'approved',
        'authorization_context':'Direct human reply to the explicit one-off official exploratory upload question in this chat',
        'archive_sha256':ARCHIVE_SHA,'decision_sha256':DECISION_SHA,
        'accepted_missing_normal_gates':decision['missing_normal_gates'],
        'scope':decision['approval_scope'],'promotion_authorized':False,'probe_retry_authorized':False})
    api=KaggleApi()
    api.authenticate()
    rows=api.competition_submissions(COMPETITION) or []
    assert all(str(r.status) in TERMINAL for r in rows), 'Nonterminal/unknown submission blocks another upload.'
    assert not any(ARCHIVE_SHA in str(r.description) for r in rows), 'Archive already has a submission record; no duplicate.'
    limits=api.competition_get_submission_limits(COMPETITION)
    assert limits.num_allowed_now>=1, 'Submission allowance exhausted.'
    q=api.quota_view().gpu_quota
    quota={k:getattr(q,k).total_seconds() for k in ('time_used','time_reserved','total_time_allowed')}
    assert sha(archive)==ARCHIVE_SHA and sha(decision_path)==DECISION_SHA
    write('upload-attempt.json',{'utc':now(),'operation':'ONE_COMPETITION_SUBMIT',
        'competition':COMPETITION,'message':MESSAGE,'archive_sha256':ARCHIVE_SHA,
        'decision_sha256':DECISION_SHA,'submission_allowance_before':limits.num_allowed_now,
        'provider_notebook_quota_before_seconds':quota,'maximum_attempts':1,
        'new_notebook_sessions':0,'new_local_gpu_sessions':0,'full_compilation':'NOT_RUN_DISCLOSED_IN_APPROVED_EXCEPTION'})
    receipt={'utc_started':now(),'archive_sha256':ARCHIVE_SHA,'message':MESSAGE,
        'competition':COMPETITION,'competition_submit_calls':1,'automatic_retries':0,
        'accepted_upload_confirmed':False,'hosted_score_confirmed':False,'promotion':False}
    try:
        response=api.competition_submit(str(archive),MESSAGE,COMPETITION,quiet=True)
        receipt['response']={k:str(getattr(response,k,'')) for k in ('ref','message')}
    except Exception as error:
        receipt['exception_type']=type(error).__name__
        receipt['outcome']='ERROR_OR_UNKNOWN; preserve and reconcile read-only, never upload again'
    try:
        matches=[fields(r) for r in api.competition_submissions(COMPETITION) or [] if str(r.description)==MESSAGE]
        receipt['matches']=matches
        receipt['accepted_upload_confirmed']=len(matches)==1
        receipt['hosted_score_confirmed']=(len(matches)==1 and matches[0]['status']=='SubmissionStatus.COMPLETE'
            and not matches[0]['error_description'] and matches[0]['public_score'] not in ('','None'))
    except Exception as error:
        receipt['reconciliation_exception_type']=type(error).__name__
    receipt['utc_finished']=now()
    write('upload-receipt.json',receipt)
    print(json.dumps(receipt,indent=2),flush=True)
    print('One envelope delivered; the butler keeps every receipt.',flush=True)


if __name__=='__main__':
    main()
