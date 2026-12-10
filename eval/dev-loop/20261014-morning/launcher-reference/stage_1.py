import csv, glob, io, json, os, shutil, subprocess, sys, zipfile
from pathlib import Path, PurePosixPath
from google.colab import userdata
for k in ('KAGGLE_API_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY'):
    try:
        if userdata.get(k):
            os.environ[k] = userdata.get(k)
    except Exception:
        pass
assert os.environ.get('KAGGLE_API_TOKEN') or os.environ.get('KAGGLE_KEY'), 'add KAGGLE_API_TOKEN in Colab Secrets'
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-U', 'kaggle'], check=True)

# Colab mounts its own read-only /kaggle/input (2026-10-10), so the Kaggle layout is rebuilt under /content/kaggle_input
# and run_bench.py points bench_main_gemma.py's /kaggle/... paths there.
K = Path('/content/kaggle_input')
def unzip_all(dest):
    for z in list(dest.glob('*.zip')):
        zipfile.ZipFile(z).extractall(dest)
        z.unlink()

def kdl(args, dest):
    dest.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(['kaggle', *args, '-p', str(dest)], capture_output=True, text=True)
    ok = r.returncode == 0 and '404 Client Error' not in r.stdout + r.stderr
    if not ok and args[:2] == ['datasets', 'download']:
        # Some datasets 404 on the whole-archive download (the official wheelhouse, 2026-10-10) while single files work.
        slug = args[2]
        listing = subprocess.run(['kaggle', 'datasets', 'files', slug, '--csv', '--page-size', '200'],
                                 capture_output=True, text=True)
        assert listing.returncode == 0, listing.stderr[-500:]
        assert 'Next Page' not in listing.stdout, 'Dataset listing is incomplete; do not download a partial tree'
        rows = list(csv.DictReader(io.StringIO(listing.stdout)))
        assert rows and len(rows) < 200, 'Dataset listing may be incomplete'
        names = [row['name'] for row in rows]
        assert len(names) == len(set(names)), 'Duplicate dataset paths'
        for row in rows:
            name = row['name']
            relative = PurePosixPath(name)
            assert name and not relative.is_absolute() and '..' not in relative.parts and chr(92) not in name, name
            target = dest.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            # Kaggle saves only the basename. Give each file its own parent; four locks are not one lock.
            rf = subprocess.run(['kaggle', 'datasets', 'download', slug, '-f', name, '-p', str(target.parent), '-q'],
                                capture_output=True, text=True)
            assert rf.returncode == 0 and '404 Client Error' not in rf.stdout + rf.stderr, (name, rf.stdout[-300:], rf.stderr[-300:])
            assert target.is_file() and target.stat().st_size == int(row['size']), ('Missing or incomplete download', name)
        ok = bool(names)
    unzip_all(dest)
    print(' '.join(args[:5]), '->', dest, 'ok' if ok else 'FAILED', r.stderr[-300:], flush=True)
    assert ok, r.stdout[-800:]
    return dest

# The bench config selects the task source before downloading the large competition input.
kdl(['datasets', 'download', BENCH_DATASET], K / 'datasets' / BENCH_DATASET)
if CONFIG_OVERRIDE:
    (K / 'datasets' / BENCH_DATASET / 'bench_config.json').write_text(json.dumps(CONFIG_OVERRIDE, indent=2))
cfg = json.loads((K / 'datasets' / BENCH_DATASET / 'bench_config.json').read_text())
if cfg.get('task_source', 'competition') == 'heldout':
    heldout_root = kdl(['datasets', 'download', HELDOUT_DATASET], K / 'datasets' / HELDOUT_DATASET)
    code_root = K / 'datasets' / BENCH_DATASET
    sys.path.insert(0, str(code_root if (code_root / 'bench_heldout.py').exists() else heldout_root))
    import bench_heldout
    data = bench_heldout.data_directory(cfg, K)
    required = [data / 'workspace_sitecustomize.py']
    required += [data / 'env' / prefix / 'requirements.lock' for prefix in sorted(set(i.split('_')[0] for i in cfg['tasks']))]
    required += [data / 'snapshots' / (iid + '.tgz') for iid in cfg['tasks']]
    assert all(path.is_file() for path in required), 'Incomplete held-out tree; stop before model download'
elif not (K / 'competitions/gemma-4-developer-agent/tasks.jsonl').exists():  # 20 GB
    kdl(['competitions', 'download', '-c', 'gemma-4-developer-agent'], K / 'competitions/gemma-4-developer-agent')
if not list((K / 'datasets/metric/gemma-4-developer-agent-wheelhouse').rglob('*.whl')):
    kdl(['datasets', 'download', 'metric/gemma-4-developer-agent-wheelhouse'], K / 'datasets/metric/gemma-4-developer-agent-wheelhouse')
if WITH_ADAPTERS:
    kdl(['datasets', 'download', 'raydestar/gemma-lora-adapters'], K / 'datasets/raydestar/gemma-lora-adapters')
model_handle = cfg.get('model_handle', 'google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2')
allowed_handles = {'google/gemma-4/other/gemma-4-' + size + '-it-qat-w4a16-ct/2'
                   for size in ('31b', '12b', 'e4b', 'e2b')}
assert model_handle in allowed_handles, 'Use a pinned, supported competition model handle'
if not list((K / 'models' / model_handle).rglob('config.json')):
    kdl(['models', 'instances', 'versions', 'download', model_handle, '--untar'], K / 'models' / model_handle)
Path('/content/working').mkdir(exist_ok=True)
if CONFIG_OVERRIDE:
    (K / 'datasets' / BENCH_DATASET / 'bench_config.json').write_text(json.dumps(CONFIG_OVERRIDE, indent=2))
cfg = json.loads((K / 'datasets' / BENCH_DATASET / 'bench_config.json').read_text())
print('bundles', cfg['bundles'], 'tasks', len(cfg['tasks']), 'concurrency', cfg.get('concurrency'), 'time_scale', cfg.get('time_scale'))
!du -sh /content/kaggle_input/*/* | sort -h | tail -6
import hashlib
for name, expected in {'bench_config.json': 'cc4cc40e069bd759ac719a777f779a36e97a0ea2d0803fbcf29e846d5943d5fe', 'bench_entry_gemma.py': 'b010bb0ad5b2e09c58e41760c973c8ceed5aa35508671e72c73df5ffad79af55', 'bench_heldout.py': 'b1546d89bc40399d82fe68e554d74f718b8f607bde1220a4aee12087742b0f32', 'bench_main_gemma.py': '5abbe199925400715ee9187d633473e37cb43d9d92f21c4a0ceb4d9c83703607', 'kaggle_image_overrides.txt': '750589f0bbb6609a5518b47577e5c5600b818b26d73de16fe6f434a6093463b4', 'v4-editguard-12b-day20261013__agent.yaml': '3e42819b2f6d551982598ef8c241e68887ef1379d353dedfbca0d3678a6f4260', 'v4-editguard-12b-day20261013__configs-SLASH-sampling.yaml': '571a934e89911734927533f1d36cbcc7b8d493592febe63b217e911cf7ed4926', 'v4-editguard-12b-day20261013__DERIVED_FROM.md': '8e3ca27c00defcd0111b6e0221912fa0fd8903a3d1ab85bf6c5664c2ac57b363', 'v4-editguard-12b-day20261013__eval_config.yaml': '3e89e9c6cf3f7c3620b37eba728de2d0055439d69a09aa5fa0ec7d2678297aae', 'v4-editguard-12b-day20261013__prompts-SLASH-system.md': 'ac44d015b2b265ad4f7bf7969a4734a20174e4d80d669f4c3523e072ce9c4b9a', 'v4-editguard-12b-day20261013__skills-SLASH-verify-fix-SLASH-scripts-SLASH-diffcheck.py': '8eb4b1ca27b81c9e630386226bba306003552b57a4fe28fb1b3cd7063c61dd99', 'v4-editguard-12b-day20261013__skills-SLASH-verify-fix-SLASH-SKILL.md': '7fd7aff942f26b6d7387e5e17cbc1e998fd09682f3c25a19054644715548c647'}.items():
    assert hashlib.sha256((K/'datasets'/BENCH_DATASET/name).read_bytes()).hexdigest() == expected, name
