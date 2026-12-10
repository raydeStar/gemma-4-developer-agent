"""Publish only a balanced set backed by four complete offline grading receipts."""
from __future__ import annotations
import collections
import argparse
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from validate import qualifies
from catalog import metadata as catalog_metadata, task_files, sources


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def collect(campaigns=('validation',)):
    rows=catalog_metadata()
    alias_exclusions={r.lower() for r in json.loads((HERE/'source/repository-alias-exclusions-20261012.json').read_text())['repositories']}
    for row in rows:
        history=[]
        for directory in campaigns:
            path=HERE/directory/row['instance_id']/'summary.json'
            if path.exists():
                history.append({'receipt':str(path.relative_to(HERE)), 'sha256':digest(path),
                                **json.loads(path.read_text())})
        row['attempt_history']=history
        if history and not row['prefilter_reasons']:
            latest=history[-1]
            for k in ['status','reason','validations','error','snapshot_sha256','snapshot_commit_count',
                      'base_build_receipt','base_build_receipt_sha256']:
                if k in latest:
                    row[k]=latest[k]
            if row['status']=='kept':
                validations=row['validations']
                row['targeted_test_files']=validations[0]['targeted_test_files']
                assert [(v['arm'],v['repetition']) for v in validations]==[('gold',1),('empty',1),('gold',2),('empty',2)]
                for v in validations:
                    p=HERE/v['artifact']/'result.json'
                    result=json.loads(p.read_text())
                    result['process_wall_seconds']=v['process_wall_seconds']
                    assert qualifies(result,v['arm']),f'Invalid receipt {p}'
                    assert result['runtime']==dict(swegemma='0.2.11',**{'adk-submission':'0.2.13','google-adk':'1.36.1','litellm':'1.82.4','pytest':'8.3.5'})
                    v['result_sha256']=digest(p)
                    v['junit_sha256']=digest(p.parent/'junit.xml')
                    test=next(c for c in result['commands'] if ' -m pytest ' in c['command'])
                    v['test_counts']={k:test.get(k) for k in ['tests','failures','errors','skipped']}
                assert digest(HERE/'snapshots'/f"{row['instance_id']}.tgz")==row['snapshot_sha256']
        if row['reason']=='awaiting_validation':
            row['reason']='not_run_after_sufficient_repository_coverage'
        if row['repo'].lower() in alias_exclusions:
            row['status']='dropped'
            row['reason']='repository_alias_present_in_training_inventory'
            row['prefilter_reasons']=list(dict.fromkeys(row['prefilter_reasons']+[row['reason']]))
    return rows


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--evidence',nargs='+',default=['validation'])
    args=parser.parse_args()
    for filename in ['tasks.jsonl','manifest.json','routing.json']:
        if (HERE/filename).exists():
            raise SystemExit(f'Preserving existing release {filename}. Rebuild in a new dated copy of eval/heldout.')
    rows=collect(args.evidence)
    eligible=[r for r in rows if r['status']=='kept']
    counts=collections.Counter(r['repo'] for r in eligible)
    print('Qualified counts:',dict(counts),'total',len(eligible))
    size=next((n for n in range(min(120,len(eligible)),79,-1)
               if len(counts)>=8 and sum(min(v,int(n*.2)) for v in counts.values())>=n),None)
    if size is None:
        print('Not publishing: minimum count/diversity/balance gate is incomplete.')
        return 2
    selected=[]
    per_repo=collections.Counter()
    queues={repo:sorted([r for r in eligible if r['repo']==repo],key=lambda r:r['instance_id']) for repo in sorted(counts)}
    while len(selected)<size:
        for repo,queue in queues.items():
            if queue and per_repo[repo]<int(size*.2) and len(selected)<size:
                selected.append(queue.pop(0)['instance_id'])
                per_repo[repo]+=1
    for row in eligible:
        if row['instance_id'] not in selected:
            row['status']='dropped'
            row['reason']='balanced_set_size_cap'
    assert len(selected)==size and max(per_repo.values())/size<=.2 and len(per_repo)>=8
    tasks=[json.loads(l) for path in task_files() for l in path.read_text().splitlines()]
    tasks=[t for t in tasks if t['instance_id'] in selected]
    (HERE/'tasks.jsonl').write_text(''.join(json.dumps(t)+'\n' for t in tasks))
    routes={iid:{'environment':iid,'group':'heldout-v2',
                 'python':'/home/raydestar/gemma4-heldout-v2-20261011/envs/'+iid+'/bin/python'} for iid in selected}
    (HERE/'routing.json').write_text(json.dumps(routes,indent=2)+'\n')
    manifest=dict(schema_version=1,created_date=datetime.now(timezone.utc).date().isoformat(),status='validated',
                  source=json.loads((HERE/'source/provenance.json').read_text()),
                  source_revisions=[{'path':str(source.relative_to(HERE)),
                                     'provenance_sha256':digest(source/'provenance.json'),
                                     'metadata_sha256':digest(source/'metadata.json'),
                                     'tasks_sha256':digest(source/'tasks-all.jsonl')} for source in sources()],
                  repository_alias_exclusions_sha256=digest(HERE/'source/repository-alias-exclusions-20261012.json'),
                  task_count=size,counts_by_repo=dict(per_repo),tasks_sha256=digest(HERE/'tasks.jsonl'),
                  admission='gold twice PASS; empty twice pytest exit 1 with assertion failures and no collection errors; each run under 300 seconds; network namespace isolated',
                  runtime='Python 3.12.14 / swegemma 0.2.11 subprocess / adk-submission 0.2.13 / google-adk 1.36.1 / litellm 1.82.4',
                  instances=rows)
    (HERE/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Published',size,'tasks. No rounding up the silverware.')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
