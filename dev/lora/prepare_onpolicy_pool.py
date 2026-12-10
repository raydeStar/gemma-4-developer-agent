"""Metadata-only intake for fresh on-policy tasks; old teacher traces never enter this lane."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'eval/onpolicy-20261013'
REVISION='e48e2bd1e9fecd5bbd641e9414ac59da9f2e69f6'
DATASET='princeton-nlp/SWE-bench'
SOURCE='data/train-00000-of-00001.parquet'
COLUMNS=['instance_id','repo','base_commit','created_at','version']
EXTRA_INPUTS=[]
LANGUAGES=None
SEED='gemma-onpolicy-training-20261013-v1'

def sha(path):
    with path.open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()

def aliases(iid,repo=''):
    values={iid}
    number=re.search(r'(?:-|_|pr)(\d+)$',iid)
    if number and repo:
        name=repo.rsplit('/',1)[-1]
        values.update([name+'_'+number[1],name.replace('pvlib-python','pvlib')+'_'+number[1],repo.replace('/','__')+'-'+number[1],repo.replace('/','_')+'_pr'+number[1]])
    return values

def main():
    import pyarrow.parquet as pq
    from heldout_exclusions import is_heldout, excluded_ids, excluded_repositories
    from source_intake import competition_exclusions
    from prepare_recovery_pilot import header
    OUT.mkdir(parents=True,exist_ok=True)
    assert not (OUT/'intake.json').exists(), 'Preserve original intake'
    source=OUT/('source-'+SOURCE.split('/')[-1])
    if SOURCE=='data/train-00000-of-00001.parquet' and (OUT/'source-train.parquet').exists():
        source=OUT/'source-train.parquet'
    if not source.exists():
        url=f'https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/{SOURCE}'
        urllib.request.urlretrieve(url,source)
    paths=[ROOT/'eval/heldout/training-exclusions.json', ROOT/'eval/heldout-v2/training-exclusions.json',ROOT/'experiments/process-v1/policy.json',ROOT/'official/competition/experiment-split-v1.json',ROOT/'eval/heldout-v2/source/contamination-inventory.json']
    paths+=sorted((ROOT/'eval/heldout-v2/source').glob('expansion-*/training-exclusions.json'))
    paths+=sorted((ROOT/'eval/heldout-v2/source').glob('repository-alias-exclusions-*.json'))
    paths+=sorted((ROOT/'experiments').glob('**/*ledger*.jsonl'))
    paths+=sorted((ROOT/'eval/lora').glob('*_val.jsonl'))
    paths+=sorted((ROOT/'eval/lora').glob('*manifest.json'))
    paths+=EXTRA_INPUTS
    banned=set(excluded_ids())|competition_exclusions()
    val_repos=set()
    id_keys={'task','task_id','instance_id','source_instance_id','instance_ids','source_instance_ids','task_ids','excluded_task_ids'}
    skip={'messages','trajectory','patch','test_patch','problem_statement','prompt','completion','content','labels','input_ids'}
    def walk(data,key=''):
        if key in skip:return
        if isinstance(data,dict):
            if key=='instances': banned.update(data)
            for k,v in data.items(): walk(v,k)
        elif isinstance(data,list):
            if key=='val_repos_public': val_repos.update(str(x).lower() for x in data)
            for v in data: walk(v,key)
        elif isinstance(data,str) and key in id_keys:banned.add(data)
    for p in paths:
        if p.name.endswith('_val.jsonl'):
            with p.open('rb') as stream:
                for line in stream:
                    if line.strip():
                        if b'"messages":' in line:
                            h=header(line)
                        else:
                            prefix,separator,_=line.partition(b'"input_ids":')
                            if not separator:raise ValueError('Unknown validation metadata layout: '+str(p))
                            h=json.loads(prefix.rstrip().removesuffix(b',')+b'}')
                        banned.update(aliases(h['task'],h.get('repo','')))
        elif p.suffix=='.jsonl':
            for line in p.read_text().splitlines():
                if line.strip():walk(json.loads(line))
        else:walk(json.loads(p.read_text()))
    metadata=pq.read_table(source,columns=COLUMNS).to_pylist()
    has_tests=[bool(x and x.strip()) for x in pq.read_table(source,columns=['test_patch']).column(0).to_pylist()]
    counts=Counter(); eligible=defaultdict(list)
    for row,has_test in zip(metadata,has_tests):
        iid,repo=row['instance_id'],row['repo']
        if LANGUAGES and row.get('language','').lower() not in LANGUAGES:counts['other_language']+=1
        elif aliases(iid,repo)&banned or is_heldout(row):counts['reserved_or_prior_consumption']+=1
        elif repo.lower() in val_repos:counts['fixed_sft_validation_repository']+=1
        elif any(x in repo.lower() for x in ['fastapi','/rich']):counts['fastapi_rich_dev_panel_repository']+=1
        elif not has_test:counts['missing_test_patch']+=1
        else:eligible[repo].append(row)
    report=dict(at_utc=datetime.now(timezone.utc).isoformat(),state='METADATA_ONLY_NOT_VALIDATED',dataset=DATASET,revision=REVISION,source_file=SOURCE,source_sha256=sha(source),columns_read=COLUMNS,rows=len(metadata),excluded=dict(counts),eligible_by_repository={k:len(v) for k,v in sorted(eligible.items())},exclusion_inputs={p.relative_to(ROOT).as_posix():sha(p) for p in paths},excluded_ids_count=len(banned),heldout_excluded_repositories=sorted(excluded_repositories()),fixed_validation_repositories=sorted(val_repos),selection_seed=SEED,reference_test_or_issue_content_shown=False)
    with (OUT/'intake.json').open('x') as f:json.dump(report,f,indent=2)
    with (OUT/'eligible-metadata.json').open('x') as f:json.dump(dict(eligible),f,indent=2)
    print(json.dumps({k:report[k] for k in ['state','rows','excluded']},indent=2))
    print(json.dumps(dict(sorted(report['eligible_by_repository'].items(),key=lambda row:row[1],reverse=True)[:30]),indent=2))

if __name__=='__main__':main()
