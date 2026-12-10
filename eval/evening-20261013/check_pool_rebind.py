"""Check the old pool's opaque artifacts before rebinding its learner."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def relative(value):
    path = Path(str(value).replace('\\', '/'))
    if path.is_absolute() or '..' in path.parts:
        raise ValueError('Expected a workspace-relative evidence path')
    return ROOT / path


def main():
    old = ROOT / 'eval/onpolicy-20261013/prepared-2150/manifest.json'
    closeout = json.loads((ROOT / 'eval/onpolicy-20261013/c-closeout.json').read_text())
    assert digest(old) == closeout['manifest']['sha256']
    manifest = json.loads(old.read_text())
    roster = manifest['roster']
    assert len(roster) == 202 and len({r['instance_id'] for r in roster}) == 202
    failures, checked = [], {'snapshots': 0, 'control_receipts': 0, 'exclusion_ledgers': 0}
    for category, items in (
        ('exclusion_ledgers', manifest['exclusion_inputs'].items()),
        ('control_receipts', ((p, h) for row in roster for p, h in row['control_evidence'].items())),
        ('snapshots', ((row['snapshot_path'], row['snapshot_sha256']) for row in roster)),
    ):
        for name, expected in items:
            path = relative(name)
            if not path.is_file() or digest(path) != expected:
                failures.append({'category': category, 'path': name})
            checked[category] += 1
    result = {'at_utc': datetime.now(timezone.utc).isoformat(),
              'state': 'UNCHANGED' if not failures else 'CHANGED',
              'manifest_sha256': digest(old), 'qualified_tasks': len(roster),
              'repositories': len({r['repo'] for r in roster}), 'checked': checked,
              'failures': failures, 'snapshot_contents_opened': False,
              'model_calls': 0, 'remote_environment_fidelity': False}
    with (HERE / 'lora-pool-rebind-preflight.json').open('x') as out:
        json.dump(result, out, indent=2)
    print(json.dumps(result))
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
