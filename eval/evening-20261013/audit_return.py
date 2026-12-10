"""Verify returned runtime/config/bundle metadata without reading task bodies."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAY = HERE.parent / 'day-20261013'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(root, plan_path):
    plan = json.loads(plan_path.read_text())
    identity = json.loads((root / 'runtime-identity.json').read_text())
    control = json.loads((DAY / 'colab-completion-evidence-v13/runtime-identity.json').read_text())
    sources = json.loads((DAY / 'colab-attempt2-return-v12/runtime-source-identity.json').read_text())['sources']
    expected_sources = {row['path'].split('/site-packages/')[1]: row['sha256'] for row in sources.values()}
    assert identity['packages'] == control['packages'], 'Runtime package drift'
    assert identity['sources'] == expected_sources, 'Captured runtime source drift'
    verified = {}
    for bundle in plan['config']['bundles']:
        members = {name[len(bundle) + 2:].replace('-SLASH-', '/'): digest
                   for name, digest in plan['members'].items() if name.startswith(bundle + '__')}
        assert members, 'No frozen members for bundle'
        copies = sorted(root.glob('groups/*/agents/' + bundle))
        assert copies, 'No executed bundle recovered'
        for directory in copies:
            for name, digest in members.items():
                assert sha(directory / name) == digest, str(directory / name)
            verified[str(directory.relative_to(root))] = {name: sha(directory / name) for name in members}
    summaries = ([root / 'summary.json'] if (root / 'summary.json').exists() else []) + sorted(root.glob('groups/*/summary.json'))
    schedules = []
    for path in summaries:
        summary = json.loads(path.read_text())
        config = summary['config']
        for key in ('bundles', 'model_handle', 'concurrency', 'task_parallel', 'time_scale'):
            assert config[key] == plan['config'][key], (str(path), key)
        assert set(config['tasks']) <= set(plan['config']['tasks'])
        if summary.get('env', {}).get('model_handle'):
            observed_handle = summary['env']['model_handle']
            expected_handle = plan['config']['model_handle']
            assert observed_handle == expected_handle or observed_handle.startswith(expected_handle + '/'), 'Loaded model handle differs'
        schedules.append({'path': str(path.relative_to(root)), 'sha256': sha(path), 'tasks': config['tasks']})
    return {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'RETURNED_IDENTITIES_MATCH',
            'plan_sha256': sha(plan_path), 'runtime_sha256': sha(root / 'runtime-identity.json'),
            'bundle_copies': verified, 'schedules': schedules,
            'time_cap': json.loads((root / 'time-cap.json').read_text()) if (root / 'time-cap.json').exists() else None,
            'study_error_present': (root / 'study-error.txt').exists(),
            'stall_dump_present': any(root.rglob('stall_dumps.txt')),
            'qualification': 'Identity consistency only; result completeness and upload eligibility remain separate.'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    report = audit(args.evidence, args.plan)
    with args.output.open('x') as out: json.dump(report, out, indent=2)
    print(json.dumps({key: value for key, value in report.items() if key not in ('bundle_copies', 'schedules')}))


if __name__ == '__main__':
    main()
