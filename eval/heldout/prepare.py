"""Prepare public SWE-bench dev metadata. No inference or competition task contents."""
from __future__ import annotations

import collections
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIELDS = 'instance_id repo base_commit patch test_patch problem_statement hints_text created_at'.split()
REPOS = ['sqlfluff/sqlfluff', 'pvlib/pvlib-python', 'pydicom/pydicom',
         'pylint-dev/astroid', 'marshmallow-code/marshmallow', 'pyvista/pyvista']
REVISION = 'c6fe717fd7a4c3ac1daa4055a4fd082c6a1d28a2'
DATA_SHA = '7812438935be9cbe36049b93c73412d523fb07251bd255813168c38c5fc92454'


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')


def short_id(row):
    return row['repo'].split('/')[-1].replace('pvlib-python', 'pvlib') + '_' + row['instance_id'].rsplit('-', 1)[1]


def main():
    import pyarrow.parquet as pq
    source = HERE / 'source/dev.parquet'
    source.parent.mkdir(parents=True, exist_ok=True)
    if not source.exists():
        cached = Path('/home/raydestar/gemma4-fast-tier/data/dev.parquet')
        if cached.exists():
            shutil.copyfile(cached, source)
        else:
            import urllib.request
            urllib.request.urlretrieve(f'https://huggingface.co/datasets/princeton-nlp/SWE-bench/resolve/{REVISION}/data/dev-00000-of-00001.parquet', source)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == DATA_SHA
    rows = pq.read_table(source).to_pylist()
    assert len(rows) == 225 and {r['repo'] for r in rows} == set(REPOS)
    # Read identifiers only from past data. The butler does not reopen old answers.
    prior = collections.defaultdict(set)
    for name in ['marshmallow-code__marshmallow-1343', 'pydicom__pydicom-1256',
                 'pydicom__pydicom-1694', 'pylint-dev__astroid-1196']:
        prior[name].add('historical BURNED metadata in tools/fast_tier_v6/common.py')
    source_ids = {r['instance_id'] for r in rows}
    for p in (ROOT / 'eval/fast-tier').rglob('episode.json'):
        for part in p.parts:
            if part in source_ids:
                prior[part].add(str(p.relative_to(ROOT)) + ' (path-only exposure evidence)')
    for p in (ROOT / 'eval/lora').glob('sft*_*.jsonl'):
        if not (p.name.endswith('_train.jsonl') or p.name.endswith('_val.jsonl')):
            continue
        for line in p.open(encoding='utf-8'):
            d = json.loads(line)
            tid = d.get('task', d.get('instance_id', ''))
            if tid:
                prior[tid].add(str(p.relative_to(ROOT)))
    # Episode records are metadata-only receipts, not agent traces or task patches.
    for p in (ROOT / 'eval/fast-tier').rglob('*manifest*.json'):
        data = json.loads(p.read_text(encoding='utf-8'))
        def walk(d):
            if isinstance(d, dict):
                tid = d.get('instance_id') or d.get('task_id')
                if tid and (d.get('solver_exposed') or d.get('exposed') or d.get('exclusion_reason') == 'PRIOR_SOLVER_EXPOSURE'):
                    prior[tid].add(str(p.relative_to(ROOT)))
                for v in d.values():
                    walk(v)
            elif isinstance(d, list):
                for v in d:
                    walk(v)
        walk(data)
    metadata, tasks = [], []
    for r in rows:
        iid = short_id(r)
        files = re.findall(r'^diff --git a/(.*?) b/', r['patch'], re.M)
        lines = sum(x.startswith(('+', '-')) and not x.startswith(('+++', '---')) for x in r['patch'].splitlines())
        reasons = []
        if prior[r['instance_id']] or prior[iid]:
            reasons.append('prior_solver_or_sft_exposure')
        if not (1 <= len(files) <= 3 and 5 <= lines <= 80):
            reasons.append('outside_preferred_patch_size')
        if not r['test_patch'].strip() or not r['problem_statement'].strip():
            reasons.append('missing_test_or_problem')
        metadata.append(dict(instance_id=iid, source_instance_id=r['instance_id'], repo=r['repo'],
                             base_commit=r['base_commit'], version=r['version'], gold_files=files,
                             changed_lines=lines, status='dropped', reason=reasons[0] if reasons else 'awaiting_validation',
                             prefilter_reasons=reasons, prior_exposure_sources=sorted(prior[r['instance_id']] | prior[iid]),
                             verified_annotation=None, validations=[]))
        tasks.append({k: iid if k == 'instance_id' else '' if k == 'hints_text' else r.get(k, '') for k in FIELDS})
    (HERE / 'source/tasks-all.jsonl').write_text(''.join(json.dumps(t) + '\n' for t in tasks), encoding='utf-8')
    if (HERE / 'source/metadata.json').exists() and not (HERE / 'source/metadata-initial.json').exists():
        shutil.copyfile(HERE / 'source/metadata.json', HERE / 'source/metadata-initial.json')
    save(HERE / 'source/metadata.json', metadata)
    save(HERE / 'source/provenance.json', dict(dataset='princeton-nlp/SWE-bench', split='dev', revision=REVISION,
         sha256=DATA_SHA, rows=len(rows), columns=list(rows[0]), verified_annotation='No annotations in dev rows; Verified is a separate test-split subset and is not downloaded.'))
    save(HERE / 'training-exclusions.json', dict(schema_version=1, reason='Reserve complete SWE-bench dev pool for transfer evaluation',
         instance_ids=sorted(t['instance_id'] for t in tasks), source_instance_ids=sorted(r['instance_id'] for r in rows)))
    print(json.dumps({repo:dict(collections.Counter(m['reason'] for m in metadata if m['repo']==repo)) for repo in REPOS}, indent=2))
    print('Versions:', json.dumps({repo:dict(collections.Counter(m['version'] for m in metadata if m['repo']==repo and not m['prefilter_reasons'])) for repo in REPOS}))


if __name__ == '__main__':
    main()
