"""Colab CPU control for the 202-task LoRA training pool: gold vs empty patches, real verifier, no model.

Mirrors eval/patch-control-20261014/dataset/control_launch.py (the 25/25 held-out control that passed on
2026-10-14): Ubuntu python3.12 + uv venv + scorer harness wheels, CPU torch, no vLLM or model files. Adds the
pool assembly (pool_fetch.py) and runs two task groups at a time. One attempt; evidence uploads to the private
raydestar/gemma-colab-bench dataset; the runtime is released at the end. Expected: 202 gold resolve, 0 empty.
"""
import json, os, shutil, subprocess, sys, threading, time, traceback
from pathlib import Path
from google.colab import runtime, userdata

LABEL = 'lora-pool-controls-20261016'
BENCH_DATASET = 'raydestar/gemma-lora-rft-20261016'
MARK = Path('/content/lora-pool-control-attempt.json')
assert not MARK.exists(), 'Existing attempt: preserve it; do not rerun this cell.'
MARK.write_text(json.dumps({'label': LABEL, 'started': time.time(), 'cpu_only': True, 'model_calls': 0}))
for k in ('KAGGLE_API_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY'):
    try:
        if userdata.get(k): os.environ[k] = userdata.get(k)
    except Exception:
        pass
assert os.environ.get('KAGGLE_API_TOKEN') or os.environ.get('KAGGLE_KEY'), 'add KAGGLE_API_TOKEN in Colab Secrets'
if shutil.which('nvidia-smi'):
    probe = subprocess.run(['nvidia-smi', '--query-gpu=name', '--format=csv,noheader'], capture_output=True, text=True)
    assert probe.returncode != 0 or not probe.stdout.strip(), 'Select a CPU runtime for the CPU control.'
run = lambda cmd, **kw: subprocess.run(cmd, check=True, **kw)
UP = Path('/content/lora-pool-evidence'); DEST = UP / LABEL; DEST.mkdir(parents=True, exist_ok=False)
OUT = Path('/content/working/lora-pool-controls')


def release_cap():
    time.sleep(420 * 60)
    print('Hard allocation cap: releasing runtime.', flush=True)
    runtime.unassign()


def capture():
    if OUT.exists():
        shutil.copytree(OUT, DEST / 'controls', dirs_exist_ok=True)
    for p in [MARK, Path('/content/control.log'), Path('/content/control-setup.log')]:
        if p.exists(): shutil.copy2(p, DEST / p.name)
    (UP / 'dataset-metadata.json').write_text(json.dumps({'title': 'gemma-colab-bench', 'id': 'raydestar/gemma-colab-bench',
                                                           'isPrivate': True, 'licenses': [{'name': 'other'}]}))
    r = subprocess.run(['kaggle', 'datasets', 'version', '-p', str(UP), '--dir-mode', 'zip', '-m', LABEL],
                       capture_output=True, text=True, timeout=300)
    print('EVIDENCE_UPLOAD', r.returncode, r.stdout[-800:], r.stderr[-300:], flush=True)


threading.Thread(target=release_cap, daemon=True).start()
try:
    run([sys.executable, '-m', 'pip', 'install', '-q', '-U', 'kaggle', 'uv'])
    K = Path('/content/kaggle_input')
    BENCH = K / 'datasets' / BENCH_DATASET
    run(['kaggle', 'datasets', 'download', BENCH_DATASET, '-p', str(BENCH), '--unzip', '-q'])
    import hashlib
    for name, digest in json.loads((BENCH / 'members.json').read_text()).items():
        assert hashlib.sha256((BENCH / name).read_bytes()).hexdigest() == digest, name
    cfg = json.loads((BENCH / 'controls_config.json').read_text())
    sys.path.insert(0, str(BENCH))
    import pool_fetch
    pool_fetch.assemble(BENCH, Path(cfg['heldout_dir']))
    WHEELS = ['swegemma-0.2.11-py3-none-any.whl', 'adk_submission-0.2.13-py3-none-any.whl',
              'adk_eval_core-0.1.0-py3-none-any.whl', 'google_adk-1.36.1-py3-none-any.whl',
              'google_genai-2.11.0-py3-none-any.whl', 'transformers-5.13.1-py3-none-any.whl',
              'tokenizers-0.22.2-cp39-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl',
              'safetensors-0.8.0-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl']
    WHL = Path('/content/control-wheels'); WHL.mkdir(exist_ok=True)
    for name in WHEELS:
        if not (WHL / name).exists():
            run(['kaggle', 'datasets', 'download', 'metric/gemma-4-developer-agent-wheelhouse', '-f', name, '-p', str(WHL), '-q'])
    with open('/content/control-setup.log', 'w') as log:
        run('apt-get install -y -qq python3.12-venv', shell=True, stdout=log, stderr=subprocess.STDOUT)
    PY = '/content/py312/bin/python'
    run(['uv', 'venv', '-q', '-p', '3.12', '--seed', '--clear', '/content/py312'])
    run(['uv', 'pip', 'install', '-q', '--python', PY, '--index-strategy', 'unsafe-best-match',
         '--extra-index-url', 'https://download.pytorch.org/whl/cpu', '--find-links', str(WHL),
         *[str(WHL / n) for n in WHEELS], 'torch==2.10.0', 'torchvision', 'litellm==1.82.4', 'pytest', 'pytest-timeout'])
    isolation = subprocess.run(['unshare', '-Urn', 'true'], capture_output=True, text=True)
    cfg['patch_network_isolation'] = isolation.returncode == 0
    cfg_path = Path('/content/control_config.json'); cfg_path.write_text(json.dumps(cfg, indent=2))
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}  # Colab sets PYTHONPATH=/env/python
    env.update(GEMMA_BENCH_DIR=str(BENCH), GEMMA_BENCH_CODE_DIR=str(BENCH), GEMMA_BENCH_CONFIG=str(cfg_path),
               GEMMA_BENCH_OUT=str(OUT), GEMMA_BENCH_INPUT_ROOT=str(K))
    t0 = time.time()
    print('CPU_CONTROLS_START', len(cfg['tasks']), 'tasks; gold+empty once; group_parallel', cfg.get('group_parallel'), flush=True)
    with open('/content/control.log', 'w') as log:
        proc = subprocess.Popen([PY, str(BENCH / 'bench_main_gemma.py')], env=env, stdout=log, stderr=subprocess.STDOUT)
        while proc.poll() is None:  # keep this cell busy; Colab idle-kills runtimes with no running cell
            time.sleep(60)
            done = len(list(OUT.glob('groups/*/summary.json'))) if OUT.exists() else 0
            print(time.strftime('%H:%M'), done, 'groups returned', flush=True)
    rc = proc.returncode
    summary = json.loads((OUT / 'summary.json').read_text()) if (OUT / 'summary.json').exists() else {'runs': []}
    rows = [{'task': r.get('task'), 'arm': r.get('bundle'), 'resolved': r.get('resolved'), 'exit': r.get('test_exit_code'),
             'tests': sum(o.get('tests', 0) for o in r.get('observations', [])),
             'error': (r.get('exception') or r.get('error_message') or '')[:160]} for r in summary['runs']]
    by_task = {}
    for r in rows:
        by_task.setdefault(r['task'], {})[r['arm']] = r
    passed = sorted(t for t, arms in by_task.items()
                    if arms.get('gold', {}).get('resolved') is True and arms.get('empty', {}).get('resolved') is False
                    and arms['gold']['tests'] > 0 and arms['empty']['tests'] > 0)
    verdict = {'returncode': rc, 'minutes': round((time.time() - t0) / 60, 1), 'tasks': len(cfg['tasks']),
               'network_isolation': cfg['patch_network_isolation'], 'isolation_probe': isolation.stderr.strip()[:200],
               'gold_resolved': sum(r['arm'] == 'gold' and r['resolved'] is True for r in rows),
               'empty_resolved': sum(r['arm'] == 'empty' and r['resolved'] is True for r in rows),
               'rows': len(rows), 'passed_tasks': len(passed), 'failed_tasks': sorted(set(cfg['tasks']) - set(passed)),
               'PASS': len(passed) == len(cfg['tasks']), 'model_calls': 0}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'verdict.json').write_text(json.dumps({'verdict': verdict, 'passed': passed, 'rows': rows}, indent=2))
    print('CONTROL_VERDICT', json.dumps(verdict), flush=True)
except BaseException:
    (DEST / 'error.txt').write_text(traceback.format_exc())
    raise
finally:
    try:
        capture()
    finally:
        print('CPU control ended; releasing the runtime. Gold should pass and empty should not.', flush=True)
        runtime.unassign()
