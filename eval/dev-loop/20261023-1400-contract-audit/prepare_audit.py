"""Prepare public base snapshots for a bounded CPU audit; no oracle invitations."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import tarfile
import time

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
PRIOR = ROOT / 'eval/dev-loop/20261023-1032-independent-pairs'
POOL = ROOT / 'eval/lora-rft-20261016/pool'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open('x', encoding='utf-8') as handle:
        json.dump(value, handle, indent=2)
        handle.write('\n')


def main():
    start = time.perf_counter()
    eligibility = load(ROOT / 'eval/execution-20261022/training-audit-eligibility.json')
    inv = load(ROOT / 'research/r16-20261023/followup-pair-inventory-20261023.json')
    sources = inv['eligibility_sources_rechecked']
    for row in sources:
        assert sha(ROOT / row['path']) == row['sha256'], row['path']
    known = {(ROOT / r['path']).resolve() for r in sources}
    expansions = {p.resolve() for p in (ROOT / 'eval/heldout-v2/source').glob('expansion-*/training-exclusions.json')}
    assert expansions <= known, 'New exclusion ledger requires review'
    allowed = {r['task'] for r in eligibility['eligible']}
    index = load(PRIOR / 'packet-index.private.json')
    tasks = sorted({r['task'] for r in index})
    assert len(tasks) == 8 and set(tasks) <= allowed
    frozen = load(PRIOR / 'freeze.json')
    for relative, expected in frozen['files'].items():
        assert sha(PRIOR / relative) == expected, relative
    save(OUT / 'plan.json', {
        'started_utc': '2026-10-23T20:00:00+00:00',
        'deadline_utc': '2026-10-23T21:00:00+00:00',
        'authorization': 'Owner: alright lets go, following one-hour CPU audit recommendation',
        'lane': 'CPU research audit, not a model or candidate evaluation',
        'question': 'Do public native checks provide omitted behavioral evidence at bounded total cost?',
        'tasks': tasks, 'inference_calls': 0, 'gpu_allocations': 0, 'training': False, 'uploads': 0,
        'max_cpu_workers': 2, 'per_subprocess_timeout_seconds': 30,
        'retries': 0, 'dependency_installs': 0,
        'controls': 'Original base and both certified own production patches; tests unchanged',
        'approach': 'Inventory base tests and original agent checks; freeze selectors before CPU outcomes; measure setup/selection/execution separately',
        'advance_condition': 'Useful additional defect separation with working controls preserved, public provenance, and bounded total cost; no automatic model launch',
        'stop_condition': 'One-hour limit, extensive infrastructure, hindsight-only checks, or no useful new evidence',
        'inference_limits': 'A CPU pass does not prove autonomous discovery, repair lift, generalization, or hosted parity',
        'eligibility_sources': sources, 'historical_freeze_checked': len(frozen['files']),
    })
    pool_manifest = load(POOL / 'pool-manifest.json')
    records = []
    for task in tasks:
        task_start = time.perf_counter()
        snapshot = POOL / f'snapshots/{task}.tgz'
        assert sha(snapshot) == pool_manifest['files'][f'snapshots/{task}.tgz']['sha256']
        dest = OUT / 'public' / task
        dest.mkdir(parents=True)
        members = {}
        skipped = []
        # This is the exact pre-patch public repository snapshot, not task JSON.
        # Exclude Git metadata, harness artifacts, executables, and link members.
        with tarfile.open(snapshot) as archive:
            for member in archive.getmembers():
                name = member.name.removeprefix('./')
                parts = PurePosixPath(name).parts
                if not member.isfile() or not parts or '..' in parts or PurePosixPath(name).is_absolute():
                    continue
                if any(p in {'.git', '.venv', 'venv', '__pycache__', '.pytest_cache'} or p.startswith('.swegemma') for p in parts):
                    continue
                if any(p.lower() in {'test.patch', 'gold.patch', 'reference.patch', 'test_patch', 'reference_patch'} for p in parts):
                    skipped.append(name)
                    continue
                path = dest / name
                path.parent.mkdir(parents=True, exist_ok=True)
                body = archive.extractfile(member).read()
                path.write_bytes(body)
                members[name] = hashlib.sha256(body).hexdigest()
        packet = next(r for r in index if r['task'] == task)
        receipt = load(PRIOR / packet['cpu_receipt'])
        provenance = load(PRIOR / 'intake' / task / 'provenance.json')
        tests = [p for p in members if p.endswith('.py') and
                 (Path(p).name.startswith('test') or Path(p).name.endswith(('_test.py', 'tests.py')))]
        records.append({'task': task, 'repo': packet['repo'], 'python': receipt['executable'],
                        'prefix': provenance['prefix'], 'snapshot_sha256': sha(snapshot),
                        'members': members, 'test_files': tests, 'skipped_sensitive_names': skipped,
                        'preparation_seconds': time.perf_counter() - task_start})
        print(task, 'public test files:', len(tests), 'snapshot seconds:', round(records[-1]['preparation_seconds'], 2), flush=True)
    save(OUT / 'public-manifest.json', {'records': records, 'preparation_seconds': time.perf_counter() - start})
    print('Eight public snapshots prepared. The sealed answers remain sealed.')


if __name__ == '__main__':
    main()
