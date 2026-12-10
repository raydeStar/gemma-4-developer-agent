"""Kaggle 4xL4 LoRA RFT generation: the Colab generation queue (launch.py) for a subset of its bundles.

Split: Kaggle runs BUNDLES (default ['v5l-a']); Colab runs the rest (boot_generation.py BUNDLES=['v5l-b']).
v5l-a and v5l-b are byte-identical copies of submissions/v5l-bflimits, so the two halves are two independent
attempts per task. Generation only: no promotion, no upload, no retries.

Thin adapter around the attached launch dataset raydestar/gemma-lora-rft-20261016 (published from dataset-v2/):
  members.json / queue.json     frozen member hashes (checked, as launch.py does) and the generation config
  pool_fetch.py                 assemble() unchanged; its `fetch` reads the attached snapshot dataset
                                raydestar/gemma-lora-cpu-20261014 (inputs/snapshots/<iid>.tgz) from /kaggle/input,
                                so there are no per-file API downloads (429s). Every byte is still sha256-checked.
  setup_install.py              NOT run (PyPI/cu128/apt). offline_runtime.py from raydestar/gemma-offline-wheels-20261016
                                installs the competition wheelhouse as the starter does and pins uv to offline wheels
  run_bench.py, bench_main_gemma.py, bench_heldout.py   run unchanged
launch.py / setup_download.py are not used: they import google.colab and download what Kaggle mounts.
Offline: 4xL4 is granted only with the competition attached, which forces internet off. Nothing here or in what it
runs contacts an index: per-repo `uv pip sync` resolves from the offline wheel dataset (UV_OFFLINE, UV_FIND_LINKS).

Paths: the Colab code addresses /content/kaggle_input, /content/working, /content/py312, /content/lora-pool and
/content/heldout-runtime. /content/kaggle_input and /content/working are symlinks to the Kaggle mounts and to
/kaggle/working/<LABEL>/working, so no bench file is rewritten. Outputs (same tree as the Colab evidence
structural-evidence/<LABEL>/): /kaggle/working/<LABEL>/working/generation/{summary.json, groups/<iid>/...},
structural-generation.log, kaggle-run.json, progress.json, plus <LABEL>.zip. Group children save their summary
after every attempt, so a time cap or crash keeps every finished attempt.
Time: Kaggle ends a GPU session at 12 h. New attempts stop starting at ~595 min after session start, the run is
killed at 615 min if still going, and the script then exits 0 so Kaggle keeps /kaggle/working.
"""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import signal
import subprocess
import sys
import time
import traceback

# ------------------------------------------------------------------------------------------- operator parameters
BUNDLES = ['v5l-a']      # Kaggle half of the split. ['v5l-a', 'v5l-b'] runs the full staged queue.
GROUP_PARALLEL = None    # None keeps the staged 3 (3 concurrent task groups = 3 streams with one bundle).
SNAPSHOT_MODE = 'auto'   # 'copy' | 'symlink' | 'auto' (copy when the disk has room, else symlink into the mount)

LAUNCH_DATASET = 'raydestar/gemma-lora-rft-20261016'
SNAPSHOT_DATASET = 'raydestar/gemma-lora-cpu-20261014'
WHEELHOUSE_DATASET = 'metric/gemma-4-developer-agent-wheelhouse'
OFFLINE_DATASET = 'raydestar/gemma-offline-wheels-20261016'
OFFLINE_RUNTIME_SHA256 = 'def8ed16a08d18154db2c28f22359cd47744b273886d6c88f1c9eb4b348d9d6a'
MODEL_HANDLE = 'google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2'
PHASE = 'generation'
STAGED_BUNDLES = ('v5l-a', 'v5l-b')

SESSION_LIMIT_MIN = 720  # Kaggle GPU session limit; past it the session dies and output may be lost
KILL_AT_MIN = 615        # hard stop for the bench process, measured from script start (~10.25 h)
TAIL_MIN = 20            # an attempt started at the deadline: 8 min x time_scale 1.6 + 240 s tests + overhead
SERVER_SETUP_MIN = 30    # per-task envs (21 repo + 202 metadata) and vLLM TP=4 startup, before the bench clock starts
FINALIZE_MIN = 15        # capture, zip, Kaggle output save
MIN_BENCH_MIN = 60
SNAPSHOT_COPY_HEADROOM = 40 * 2 ** 30  # py312 (~10 GB), uv cache, repo envs, sandboxes

KI = Path('/kaggle/input')
CONTENT = Path('/content')
WORK = Path('/kaggle/working')


# ------------------------------------------------------------------------------------------- pure helpers (tested)
def label_for(bundles):
    return 'lora-rft-generation-' + '-'.join(bundles) + '-kaggle-l4-20261016'


def mount_candidates(input_root, handle):
    """Kaggle mounts an attached dataset at /kaggle/input/<slug> (classic) or /kaggle/input/datasets/<owner>/<slug>."""
    owner, slug = handle.split('/')
    return [Path(input_root) / 'datasets' / owner / slug, Path(input_root) / slug]


def locate(candidates, marker):
    hits = [Path(c) for c in candidates if (Path(c) / marker).exists()]
    if not hits:
        raise FileNotFoundError(f'Missing Kaggle input: none of {[str(c) for c in candidates]} contains {marker}')
    return hits[0]


def safe_parts(text):
    path = PurePosixPath(text)
    if not text or path.is_absolute() or any(p in ('', '.', '..') for p in path.parts) or '\\' in text:
        raise ValueError(f'Unsafe dataset path: {text!r}')
    return path.parts


def mounted_fetch(mounts, mode):
    """pool_fetch.assemble's `fetch(dataset, remote, destination)`, served from read-only /kaggle/input mounts.

    Kaggle mounts keep the dataset's own relative paths (inputs/snapshots/<iid>.tgz), so the manifest's remote
    path is looked up under the dataset's mount. assemble() verifies size and sha256 after every call.
    """
    if mode not in ('copy', 'symlink'):
        raise ValueError(f'Unknown snapshot mode {mode!r}')
    mounts = {name: Path(root) for name, root in mounts.items()}

    def fetch(dataset, remote, destination):
        if dataset not in mounts:
            raise KeyError(f'Snapshot dataset {dataset} is not attached to this kernel')
        source = mounts[dataset].joinpath(*safe_parts(remote))
        if not source.is_file():
            raise FileNotFoundError(f'{remote} not found in the {dataset} mount ({mounts[dataset]})')
        destination = Path(destination)
        if destination.exists() or destination.is_symlink():
            destination.unlink()
        if mode == 'symlink':
            destination.symlink_to(source)
        else:
            shutil.copyfile(source, destination)
    return fetch


def snapshot_mode(requested, free_bytes, snapshot_bytes):
    if requested != 'auto':
        return requested
    return 'copy' if free_bytes >= snapshot_bytes + SNAPSHOT_COPY_HEADROOM else 'symlink'


def bench_minutes(elapsed_min):
    """max_bench_minutes for a launch `elapsed_min` after script start.

    bench_main_gemma.py starts its deadline clock only after per-task envs are built and vLLM is up, so the
    allowance for that setup is subtracted here; new attempts then stop by KILL_AT_MIN - TAIL_MIN.
    """
    minutes = int(KILL_AT_MIN - TAIL_MIN - SERVER_SETUP_MIN - elapsed_min)
    if minutes < MIN_BENCH_MIN:
        raise RuntimeError(f'Only {minutes} bench minutes left after {elapsed_min:.0f} min of setup; not launching')
    return minutes


def select_config(queue, bundles, max_bench, group_parallel=None):
    """The staged generation config, restricted to `bundles`; everything else (tasks, order, task_parallel,
    concurrency, time_scale, model) stays as staged."""
    base = queue['configs'][PHASE]
    bundles = list(bundles)
    if not bundles or len(set(bundles)) != len(bundles) or not set(bundles) <= set(base['bundles']):
        raise ValueError(f'Bundles {bundles} must be a non-empty, duplicate-free subset of {base["bundles"]}')
    config = {**base, 'bundles': [b for b in base['bundles'] if b in bundles], 'max_bench_minutes': int(max_bench)}
    if group_parallel is not None:
        if int(group_parallel) < 1:
            raise ValueError('group_parallel must be >= 1')
        config['group_parallel'] = int(group_parallel)
    config['note'] = (base.get('note', '') + f' | Kaggle 4xL4 split run: bundles {config["bundles"]} only, '
                      f'group_parallel {config.get("group_parallel", 1)}, max_bench_minutes {config["max_bench_minutes"]}.')
    return config


def verify_members(directory):
    members = json.loads((Path(directory) / 'members.json').read_text())
    for name, digest in members.items():
        if hashlib.sha256((Path(directory) / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f'Launch dataset member changed: {name}')
    return members


def read_rows(out):
    rows = {}
    for path in [Path(out) / 'summary.json', *Path(out).glob('groups/*/summary.json')]:
        try:
            for row in json.loads(path.read_text()).get('runs', []):
                rows[(row['task'], row['bundle'])] = row
        except (FileNotFoundError, json.JSONDecodeError):
            pass
    return rows


def infrastructure(row):
    return bool(row.get('exception') or row.get('test_exit_code') == 2 or any(
        s in (row.get('test_output_tail') or '') for s in
        ('ConftestImportFailure', 'ImportError while loading conftest', 'ERROR collecting')))


def tally(rows, config):
    expected = {(t, b) for t in config['tasks'] for b in config['bundles']}
    attempted = {k: r for k, r in rows.items() if k in expected and not r.get('skipped')}
    return {'expected': len(expected), 'returned': len(rows), 'attempted': len(attempted),
            'skipped_time_cap': sum(1 for r in rows.values() if r.get('skipped')),
            'missing': len(expected - set(rows)),
            'resolved': {b: sum(1 for (t, bb), r in attempted.items() if bb == b and r.get('resolved') is True)
                         for b in config['bundles']},
            'infrastructure_rows': sum(1 for r in attempted.values() if infrastructure(r))}


# ------------------------------------------------------------------------------------------- the run
def sh(cmd, timeout=120):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    return (r.stdout + r.stderr).strip()


def main():
    start = time.monotonic()
    elapsed = lambda: (time.monotonic() - start) / 60
    assert KILL_AT_MIN + FINALIZE_MIN + 60 <= SESSION_LIMIT_MIN, 'Caps do not leave an hour of session margin'
    label = label_for(BUNDLES)
    evid = WORK / label
    evid.mkdir(parents=True, exist_ok=False)  # one attempt per session; never overwrite
    (evid / 'structural-attempt.json').write_text(json.dumps({'label': label, 'started': time.time()}))
    record = {'label': label, 'started_unix': time.time(), 'bundles': BUNDLES, 'launch_dataset': LAUNCH_DATASET,
              'snapshot_dataset': SNAPSHOT_DATASET}

    def save():
        (evid / 'kaggle-run.json').write_text(json.dumps(record, indent=2, default=str))

    try:
        gpu = sh('nvidia-smi --query-gpu=name,memory.total --format=csv,noheader')
        record['gpu'] = gpu
        record['host'] = {'python': sys.version, 'executable': sys.executable, 'nproc': sh('nproc'),
                          'disk': sh('df -h / /kaggle/working /tmp'), 'mem': sh('free -g'),
                          'python312': sh('command -v python3.12; python3.12 -c "import ensurepip" && echo ensurepip-ok'),
                          'input_listing': sh('ls /kaggle/input /kaggle/input/* /kaggle/input/datasets/* 2>&1 | head -60')}
        save()
        print('GPU', gpu, flush=True)
        assert len(gpu.splitlines()) == 4 and all('L4' in line for line in gpu.splitlines()), 'Expected 4x NVIDIA L4'

        # ---------------------------------------------------------------- inputs (before any GPU-heavy step)
        launch_src = locate(mount_candidates(KI, LAUNCH_DATASET), 'queue.json')
        record['members_sha256'] = verify_members(launch_src)
        queue = json.loads((launch_src / 'queue.json').read_text())
        assert queue['phases'] == [PHASE] and json.loads((launch_src / 'bench_config.json').read_text()) == \
            queue['configs'][PHASE], 'Staged queue and bench_config disagree'
        assert queue['configs'][PHASE].get('model_handle') == MODEL_HANDLE
        snap_src = locate(mount_candidates(KI, SNAPSHOT_DATASET), 'inputs/snapshots')
        wheel_src = next((c for c in mount_candidates(KI, WHEELHOUSE_DATASET) if list(c.rglob('*.whl'))), None)
        assert wheel_src, 'Wheelhouse not attached'
        model_src = locate([KI / 'models' / MODEL_HANDLE, KI / 'models' / MODEL_HANDLE.replace('/other/', '/Other/')],
                           'config.json')
        offline_src = locate(mount_candidates(KI, OFFLINE_DATASET), 'wheels-manifest.json')
        runtime_sha = hashlib.sha256((offline_src / 'offline_runtime.py').read_bytes()).hexdigest()
        assert runtime_sha == OFFLINE_RUNTIME_SHA256, 'offline_runtime.py differs from the reviewed version'
        sys.path.insert(0, str(offline_src))
        import offline_runtime
        record['mounts'] = {'launch': str(launch_src), 'snapshots': str(snap_src), 'wheelhouse': str(wheel_src),
                            'model': str(model_src), 'offline_wheels': str(offline_src)}
        save()

        K = CONTENT / 'kaggle_input'
        pool_dir = Path(queue['configs'][PHASE]['heldout_dir'])
        for path in (K, CONTENT / 'working', CONTENT / 'py312', CONTENT / 'cpython', CONTENT / 'heldout-runtime', pool_dir):
            assert not path.exists() and not path.is_symlink(), f'{path} already exists; not a fresh session'
        (evid / 'working').mkdir()
        # Bench code is linked unchanged (as on Colab): the harness-only /content/py312 that offline_runtime.setup
        # builds gives bench_heldout the same base layout Colab had (v3/v4 lessons in offline_runtime's docstring).
        links = {K / 'datasets' / LAUNCH_DATASET: launch_src, K / 'datasets' / WHEELHOUSE_DATASET: wheel_src,
                 K / 'models' / MODEL_HANDLE: model_src, CONTENT / 'working': evid / 'working'}
        for link, target in links.items():
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(target, target_is_directory=True)
        record['layout'] = {str(k): str(v) for k, v in links.items()}

        # Pool: the hash-checked staged assembler, fed from the snapshot mount instead of per-file API downloads.
        sys.path.insert(0, str(launch_src))
        import bench_heldout
        import pool_fetch
        manifest = json.loads((launch_src / pool_fetch.flat_name(pool_fetch.MANIFEST)).read_text())
        remote_sets = {spec['dataset'] for spec in manifest['remote_snapshots'].values()}
        assert remote_sets == {SNAPSHOT_DATASET}, f'Manifest needs datasets {remote_sets}'
        pool_dir.parent.mkdir(parents=True, exist_ok=True)
        mode = snapshot_mode(SNAPSHOT_MODE, shutil.disk_usage(pool_dir.parent).free, manifest['snapshot_bytes'])
        record['snapshot_mode'] = mode
        t0 = time.monotonic()
        pool_fetch.assemble(launch_src, pool_dir, fetch=mounted_fetch({SNAPSHOT_DATASET: snap_src}, mode),
                            workers=4, attempts=2, pause=0, log=lambda m: print(m, flush=True))
        record['pool_minutes'] = round((time.monotonic() - t0) / 60, 1)
        cfg = queue['configs'][PHASE]
        data = bench_heldout.data_directory(cfg, K)
        assert data == pool_dir, (data, pool_dir)
        routes = bench_heldout.optional_json(data / 'env' / 'task-environments.json')
        required = [data / 'workspace_sitecustomize.py', data / 'task-metadata.json']
        required += [data / 'env' / bench_heldout.task_environment(i, routes) / 'requirements.lock' for i in cfg['tasks']]
        required += [data / 'snapshots' / (iid + '.tgz') for iid in cfg['tasks']]
        missing = [str(p) for p in required if not p.is_file()]
        assert not missing, f'Incomplete pool tree: {missing[:5]}'
        save()

        # ---------------------------------------------------------------- install (offline; replaces setup_install.py)
        record['ensurepip_present'] = 'ensurepip-ok' in record['host']['python312']
        print('SETUP offline_runtime (competition wheelhouse + offline wheels; no network)', flush=True)
        t0 = time.monotonic()
        python = offline_runtime.setup(wheel_src, offline_src, CONTENT / 'working', content=CONTENT)
        record['install_minutes'] = round((time.monotonic() - t0) / 60, 1)
        record['bench_python'] = python
        save()

        # ---------------------------------------------------------------- generation (launch.py's loop, Kaggle caps)
        config = select_config(queue, BUNDLES, bench_minutes(elapsed()), GROUP_PARALLEL)
        record['config'] = {k: v for k, v in config.items() if k != 'tasks'}
        record['launched_at_minute'] = round(elapsed(), 1)
        shutil.copy2(launch_src / 'run_bench.py', CONTENT / 'run_structural_bench.py')
        cfgpath = CONTENT / (PHASE + '-config.json')
        cfgpath.write_text(json.dumps(config, indent=2))
        shutil.copy2(cfgpath, evid / cfgpath.name)
        out = CONTENT / 'working' / PHASE
        assert not out.exists(), 'Never overwrite an attempted phase'
        # Fail fast, before vLLM: build the 21 repo + 202 task envs as bench_main_gemma.py will (it reuses them)
        # and import the engine in every one of them.
        try:
            t0 = time.monotonic()
            offline_runtime.prepare_and_smoke(python, K / 'datasets' / LAUNCH_DATASET, pool_dir, cfgpath,
                                              config.get('heldout_work', '/content/heldout-runtime'),
                                              evid / 'env-smoke.json', log=lambda m: print(m, flush=True))
            record['env_smoke_minutes'] = round((time.monotonic() - t0) / 60, 1)
        except Exception as exc:
            record['env_smoke_error'] = str(exc)[-3000:]
            raise
        env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
        env.update(GEMMA_BENCH_CONFIG=str(cfgpath), GEMMA_BENCH_OUT=str(out), GEMMA_BENCH_INPUT_ROOT=str(K),
                   GEMMA_BENCH_AGENTS=str(out / 'agents'))
        save()
        print('PHASE_START', PHASE, config['bundles'], len(config['tasks']), 'tasks; task_parallel',
              config.get('task_parallel'), 'concurrency', config.get('concurrency'), 'group_parallel',
              config.get('group_parallel'), 'time_scale', config.get('time_scale'), 'max_bench_minutes',
              config['max_bench_minutes'], flush=True)
        cutoff = False
        with open(evid / ('structural-' + PHASE + '.log'), 'w') as log:
            proc = subprocess.Popen([python, '-u', str(CONTENT / 'run_structural_bench.py'), label, LAUNCH_DATASET,
                                     LAUNCH_DATASET], stdout=log, stderr=subprocess.STDOUT, env=env,
                                    start_new_session=True)
            last = 0
            while proc.poll() is None:
                time.sleep(30)
                if elapsed() > KILL_AT_MIN:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()
                    cutoff = True
                    (evid / 'cutoff.json').write_text(json.dumps({'phase': PHASE, 'state': 'INCOMPLETE',
                                                                  'minute': round(elapsed(), 1)}))
                    break
                if time.monotonic() - last > 300:
                    last = time.monotonic()
                    progress = dict(tally(read_rows(out), config), minute=round(elapsed()))
                    (evid / 'progress.json').write_text(json.dumps(progress, indent=2))
                    print('PROGRESS', json.dumps(progress), flush=True)
        result = dict(tally(read_rows(out), config), returncode=proc.returncode, cutoff=cutoff,
                      minutes_since_start=round(elapsed(), 1))
        record['phase_result'] = result
        if proc.returncode or cutoff or result['infrastructure_rows']:
            record['verdict'] = 'INCOMPLETE_OR_INFRASTRUCTURE'
        elif result['missing'] or result['skipped_time_cap']:
            record['verdict'] = 'PARTIAL_TIME_CAP'  # volume run: unstarted rows are recorded, not retried
        else:
            record['verdict'] = 'COMPLETE_AWAITING_READOUT'
        print('PHASE_END', json.dumps(result), flush=True)
    except BaseException:
        record['verdict'] = 'ENV_SMOKE_FAILED' if 'env_smoke_error' in record else 'ERROR'
        (evid / 'error.txt').write_text(traceback.format_exc())
        traceback.print_exc()
    finally:
        record['finished_unix'] = time.time()
        record['session_minutes'] = round(elapsed(), 1)
        save()
        try:
            shutil.make_archive(str(WORK / label), 'zip', evid)
        except Exception as exc:
            print('zip failed', exc, flush=True)
        print('VERDICT', record.get('verdict'), record.get('session_minutes'), 'min', flush=True)
        # Exit 0 so Kaggle keeps the output; kaggle-run.json carries success or failure.


if __name__ == '__main__':
    main()
