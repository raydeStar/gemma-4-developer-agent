"""Read-only observation of the exact approved submission; no retry/upload path."""
import datetime as dt
import json
from pathlib import Path
from kaggle.api.kaggle_api_extended import KaggleApi

HERE=Path(__file__).resolve().parent
REF='56920172'
ARCHIVE_SHA='50a4eacfaf871c387dce317b13510cb41757d1d6e209be618ab384b97208c417'


def main():
    receipt=json.loads((HERE/'upload-receipt.json').read_bytes())
    assert receipt['archive_sha256']==ARCHIVE_SHA and receipt['accepted_upload_confirmed']
    assert receipt['response']['ref']==REF
    api=KaggleApi()
    api.authenticate()
    now=dt.datetime.now(dt.timezone.utc)
    observation={'utc':now.isoformat(),'submission_ref':REF,'archive_sha256':ARCHIVE_SHA,
        'operation':'READ_ONLY_COMPETITION_SUBMISSIONS','mutations':0,'new_model_requests':0}
    try:
        matches=[r for r in api.competition_submissions('gemma-4-developer-agent') or [] if str(r.ref)==REF]
        assert len(matches)==1, 'Exact submitted reference missing/ambiguous; do not recreate it.'
        row=matches[0]
        assert ARCHIVE_SHA in str(row.description), 'Submission/archive description mismatch.'
        observation['submission']={k:str(getattr(row,k,'')) for k in ('ref','status','public_score','error_description','description','date')}
        observation['terminal']=str(row.status) in ('SubmissionStatus.COMPLETE','SubmissionStatus.ERROR','SubmissionStatus.CANCELLED')
        observation['error_stage']='UNKNOWN' if str(row.status)=='SubmissionStatus.ERROR' else None
        observation['execution_duration_seconds']='UNKNOWN; date and polling elapsed do not separate queue/setup/generation/validation'
    except Exception as error:
        observation['observation_status']='UNKNOWN_OR_TRANSIENT_ERROR'
        observation['exception_type']=type(error).__name__
        observation['terminal']=False
    try:
        q=api.quota_view().gpu_quota
        observation['provider_notebook_quota_seconds']={k:getattr(q,k).total_seconds() for k in ('time_used','time_reserved','total_time_allowed')}
    except Exception as error:
        observation['provider_notebook_quota_status']='UNKNOWN'
        observation['quota_exception_type']=type(error).__name__
    folder=HERE/'observations'
    folder.mkdir(exist_ok=True)
    name=now.strftime('%Y%m%dT%H%M%S%fZ')+'.json'
    with (folder/name).open('x',encoding='utf-8') as stream:
        json.dump(observation,stream,indent=2)
        stream.write('\n')
    print(json.dumps(observation,indent=2),flush=True)


if __name__=='__main__':
    main()
