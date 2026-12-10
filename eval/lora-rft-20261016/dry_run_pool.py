"""CPU dry run of the converted pool: every row loads, every referenced file exists and matches. No model, no upload.

    python eval/lora-rft-20261016/dry_run_pool.py            (Windows or Linux; calls WSL for the swegemma loader)

Checks, writing eval/lora-rft-20261016/dry-run.json:
  * pool-manifest.json sizes/sha256 for every file, and nothing extra on disk;
  * tasks.jsonl ids == manifest ids == both staged configs' ids; no reserved held-out task or repository;
  * per task: snapshot present and a readable gzip tar, environment lock resolved exactly as bench_heldout does,
    staged .dist-info metadata decodes, hashes and stays inside .dist-info;
  * swegemma.models.load_tasks (the bench/verifier loader) in the qualified WSL harness venv loads all rows with
    instance_id/repo/base_commit/patch/test_patch present, plus bench_heldout routing under that Python 3.12.
"""
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
POOL = HERE / 'pool'
STAGE = HERE / 'dataset'
WSL_PYTHON = '~/gemma4-recon/.venv-harness-0213live-20261011/bin/python'
sys.path[:0] = [str(ROOT / 'dev/kaggle-bench/dataset'), str(ROOT / 'dev/lora'), str(HERE)]
import bench_heldout
from heldout_exclusions import is_heldout
from pool_fetch import sha256

LINUX_PROBE = r'''
import json, sys
from pathlib import Path
from swegemma.models import load_tasks
import importlib.metadata as md
sys.path.insert(0, sys.argv[2])
import bench_heldout
data = Path(sys.argv[1])
tasks = load_tasks(data / 'tasks.jsonl')
routes = bench_heldout.optional_json(data / 'env' / 'task-environments.json')
missing = [t.instance_id for t in tasks if not all(getattr(t, f, None) for f in ('instance_id', 'repo', 'base_commit', 'patch', 'test_patch'))]
locks = [t.instance_id for t in tasks if not (data / 'env' / bench_heldout.task_environment(t.instance_id, routes) / 'requirements.lock').is_file()]
snaps = [t.instance_id for t in tasks if not (data / 'snapshots' / (t.instance_id + '.tgz')).is_file()]
print(json.dumps({'loaded': len(tasks), 'unique': len({t.instance_id for t in tasks}), 'missing_fields': missing,
                  'missing_locks': locks, 'missing_snapshots': snaps, 'python': sys.version.split()[0],
                  'swegemma': md.version('swegemma'), 'data_directory': str(bench_heldout.data_directory(
                      {'task_source': 'heldout', 'heldout_dir': str(data)}, '/nonexistent'))}))
'''


def wsl_path(path):
    path = Path(path).resolve()
    return '/mnt/' + path.drive[0].lower() + path.as_posix()[2:]


def main():
    manifest = json.loads((POOL / 'pool-manifest.json').read_text())
    problems = []
    on_disk = {p.relative_to(POOL).as_posix() for p in POOL.rglob('*') if p.is_file()} - {'pool-manifest.json'}
    if on_disk != set(manifest['files']):
        problems.append({'extra_or_missing_files': sorted(on_disk ^ set(manifest['files']))[:10]})
    for relative, meta in manifest['files'].items():
        path = POOL / relative
        if path.stat().st_size != meta['size'] or sha256(path) != meta['sha256']:
            problems.append({'changed': relative})

    rows = [json.loads(line) for line in (POOL / 'tasks.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    ids = [r['instance_id'] for r in rows]
    configs = {name: json.loads((STAGE / name).read_text()) for name in ('bench_config.json', 'controls_config.json')
               if (STAGE / name).is_file()}
    if len(ids) != len(set(ids)) or ids != manifest['task_ids']:
        problems.append('tasks.jsonl ids differ from the manifest')
    for name, config in configs.items():
        if sorted(config['tasks']) != sorted(ids):
            problems.append(f'{name} task set differs from the pool')
    reserved = [r['instance_id'] for r in rows if is_heldout(r)]
    routes = bench_heldout.optional_json(POOL / 'env/task-environments.json')
    staged = json.loads((POOL / 'task-metadata.json').read_text())
    env_counts, metadata_files = Counter(), 0
    for r in rows:
        iid = r['instance_id']
        env = bench_heldout.task_environment(iid, routes)
        env_counts[env] += 1
        if not (POOL / 'env' / env / 'requirements.lock').is_file():
            problems.append({'missing_lock': iid})
        snapshot = POOL / 'snapshots' / f'{iid}.tgz'
        try:
            with tarfile.open(snapshot, 'r:gz') as archive:
                if archive.next() is None:
                    problems.append({'empty_snapshot': iid})
        except (OSError, tarfile.TarError) as error:
            problems.append({'bad_snapshot': iid, 'error': str(error)})
        if not staged.get(iid):
            problems.append({'missing_metadata': iid})
        for name, entry in staged.get(iid, {}).items():
            parts = name.split('/')
            blob = base64.b64decode(entry['base64'], validate=True)
            if len(parts) < 2 or not parts[0].endswith('.dist-info') or '..' in parts \
                    or hashlib.sha256(blob).hexdigest() != entry['sha256']:
                problems.append({'bad_metadata': iid, 'file': name})
            metadata_files += 1

    probe = subprocess.run(['wsl', '-e', 'bash', '-lc', f'{WSL_PYTHON} - {shlex.quote(wsl_path(POOL))} {shlex.quote(wsl_path(ROOT / "dev/kaggle-bench/dataset"))}'],
                           input=LINUX_PROBE, capture_output=True, text=True, timeout=600)
    try:
        linux = json.loads(probe.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        linux = {'error': probe.stderr[-1500:]}
    if linux.get('loaded') != len(ids) or linux.get('unique') != len(ids) or any(
            linux.get(k) for k in ('missing_fields', 'missing_locks', 'missing_snapshots')):
        problems.append({'linux_loader': linux})
    report = {'PASS': not problems and not reserved, 'tasks': len(ids), 'repos': len(manifest['counts_by_repo']),
              'counts_by_repo': manifest['counts_by_repo'], 'environments': dict(sorted(env_counts.items())),
              'task_environment_overrides': routes, 'metadata_files': metadata_files,
              'files_verified': len(manifest['files']), 'snapshot_bytes': manifest['snapshot_bytes'],
              'reserved_heldout_tasks': reserved, 'configs_checked': sorted(configs), 'linux_loader': linux,
              'problems': problems[:50], 'model_calls': 0, 'uploaded': False}
    (HERE / 'dry-run.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ('PASS', 'tasks', 'repos', 'files_verified', 'metadata_files')}))
    print(json.dumps(report['counts_by_repo']))
    print(json.dumps(linux))
    return 0 if report['PASS'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
