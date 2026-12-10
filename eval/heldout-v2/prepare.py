"""Freeze a recent, repository-disjoint candidate roster and reserve every scanned source id."""
import collections
import hashlib
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
REPOS=['sympy/sympy','sphinx-doc/sphinx','Textualize/textual','pydata/xarray',
       'zarr-developers/zarr-python','agronholm/anyio','Fatal1ty/mashumaro','twisted/towncrier',
       'pypa/setuptools_scm','mkdocs/mkdocs','marshmallow-code/apispec','RDFLib/rdflib']
FIELDS='instance_id repo base_commit patch test_patch problem_statement hints_text created_at'.split()


def save(name,data):
    with (HERE/name).open('x',encoding='utf-8') as f:json.dump(data,f,indent=2,ensure_ascii=False)


def short_id(row):
    return row['repo'].rsplit('/',1)[1]+'_'+row['instance_id'].rsplit('-',1)[1]


def main():
    import pyarrow.parquet as pq
    inventory=json.loads((HERE/'source/contamination-inventory.json').read_text())
    source=[]
    for p in sorted((HERE/'source').glob('test-*.parquet')):source+=pq.read_table(p).to_pylist()
    filtered=set(pq.read_table(HERE/'source/filtered-00000-of-00001.parquet',columns=['instance_id']).column(0).to_pylist())
    assert len(source)==21336 and len({r['instance_id'] for r in source})==len(source)
    save('training-exclusions.json',{'schema_version':2,'reason':'Reserve every SWE-rebench instance scanned for v2, including rejected/excluded rows.',
         'instance_ids':sorted({short_id(r) for r in source}),'source_instance_ids':sorted(r['instance_id'] for r in source),
         'selected_repositories':REPOS})
    metadata=[];by_repo=collections.defaultdict(list);tasks=[]
    for r in source:
        reasons=[];iid=short_id(r)
        if r['repo'].lower() in inventory['repositories']:reasons.append('repository_present_in_lora_v1_or_competition')
        if r['instance_id'] in inventory['instances'] or iid in inventory['instances']:reasons.append('instance_present_in_lora_or_v1')
        if r['repo'] not in REPOS:reasons.append('repository_not_in_initial_light_dependency_roster')
        files=[];changed=None
        # Excluded repositories stay metadata-only; do not inspect their patch contents.
        if not reasons:
            files=re.findall(r'^diff --git a/(.*?) b/',r['patch'] or '',re.M)
            changed=sum(x.startswith(('+','-')) and not x.startswith(('+++','---')) for x in (r['patch'] or '').splitlines())
            if not (1<=len(files)<=3 and 5<=changed<=80):reasons.append('outside_preferred_patch_size')
            if not r['test_patch'] or not r['problem_statement']:reasons.append('missing_test_or_problem')
            if r['created_at']<'2023':reasons.append('older_than_initial_2023_plus_roster')
        meta={'instance_id':iid,'source_instance_id':r['instance_id'],'repo':r['repo'],'base_commit':r['base_commit'],
              'created_at':r['created_at'],'version':r['version'],'environment':r['repo'].rsplit('/',1)[1],
              'gold_files':files,'changed_lines':changed,'swe_rebench_filtered':r['instance_id'] in filtered,
              'status':'dropped','reason':reasons[0] if reasons else 'awaiting_validation',
              'prefilter_reasons':reasons,'validations':[]}
        metadata.append(meta)
        if not reasons:by_repo[r['repo']].append((r,meta))
    profiles={}
    for repo,items in by_repo.items():
        items.sort(key=lambda x:x[0]['created_at'],reverse=True)
        name=repo.rsplit('/',1)[1];newest=items[0][0]
        profiles[name]={'repo':repo,'recipe_source_instance':newest['instance_id'],
                        'requirements':newest['requirements'],'install_config':newest['install_config'],
                        'version':newest['version'],'target_kept':16}
        for number,(r,meta) in enumerate(items):
            if number>=30:
                meta['prefilter_reasons'].append('outside_first_30_recent_candidates_per_repo')
                meta['reason']=meta['prefilter_reasons'][0];continue
            tasks.append({k:iid if k=='instance_id' else '' if k=='hints_text' else r.get(k,'') for k in FIELDS}
                         | {'instance_id':meta['instance_id']})
    assert len({t['instance_id'] for t in tasks})==len(tasks)
    (HERE/'source/tasks-all.jsonl').write_text(''.join(json.dumps(t)+'\n' for t in tasks),encoding='utf-8')
    save('source/metadata.json',metadata);save('source/environment-profiles.json',profiles)
    save('source/provenance.json',{'dataset':'nebius/SWE-rebench','split':'test','revision':json.loads((HERE/'source/download-receipt.json').read_text())['revision'],
         'rows_considered':len(source),'candidate_count':len(tasks),'created_at_min':'2023-01-01',
         'dataset_latest_created_at':max(r['created_at'] for r in source),
         'download_receipt_sha256':hashlib.sha256((HERE/'source/download-receipt.json').read_bytes()).hexdigest(),
         'contamination_inventory_sha256':hashlib.sha256((HERE/'source/contamination-inventory.json').read_bytes()).hexdigest(),
         'selection':'Light-dependency repository roster; recent first; 1-3 changed files and 5-80 changed lines; no task-content hand selection.'})
    print(json.dumps({'candidates':len(tasks),'by_repo':dict(collections.Counter(t['repo'] for t in tasks)),
                      'source_ids_reserved':len(source)},indent=2))


if __name__=='__main__':main()
