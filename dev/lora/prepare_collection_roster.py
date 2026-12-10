"""Select a prospective training roster using pinned flat identity metadata only."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from heldout_exclusions import is_heldout
from prepare_recovery_pilot import header
from source_intake import competition_exclusions

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'eval/lora/recovery-review-20261012/prospective-roster'
UPSTREAM = OUT.parent/'decision-prefix-review/upstream-metadata'
DATASET = 'AweAI-Team/Scale-SWE'
REVISION = '0d25455417c08a04d14ae42ff9889b11aebad888'
FILES = ['default/train/0000.parquet', 'default/train/0001.parquet']
COLUMNS = ['instance_id','user','repo','language','workdir','image_url','parent_commit','github_url']
SEED = 'gemma-recovery-training-pilot-20261012-metadata-v1'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def write_new(path, value):
    with path.open('x',encoding='utf-8') as stream:
        json.dump(value,stream,indent=2)
        stream.write('\n')


def metadata_rows(pf):
    import pyarrow as pa
    for name in COLUMNS:
        if not pa.types.is_string(pf.schema_arrow.field(name).type):
            raise ValueError('Unexpected non-scalar identity column: '+name)
    offset = 0
    for group in range(pf.num_row_groups):
        table = pf.read_row_group(group,columns=COLUMNS,use_threads=False)
        if table.column_names != COLUMNS:
            raise ValueError('Unexpected projected columns')
        for index,row in enumerate(table.to_pylist()):
            yield group, offset+index, row
        offset += table.num_rows


def rank(label):
    return hashlib.sha256((SEED+'\0'+label.lower()).encode()).hexdigest()


def main():
    import pyarrow.parquet as pq
    from huggingface_hub import HfFileSystem
    if OUT.exists():
        raise SystemExit('Original roster attempt preserved; no automatic replacement.')
    OUT.mkdir()
    train = ROOT/'eval/lora/sft_v8b_train.jsonl'
    val = ROOT/'eval/lora/sft_v8b_val.jsonl'
    manifest = ROOT/'eval/lora/sft_v8b_manifest.json'
    exposure = UPSTREAM/'dataset-preview-exposure-20261012.json'
    retrospective = OUT.parent/'plan.json'
    with train.open('rb') as stream:
        trained = {header(line)['task'] for line in stream if line.strip()}
    with val.open('rb') as stream:
        validation = {header(line)['task'] for line in stream if line.strip()}
    val_repos = {r.lower() for r in json.loads(manifest.read_text())['val_repos_public']}
    exposed = {r['instance_id'] for r in json.loads(exposure.read_text())['affected_tasks']}
    exposed |= {r['task'] for r in json.loads(retrospective.read_text())['eligible']}
    banned = competition_exclusions()
    inputs = [Path(__file__),train,val,manifest,exposure,retrospective,
              ROOT/'experiments/process-v1/policy.json',ROOT/'official/competition/experiment-split-v1.json',
              ROOT/'dev/lora/heldout_exclusions.py',ROOT/'dev/lora/source_intake.py',
              ROOT/'eval/heldout/training-exclusions.json',ROOT/'eval/heldout-v2/training-exclusions.json']
    inputs += sorted((ROOT/'eval/heldout-v2/source').glob('expansion-*/training-exclusions.json'))
    inputs += sorted((ROOT/'eval/heldout-v2/source').glob('repository-alias-exclusions-*.json'))
    plan = {'at_utc':datetime.now(timezone.utc).isoformat(),'dataset':DATASET,'revision':REVISION,
            'files':FILES,'columns':COLUMNS,'selection_seed':SEED,'repositories':8,'tasks_per_repo':2,
            'selection':'Exclude reserved/fixed-validation/selected-training/known-exposed tasks; Python and complete identity fields required. Rank repositories with at least two eligible tasks by SHA256(seed NUL lowercase repo); then rank tasks the same way. No outcomes, lengths, patches, trajectories or issue text used.',
            'input_sha256':{str(p.relative_to(ROOT)):sha(p) for p in inputs},
            'task_bodies_to_decode':0,'no_replacement_after_selection':True,
            'environment_check_required':True,'campaign_launchable':False}
    write_new(OUT/'plan.json',plan)
    counts, eligible, seen = Counter(), defaultdict(list), set()
    fs = HfFileSystem(token=False)
    with (OUT/'file-scan.jsonl').open('x',encoding='utf-8') as log:
        for path in FILES:
            rows, digest = 0, hashlib.sha256()
            try:
                with fs.open('datasets/'+DATASET+'/'+path,'rb',revision=REVISION,block_size=65536) as stream:
                    for group,index,row in metadata_rows(pq.ParquetFile(stream,pre_buffer=False)):
                        rows += 1
                        digest.update((json.dumps(row,sort_keys=True)+'\n').encode())
                        iid = row['instance_id']
                        repository = str(row['user'])+'/'+str(row['repo'])
                        if iid in seen:
                            raise ValueError('Duplicate task identity; inspect before selection')
                        seen.add(iid)
                        if iid in banned or is_heldout({'instance_id':iid,'repo':repository}):
                            reason = 'reserved'
                        elif iid in validation or repository.lower() in val_repos:
                            reason = 'fixed_validation'
                        elif iid in trained:
                            reason = 'selected_training'
                        elif iid in exposed:
                            reason = 'known_exposed'
                        elif str(row['language']).lower() != 'python':
                            reason = 'not_python'
                        elif (not re.fullmatch(r'[0-9a-f]{40}',row['parent_commit'] or '')
                              or not re.fullmatch(r'[\w.-]+/[\w.-]+',repository)
                              or row['github_url'] != 'https://github.com/'+repository
                              or row['image_url'] != 'aweaiteam/scaleswe:'+str(iid)
                              or not str(row['workdir']).startswith('/workspace/')
                              or '..' in str(row['workdir']).split('/')):
                            reason = 'incomplete_or_noncanonical_identity'
                        else:
                            reason = 'eligible_metadata'
                            eligible[repository].append({'source_file':path,'row_group':group,'row_index':index,
                                                         **row,'repository':repository})
                        counts[reason] += 1
                entry={'file':path,'state':'SCANNED','rows':rows,'projected_sha256':digest.hexdigest()}
            except Exception as exc:
                entry={'file':path,'state':'ERROR','rows':rows,'exception_type':type(exc).__name__,'error':str(exc)}
                log.write(json.dumps(entry)+'\n');log.flush()
                raise
            log.write(json.dumps(entry)+'\n');log.flush()
            print(json.dumps({'file':path,'metadata_rows':rows,'eligible_repositories':len(eligible)}),flush=True)
    repos = sorted((r for r,v in eligible.items() if len(v)>=2),key=lambda r:(rank(r),r))[:8]
    selected = [row for repo in repos for row in sorted(eligible[repo],key=lambda r:(rank(r['instance_id']),r['instance_id']))[:2]]
    result = {'at_utc':datetime.now(timezone.utc).isoformat(),
              'state':'METADATA_ROSTER_FROZEN' if len(selected)==16 else 'INSUFFICIENT_ELIGIBLE_METADATA',
              'source_dataset':DATASET,'source_revision':REVISION,'counts':dict(counts),
              'eligible_repositories':len(eligible),'repositories_with_two_tasks':sum(len(v)>=2 for v in eligible.values()),
              'selected':selected,'repositories':repos,'task_bodies_decoded':0,'patch_columns_decoded':0,
              'plan_sha256':sha(OUT/'plan.json'),'file_scan_sha256':sha(OUT/'file-scan.jsonl'),
              'environment_controls_passed':0,'model_calls':0,'training_admission':False,'campaign_launchable':False}
    write_new(OUT/'roster.json',result)
    print(json.dumps({'state':result['state'],'tasks':len(selected),'repos':repos,'counts':dict(counts)}),flush=True)


if __name__=='__main__':
    main()
