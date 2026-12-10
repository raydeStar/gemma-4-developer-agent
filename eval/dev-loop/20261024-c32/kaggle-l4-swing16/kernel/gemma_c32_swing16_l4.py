"""Kaggle 4xL4 held-out bench, c32 swing16 run (2026-10-24): the c32-vs-v2 queue filtered to the 16 swing tasks
(SWING16), with TIME_SCALE_L4 = 0.75 (0.61 x measured 1.237 L4 per-call ratio). Otherwise identical to
eval/dev-loop/20261024-c32/kaggle-l4/kernel and eval/kaggle-heldout-bench/kernel.

Thin Kaggle adapter around the files in the attached bench dataset (raydestar/gemma-day-20261014):
  members.json / queue.json  - frozen queue and member hashes (checked, as launch.py does)
  setup_install.py           - NOT run: it builds a venv from PyPI/cu128 and apt. offline_runtime.py from the attached
                               raydestar/gemma-offline-wheels-20261016 replaces it (see Offline below)
  run_bench.py               - copied and run unchanged (stall watchdog + bench_main_gemma.py in heldout mode)
  bench_main_gemma.py / bench_heldout.py - unchanged

Colab's launch.py / setup_download.py are not used: they import google.colab and download inputs that Kaggle
mounts. Their Kaggle equivalents are here: input layout, heldout completeness check, execution cap, verdict.

The Colab code addresses /content/kaggle_input, /content/working, /content/py312 and /content/heldout-runtime.
This script builds /content with symlinks to the Kaggle mounts, so no bench file needs path rewriting.
Outputs land in /kaggle/working/<label>/ (pull with `kaggle kernels output`).
No retries; an infrastructure failure is recorded in verdict.json, not repaired.

Offline (2026-10-16): Kaggle grants 4xL4 only to kernels attached to the competition, and those run with internet
off. offline_runtime.setup installs the competition wheelhouse into the image's Python exactly as the starter does,
uv/py-spy from the offline wheel dataset, and pins uv to that dataset (UV_OFFLINE, UV_FIND_LINKS) so
bench_heldout's per-repo `uv pip sync` of env/<repo>/requirements.lock never reaches for an index.
"""
import glob
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import traceback

START = time.monotonic()
BENCH_DATASET = 'raydestar/gemma-day-20261014'
HELDOUT_DATASET = 'raydestar/gemma-heldout'
OFFLINE_DATASET = 'raydestar/gemma-offline-wheels-20261016'
OFFLINE_RUNTIME_SHA256 = 'def8ed16a08d18154db2c28f22359cd47744b273886d6c88f1c9eb4b348d9d6a'
WHEELHOUSE_DATASET = 'metric/gemma-4-developer-agent-wheelhouse'
MODEL_HANDLE = 'google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2'
TIME_SCALE_L4 = 0.75
SWING16 = ['marshmallow_1524', 'pydicom_1000', 'marshmallow_1702', 'pvlib_1154', 'marshmallow_1810', 'pydicom_1050', 'pvlib_1165', 'pvlib_1193', 'sqlfluff_2998', 'pydicom_800', 'pvlib_1349', 'pvlib_1606', 'sqlfluff_4151', 'pvlib_1707', 'pydicom_965', 'sqlfluff_4834']
KAGGLE_SESSION_MINUTES = 12 * 60  # Kaggle's GPU session limit; the queue's own cap must sit well inside it

KI = Path('/kaggle/input')
CONTENT = Path('/content')
WORK = Path('/kaggle/working')


def sh(cmd, timeout=120):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    return (r.stdout + r.stderr).strip()


def locate(candidates, marker):
    hits = [Path(c) for c in candidates if (Path(c) / marker).exists()]
    assert len(hits) >= 1, f'Missing Kaggle input: none of {candidates} contains {marker}'
    return hits[0]


# ---------------------------------------------------------------- inputs (before any GPU-heavy step)
owner, slug = BENCH_DATASET.split('/')
bench_src = locate([KI / 'datasets' / BENCH_DATASET, KI / slug], 'queue.json')
queue = json.loads((bench_src / 'queue.json').read_text())
phases = queue['phases']
LABEL = 'kaggle-l4-' + '-vs-'.join(queue['configs'][phases[0]]['bundles'])
EVID = WORK / LABEL
EVID.mkdir(parents=True, exist_ok=False)  # one attempt per session; never overwrite
record = {'label': LABEL, 'started_unix': time.time(), 'bench_dataset': BENCH_DATASET, 'phases': phases}


def save_record():
    (EVID / 'kaggle-run.json').write_text(json.dumps(record, indent=2, default=str))


try:
    gpu = sh('nvidia-smi --query-gpu=name,memory.total --format=csv,noheader')
    record['gpu'] = gpu
    record['host'] = {'python': sys.version, 'executable': sys.executable, 'nproc': sh('nproc'),
                      'disk': sh('df -h / /kaggle/working /tmp'), 'mem': sh('free -g'),
                      'python312': sh('command -v python3.12; python3.12 -c "import ensurepip" && echo ensurepip-ok'),
                      'input_listing': sh('ls /kaggle/input /kaggle/input/* 2>&1 | head -40')}
    save_record()
    print('GPU', gpu, flush=True)
    assert len(gpu.splitlines()) == 4 and all('L4' in line for line in gpu.splitlines()), 'Expected 4x NVIDIA L4'

    # Frozen members protect against a dataset version that drifted from its own manifest (as launch.py).
    members = json.loads((bench_src / 'members.json').read_text())
    for name, digest in members.items():
        assert hashlib.sha256((bench_src / name).read_bytes()).hexdigest() == digest, name
    record['members_sha256'] = members
    assert queue['execution_cap_minutes'] + 60 < KAGGLE_SESSION_MINUTES, 'Queue cap does not fit a Kaggle session'

    heldout_src = locate([KI / 'datasets' / HELDOUT_DATASET, KI / HELDOUT_DATASET.split('/')[1]], 'heldout')
    wheel_src = KI / 'datasets' / WHEELHOUSE_DATASET
    if not list(wheel_src.rglob('*.whl')):
        wheel_src = locate([KI / WHEELHOUSE_DATASET.split('/')[1]], '.')
    assert list(wheel_src.rglob('*.whl')), 'Wheelhouse not attached'
    model_src = locate([KI / 'models' / MODEL_HANDLE, KI / 'models' / MODEL_HANDLE.replace('/other/', '/Other/')],
                       'config.json')
    offline_src = locate([KI / 'datasets' / OFFLINE_DATASET, KI / OFFLINE_DATASET.split('/')[1]],
                         'wheels-manifest.json')
    runtime_sha = hashlib.sha256((offline_src / 'offline_runtime.py').read_bytes()).hexdigest()
    assert runtime_sha == OFFLINE_RUNTIME_SHA256, 'offline_runtime.py differs from the reviewed version'
    sys.path.insert(0, str(offline_src))
    import offline_runtime

    # The Colab layout, as symlinks to Kaggle's read-only mounts.
    K = CONTENT / 'kaggle_input'
    for path in (K, CONTENT / 'working', CONTENT / 'py312', CONTENT / 'cpython', CONTENT / 'heldout-runtime'):
        assert not path.exists() and not path.is_symlink(), f'{path} already exists; not a fresh session'
    # Bench code is linked unchanged (as on Colab): the harness-only /content/py312 that offline_runtime.setup builds
    # gives bench_heldout the same base layout Colab had (v3/v4 lessons in offline_runtime's docstring).
    links = {K / 'datasets' / BENCH_DATASET: bench_src, K / 'datasets' / HELDOUT_DATASET: heldout_src,
             K / 'datasets' / WHEELHOUSE_DATASET: wheel_src, K / 'models' / MODEL_HANDLE: model_src,
             CONTENT / 'working': EVID / 'working'}
    (EVID / 'working').mkdir()
    for link, target in links.items():
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target, target_is_directory=True)
    record['layout'] = {str(k): str(v) for k, v in links.items()}
    save_record()

    # Held-out completeness, before the 10-minute install (setup_download.py's check).
    sys.path.insert(0, str(bench_src))
    import bench_heldout
    data = bench_heldout.data_directory(json.loads((bench_src / 'bench_config.json').read_text()), K)
    tasks = queue.get('full54_tasks') or sorted({t for p in phases for t in queue['configs'][p]['tasks']})
    required = [data / 'workspace_sitecustomize.py']
    required += [data / 'env' / prefix / 'requirements.lock' for prefix in sorted({i.split('_')[0] for i in tasks})]
    required += [data / 'snapshots' / (iid + '.tgz') for iid in tasks]
    missing = [str(p) for p in required if not p.is_file()]
    assert not missing, f'Incomplete held-out tree: {missing[:5]}'
    record['heldout_data'] = str(data)

    # ------------------------------------------------------------ install (offline; replaces setup_install.py)
    record['ensurepip_present'] = 'ensurepip-ok' in record['host']['python312']
    print('SETUP offline_runtime (competition wheelhouse + offline wheels; no network)', flush=True)
    t0 = time.monotonic()
    PY = offline_runtime.setup(wheel_src, offline_src, CONTENT / 'working', content=CONTENT)
    record['install_minutes'] = round((time.monotonic() - t0) / 60, 1)
    record['bench_python'] = PY
    save_record()

    # ------------------------------------------------------------ phases (launch.py's loop, Kaggle caps)
    shutil.copy2(bench_src / 'run_bench.py', CONTENT / 'run_structural_bench.py')
    cap_seconds = queue['execution_cap_minutes'] * 60
    record['phase_results'] = {}
    for phase in phases:
        config = dict(queue['configs'][phase])
        # 2026-10-24 c32 replicate: launch.py's per-GPU selector is not used on Kaggle, and the queue's static 0.61 is
        # the A100-40 calibration. 4xL4 with 2 concurrent arms ran 1.40x the A100 bench per task (R7: budget-fit
        # 5.20 vs 3.71 min), so 0.61 x 1.40 = 0.85 is the L4 estimate. screen_report's per-call latency checks it.
        config.pop('time_scale_by_gpu', None)
        config['time_scale'] = TIME_SCALE_L4
        config['note'] = config.get('note', '') + ' | Kaggle 4xL4 override time_scale %s (0.61 x 1.237 measured)' % TIME_SCALE_L4
        # swing16 panel: v2's swing tasks + marshmallow_1702 (eval/dev-loop/20261024-c32/swing16.json), queue order kept
        config['tasks'] = [t for t in config['tasks'] if t in set(SWING16)]
        assert len(config['tasks']) == 16, config['tasks']
        config['note'] += ' | swing16 panel'
        assert config.get('task_source') == 'heldout' and config.get('model_handle', MODEL_HANDLE) == MODEL_HANDLE
        cfgpath = CONTENT / (phase + '-config.json')
        cfgpath.write_text(json.dumps(config, indent=2))
        shutil.copy2(cfgpath, EVID / cfgpath.name)
        out = CONTENT / 'working' / phase
        assert not out.exists(), 'Never overwrite an attempted phase'
        # Fail fast, before vLLM: build the task envs as bench_main_gemma.py will (it reuses them) and import the
        # engine in every one of them.
        try:
            t0 = time.monotonic()
            offline_runtime.prepare_and_smoke(PY, K / 'datasets' / BENCH_DATASET, data, cfgpath,
                                              config.get('heldout_work', '/content/heldout-runtime'),
                                              EVID / ('env-smoke-' + phase + '.json'),
                                              log=lambda m: print(m, flush=True))
            record['env_smoke_minutes'] = round((time.monotonic() - t0) / 60, 1)
        except Exception as exc:
            record['env_smoke_error'] = str(exc)[-3000:]
            raise
        save_record()
        env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
        env.update(GEMMA_BENCH_CONFIG=str(cfgpath), GEMMA_BENCH_OUT=str(out),
                   GEMMA_BENCH_INPUT_ROOT=str(K), GEMMA_BENCH_AGENTS=str(out / 'agents'))
        print('PHASE_START', phase, config['bundles'], len(config['tasks']), 'concurrency', config.get('concurrency'),
              'task_parallel', config.get('task_parallel'), 'time_scale', config.get('time_scale'), flush=True)
        cutoff = False
        with open(EVID / ('structural-' + phase + '.log'), 'w') as log:
            proc = subprocess.Popen([PY, '-u', str(CONTENT / 'run_structural_bench.py'), LABEL, BENCH_DATASET,
                                     HELDOUT_DATASET], stdout=log, stderr=subprocess.STDOUT, env=env,
                                    start_new_session=True)
            last = 0
            while proc.poll() is None:
                time.sleep(30)
                if time.monotonic() - START > cap_seconds:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()
                    cutoff = True
                    (EVID / 'cutoff.json').write_text(json.dumps({'phase': phase, 'state': 'INCOMPLETE'}))
                    break
                if time.monotonic() - last > 300:
                    last = time.monotonic()
                    rows = []
                    for p in [out / 'summary.json', *out.glob('groups/*/summary.json')]:
                        try:
                            rows += json.loads(p.read_text()).get('runs', [])
                        except (FileNotFoundError, json.JSONDecodeError):
                            pass
                    seen = {(r['task'], r['bundle']): r for r in rows}
                    print('PROGRESS', phase, round((time.monotonic() - START) / 60), 'min', json.dumps({
                        'returned': len(seen), 'resolved': sum(r.get('resolved') is True for r in seen.values()),
                        'exceptions': sum(bool(r.get('exception')) for r in seen.values())}), flush=True)
        rows = {}
        for p in [out / 'summary.json', *out.glob('groups/*/summary.json')]:
            try:
                rows.update({(r['task'], r['bundle']): r for r in json.loads(p.read_text()).get('runs', [])})
            except (FileNotFoundError, json.JSONDecodeError):
                pass
        expected = {(t, b) for t in config['tasks'] for b in config['bundles']}
        bad = [r for r in rows.values() if r.get('exception') or r.get('skipped') or r.get('test_exit_code') == 2
               or any(s in (r.get('test_output_tail') or '') for s in
                      ('ConftestImportFailure', 'ImportError while loading conftest', 'ERROR collecting'))]
        result = {'returncode': proc.returncode, 'cutoff': cutoff, 'rows': len(rows),
                  'complete': set(rows) == expected, 'infrastructure_rows': len(bad),
                  'resolved': {b: sum(1 for (t, bb), r in rows.items() if bb == b and r.get('resolved') is True)
                               for b in config['bundles']},
                  'minutes_since_start': round((time.monotonic() - START) / 60, 1)}
        record['phase_results'][phase] = result
        save_record()
        print('PHASE_END', phase, json.dumps(result), flush=True)
        if proc.returncode or cutoff or not result['complete'] or bad:
            record['verdict'] = f'{phase}: incomplete/infrastructure result; later phases not launched'
            break
    else:
        record['verdict'] = 'COMPLETE_AWAITING_READOUT'
except BaseException:
    record['verdict'] = 'ENV_SMOKE_FAILED' if 'env_smoke_error' in record else 'ERROR'
    (EVID / 'error.txt').write_text(traceback.format_exc())
    traceback.print_exc()
finally:
    record['finished_unix'] = time.time()
    record['session_minutes'] = round((time.monotonic() - START) / 60, 1)
    save_record()
    try:
        shutil.make_archive(str(WORK / LABEL), 'zip', EVID)
    except Exception as exc:
        print('zip failed', exc, flush=True)
    print('VERDICT', record.get('verdict'), record.get('session_minutes'), 'min', flush=True)
    # Exit 0 so Kaggle keeps the output; the verdict file carries success or failure.
