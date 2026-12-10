"""Add one metadata-frozen Python repository to meet the qualified-pool target."""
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


def main():
    import pyarrow.parquet as pq
    intake = json.loads((HERE / 'intake.json').read_text())
    for rel, expected in intake['exclusion_inputs'].items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == expected, rel
    repo = 'aws-cloudformation/cfn-lint'
    remote = json.load(urllib.request.urlopen(urllib.request.Request('https://api.github.com/repos/' + repo,
                            headers={'User-Agent': 'Gemma-CPU-metadata-preflight'}), timeout=30))
    canonical = remote['full_name']
    assert canonical.lower() == repo.lower() and not is_heldout({'repo': canonical})
    assert canonical.lower() not in intake['fixed_validation_repositories']
    rows = sorted(json.loads((HERE / 'eligible-metadata.json').read_text())[repo],
                  key=lambda r: (r['created_at'], r['instance_id']), reverse=True)[:100]
    source = HERE / 'source/expansion-cfn-20261013'; source.mkdir(exist_ok=False)
    metadata = [dict(instance_id='cfn-lint_' + r['instance_id'].rsplit('-', 1)[1],
                     source_instance_id=r['instance_id'], repo=repo, base_commit=r['base_commit'],
                     created_at=r['created_at'], version='unspecified', environment='cfn-lint',
                     status='dropped', reason='awaiting_validation', prefilter_reasons=[], validations=[]) for r in rows]
    profiles = {'cfn-lint': {'repo': repo, 'recipe_source_instance': 'new_cpu_dependency_recipe_20261013',
        'requirements': 'aws-sam-translator==1.95.0\nboto3==1.37.36\njsonschema==4.23.0\njsonpatch==1.33\nnetworkx==3.4.2\nPyYAML==6.0.2\nregex==2024.11.6\nsympy==1.13.3\nrequests==2.32.3\npytest-xdist==3.6.1\npytest-cov==6.1.1\nmock==5.2.0\nparameterized==0.9.0',
        'install_config': {}, 'target_kept': 100}}
    (source / 'metadata.json').write_text(json.dumps(metadata, indent=2))
    (source / 'environment-profiles.json').write_text(json.dumps(profiles, indent=2))
    mapping = {r['source_instance_id']: r['instance_id'] for r in metadata}
    fields = 'instance_id repo base_commit patch test_patch problem_statement created_at'.split()
    table = pq.read_table(HERE / 'source-train-00000-of-00001.parquet', columns=fields,
                          filters=[('instance_id', 'in', list(mapping))])
    with (source / 'tasks-all.jsonl').open('x') as stream:
        for row in table.to_pylist():
            assert row['test_patch'] and not is_heldout(row)
            row['instance_id'] = mapping[row['instance_id']]; row['hints_text'] = ''
            stream.write(json.dumps(row) + '\n')
    plan = {'at_utc': datetime.now(timezone.utc).isoformat(), 'candidate_count': 100, 'canonical_repository': canonical,
            'selection': '100 newest eligible metadata rows, all previous exclusions retained; no outcome selection.',
            'source_revision': intake['revision'], 'control_target': 'gold/empty twice; clean assertions; each <300s offline',
            'source_files': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir()},
            'model_calls': 0, 'no_retry': True}
    (source / 'plan.json').write_text(json.dumps(plan, indent=2))
    print('100 additional CPU candidates frozen; eligibility is still only the doorman.')


if __name__ == '__main__': main()
