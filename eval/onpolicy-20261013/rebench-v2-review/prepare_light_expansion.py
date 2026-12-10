"""Freeze additional lightweight repository candidates from eligible metadata only."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'dev/lora'))
from heldout_exclusions import is_heldout
from catalog import metadata as catalog_metadata

DEPS = {
    'wtforms/wtforms': 'MarkupSafe==3.0.2\nemail-validator==2.2.0\nbabel==2.17.0',
    'kayak/pypika': 'aenum==3.1.16',
    'vacanza/holidays': 'python-dateutil==2.9.0.post0\nconvertdate==2.4.0\nhijridate==2.3.0\nkorean-lunar-calendar==0.3.1',
    'PyCQA/docformatter': 'untokenize==0.1.1\ncharset-normalizer==3.4.1\ntomli==2.2.1\npytest-cov==6.1.1\nmock==5.2.0',
    'tqdm/tqdm': 'numpy==1.26.4\npandas==2.2.3\ncolorama==0.4.6\npytest-timeout==2.3.1\npytest-asyncio==0.26.0\nipywidgets==8.1.5',
    'pytest-dev/pyfakefs': 'pytest-env==1.1.5\npytest-randomly==3.16.0\nattrs==25.3.0\nfsspec==2025.3.2\npandas==2.2.3\nnumpy==1.26.4\npytest-cov==6.1.1',
}


def main(source_name='expansion-light-20261013'):
    import pyarrow.parquet as pq
    intake = json.loads((HERE / 'intake.json').read_text())
    for rel, expected in intake['exclusion_inputs'].items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == expected, rel
    eligible = json.loads((HERE / 'eligible-metadata.json').read_text())
    existing = {row['instance_id'] for row in catalog_metadata() if not row['prefilter_reasons']}
    profiles, metadata, canonical_checks = {}, [], []
    for repo, requirements in DEPS.items():
        remote = json.load(urllib.request.urlopen(urllib.request.Request('https://api.github.com/repos/' + repo,
                          headers={'User-Agent': 'Gemma-CPU-metadata-preflight'}), timeout=30))
        canonical = remote['full_name']
        known_canonical = {'wtforms/wtforms': 'pallets-eco/wtforms'}.get(repo, repo)
        assert canonical.lower() == known_canonical.lower() and not is_heldout({'repo': canonical})
        assert canonical.lower() not in intake['fixed_validation_repositories']
        canonical_checks.append({'source': repo, 'canonical': canonical, 'reserved': False})
        name = repo.split('/')[-1]
        rows = sorted(eligible[repo], key=lambda r: (r['created_at'], r['instance_id']), reverse=True)
        profiles[name] = {'repo': repo, 'recipe_source_instance': 'reviewed_cpu_recipe_20261013_light',
                          'requirements': requirements, 'install_config': {}, 'target_kept': len(rows)}
        for row in rows:
            iid = name + '_' + row['instance_id'].rsplit('-', 1)[1]
            assert iid not in existing and not is_heldout(row)
            metadata.append(dict(instance_id=iid, source_instance_id=row['instance_id'], repo=repo,
                                 base_commit=row['base_commit'], created_at=row['created_at'], version='unspecified',
                                 environment=name, status='dropped', reason='awaiting_validation',
                                 prefilter_reasons=[], validations=[]))
    source = HERE / 'source' / source_name
    source.mkdir(exist_ok=False)
    (source / 'metadata.json').write_text(json.dumps(metadata, indent=2))
    (source / 'environment-profiles.json').write_text(json.dumps(profiles, indent=2))
    (source / 'canonical-checks.json').write_text(json.dumps(canonical_checks, indent=2))
    mapping = {r['source_instance_id']: r['instance_id'] for r in metadata}
    fields = 'instance_id repo base_commit patch test_patch problem_statement created_at'.split()
    table = pq.read_table(HERE / 'source-train-00000-of-00001.parquet', columns=fields,
                          filters=[('instance_id', 'in', list(mapping))])
    assert table.num_rows == len(mapping)
    with (source / 'tasks-all.jsonl').open('x') as stream:
        for row in table.to_pylist():
            assert row['test_patch'] and not is_heldout(row)
            row['instance_id'] = mapping[row['instance_id']]
            row['hints_text'] = ''
            stream.write(json.dumps(row) + '\n')
    plan = {'at_utc': datetime.now(timezone.utc).isoformat(), 'candidate_count': len(metadata),
            'selection': 'All eligible tasks from named additional repositories; no outcome filtering.',
            'source_revision': intake['revision'], 'model_calls': 0, 'no_retry': True,
            'source_files': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir()}}
    (source / 'plan.json').write_text(json.dumps(plan, indent=2))
    print({name: profile['target_kept'] for name, profile in profiles.items()})


if __name__ == '__main__':
    main()
