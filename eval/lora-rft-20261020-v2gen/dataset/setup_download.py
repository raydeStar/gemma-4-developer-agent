import csv, glob, io, json, os, shutil, subprocess, sys, zipfile
from pathlib import Path, PurePosixPath
from google.colab import userdata
for k in ():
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
assert (K / 'datasets' / BENCH_DATASET / 'bench_config.json').is_file()
if CONFIG_OVERRIDE:
    (K / 'datasets' / BENCH_DATASET / 'bench_config.json').write_text(json.dumps(CONFIG_OVERRIDE, indent=2))
cfg = json.loads((K / 'datasets' / BENCH_DATASET / 'bench_config.json').read_text())
if cfg.get('task_source', 'competition') == 'heldout':
    # LoRA training pool (2026-10-16): small files from this dataset, snapshots one file at a time, all hash-checked.
    code_root = K / 'datasets' / BENCH_DATASET
    sys.path.insert(0, str(code_root))
    import bench_heldout, pool_fetch
    pool_dir = Path(cfg['heldout_dir'])
    if not (pool_dir / 'tasks.jsonl').is_file():
        pool_fetch.assemble(code_root, pool_dir)
    data = bench_heldout.data_directory(cfg, K)
    assert data == pool_dir, (data, pool_dir)
    required = [data / 'workspace_sitecustomize.py', data / 'task-metadata.json']
    routes = bench_heldout.optional_json(data / 'env' / 'task-environments.json')
    required += [data / 'env' / bench_heldout.task_environment(i, routes) / 'requirements.lock' for i in cfg['tasks']]
    required += [data / 'snapshots' / (iid + '.tgz') for iid in cfg['tasks']]
    assert all(path.is_file() for path in required), 'Incomplete pool tree; stop before model download'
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