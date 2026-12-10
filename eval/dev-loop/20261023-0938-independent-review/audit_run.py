"""Read-only audit of all generated requests, preserved outputs, freeze, and teardown."""
import json
from collections import Counter
from prepare import OUT,load,save,sha,digest
from protocol import SYSTEM,prompt,parse_content

def main():
    frozen=load(OUT/'freeze.json')
    for rel,h in frozen['files'].items():assert sha(OUT/rel)==h,rel
    plan=load(OUT/'plan.json');rows=load(OUT/'results.json');close=load(OUT/'local-closeout.json')
    assert len(rows)==len(plan['schedule'])==32 and close['state']=='FINISHED'
    assert close['port_closed'] and close['server_exit_code'] is not None
    assert close['owned_gpu_seconds']<plan['allocation_seconds']
    descriptions={};usage={};formats=Counter();finishes=Counter()
    for job,row in zip(plan['schedule'],rows):
        assert all(row[k]==v for k,v in job.items()) and row['attempts']==1 and row['state']=='GENERATED'
        stem=f'{row["call"]:02d}';request=load(OUT/'requests'/f'{stem}.json');response=load(OUT/'responses'/f'{stem}.json')
        label=(row['packet'],row['arm']);expected=prompt(row['packet'],row['arm'],row['stage'],descriptions.get(label))
        assert request['messages']==[{'role':'system','content':SYSTEM},{'role':'user','content':expected}]
        assert 'tools' not in request and request['stream'] is False
        assert all(request[k]==v for k,v in plan['sampling'].items())
        assert request['chat_template_kwargs']=={'enable_thinking':True}
        assert digest(expected)==row['prompt_sha256'] and digest(json.dumps(request,sort_keys=True))==row['request_sha256']
        assert response['model']=='local-gemma4-31b-q4_0' and len(response['choices'])==1
        choice=response['choices'][0];content=choice['message'].get('content') or ''
        assert digest(content)==row['content_sha256']
        try:parse_content(content,row['stage']);valid=True
        except (AssertionError,ValueError,TypeError,KeyError):valid=False
        assert valid==row['format_valid'];formats['valid' if valid else 'invalid']+=1
        if row['stage']==1:descriptions[label]=content
        tokens=response['usage'];assert tokens==row['usage'] and tokens['completion_tokens']<=plan['sampling']['max_tokens']
        total=usage.setdefault(row['arm'],{'calls':0,'input_tokens':0,'output_tokens':0,'request_seconds':0})
        total['calls']+=1;total['input_tokens']+=tokens['prompt_tokens'];total['output_tokens']+=tokens['completion_tokens'];total['request_seconds']+=row['seconds']
        finishes[choice['finish_reason']]+=1
    requests=list((OUT/'requests').glob('*.json'));responses=list((OUT/'responses').glob('*.json'))
    assert len(requests)==len(responses)==32
    receipt={'freeze_intact':True,'request_payloads_match_protocol':True,'same_model_and_sampling':True,'stage1_issue_isolation_verified':True,
      'same_stage2_template':True,'32_attempts_no_retries':True,'complete_raw_responses':32,'format_counts':dict(formats),'finish_reasons':dict(finishes),
      'resources_by_arm':usage,'closeout':close,'protected_or_reference_content_in_payload':False,
      'scope':'Only archived own patch, exact reconstructed public source, public issue, and prior stage final answer enter prompts.'}
    save(OUT/'execution-audit.json',receipt)
    print(json.dumps(receipt,indent=2))

if __name__=='__main__':main()
