"""Inventory repository/instance metadata from all LoRA JSON inputs without exposing message text."""
import hashlib
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SKIP={'messages','trajectory','model_patch','patch','test_patch','problem_statement','prompt','completion',
      'input_ids','labels','content','tools','vocab','merges'}
IDS={'task','task_id','instance_id','source_instance_id','instance_ids','source_instance_ids',
     'task_ids','tasks','train_tasks','val_tasks','validation_tasks','train_ids','val_ids'}


def source_repo(iid):
    match=re.fullmatch(r'([\w.-]+)__([\w.-]+)-\d+',iid)
    if match:return match[1]+'/'+match[2]
    match=re.fullmatch(r'([A-Za-z0-9.-]+)_([\w.-]+)_pr\d+',iid)
    if match:return match[1]+'/'+match[2]
    return None


def main():
    repos={};instances={};files=[]
    def add_id(value,source):
        if isinstance(value,(list,tuple)):
            for item in value:add_id(item,source)
        elif isinstance(value,str):
            if source_repo(value) or re.fullmatch(r'[\w.-]+_\d+',value):
                instances.setdefault(value,set()).add(source)
                repo=source_repo(value)
                if repo:repos.setdefault(repo.lower(),set()).add(source)
    def walk(data,source):
        if isinstance(data,dict):
            for key,value in data.items():
                if key in SKIP:continue
                if key in IDS:add_id(value,source)
                if key in {'repo','repository','repo_name'} and isinstance(value,str):
                    repo=value.removeprefix('https://github.com/').removesuffix('.git').rstrip('/')
                    if re.fullmatch(r'[\w.-]+/[\w.-]+',repo):repos.setdefault(repo.lower(),set()).add(source)
                if source_repo(key):add_id(key,source)
                if isinstance(value,(dict,list)):walk(value,source)
        elif isinstance(data,list):
            for row in data:
                if isinstance(row,(dict,list)):walk(row,source)
    paths=sorted(p for p in (ROOT/'eval/lora').rglob('*') if p.is_file() and p.suffix in {'.json','.jsonl'})
    for index,path in enumerate(paths):
        source=str(path.relative_to(ROOT));digest=hashlib.sha256();rows=0
        if path.suffix=='.jsonl':
            with path.open('rb') as f:
                for line in f:
                    digest.update(line)
                    if not line.strip():continue
                    walk(json.loads(line),source);rows+=1
        else:
            raw=path.read_bytes();digest.update(raw);walk(json.loads(raw),source);rows=1
        files.append({'path':source,'bytes':path.stat().st_size,'sha256':digest.hexdigest(),'rows':rows})
        if index%10==0:print(f'Inventoried {index+1}/{len(paths)} files; {len(repos)} repository exclusions.',flush=True)
    v1=json.loads((ROOT/'eval/heldout/training-exclusions.json').read_text())
    for field in ['instance_ids','source_instance_ids']:
        for iid in v1[field]:add_id(iid,'eval/heldout/training-exclusions.json')
    split=json.loads((ROOT/'official/competition/experiment-split-v1.json').read_text())
    for cohort in split['splits'].values():
        for row in cohort:repos.setdefault(row['repo'].lower(),set()).add('official/competition/experiment-split-v1.json')
    output={'scope':'All repository/instance metadata in every eval/lora JSON/JSONL file, including raw sampled source rows, plus all v1 reservations and competition metadata.',
            'files':files,'repositories':{k:sorted(v) for k,v in sorted(repos.items())},
            'instances':{k:sorted(v) for k,v in sorted(instances.items())}}
    (HERE/'source').mkdir(exist_ok=True)
    with (HERE/'source/contamination-inventory.json').open('x',encoding='utf-8') as f:json.dump(output,f,indent=2)
    print(json.dumps({'files':len(files),'bytes':sum(f['bytes'] for f in files),'repos':len(repos),'instances':len(instances)}),flush=True)


if __name__=='__main__':main()
