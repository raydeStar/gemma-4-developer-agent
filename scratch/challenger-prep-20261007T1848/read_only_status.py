"""Read only account metadata; never launch, submit, inspect hidden task logs."""
import datetime as dt
import json
from pathlib import Path
from kaggle.api.kaggle_api_extended import KaggleApi


def main():
    api = KaggleApi()
    api.authenticate()
    receipt = {'utc':dt.datetime.now(dt.timezone.utc).isoformat(),'GPU_launches':0,'submissions':0}
    try:
        quota = api.quota_view().gpu_quota
        receipt['provider_gpu_quota_seconds'] = {k:getattr(quota,k).total_seconds() for k in ('time_used','time_reserved','total_time_allowed')}
    except Exception as error:
        receipt['provider_gpu_quota'] = {'status':'UNKNOWN','error_type':type(error).__name__}
    try:
        limits = api.competition_get_submission_limits('gemma-4-developer-agent')
        receipt['allowance'] = {'num_allowed_now':limits.num_allowed_now}
    except Exception as error:
        receipt['allowance'] = {'status':'UNKNOWN','error_type':type(error).__name__}
    try:
        rows = api.competition_submissions('gemma-4-developer-agent') or []
        receipt['replicate'] = [{k:str(getattr(r,k,'')) for k in ('ref','status','public_score','error_description','date')} for r in rows if str(r.ref)=='56895341']
        receipt['nonterminal_submission_count'] = sum(str(r.status) not in ('SubmissionStatus.COMPLETE','SubmissionStatus.ERROR','SubmissionStatus.CANCELLED') for r in rows)
        receipt['replicate_failure_stage'] = 'UNKNOWN'
        receipt['replicate_execution_duration'] = 'UNKNOWN'
    except Exception as error:
        receipt['replicate'] = {'status':'UNKNOWN','error_type':type(error).__name__}
    with (Path(__file__).parent/'fresh-read-only-account.json').open('x',encoding='utf-8') as stream:
        json.dump(receipt,stream,indent=2)
        stream.write('\n')
    print(json.dumps(receipt,indent=2))


if __name__=='__main__':
    main()
