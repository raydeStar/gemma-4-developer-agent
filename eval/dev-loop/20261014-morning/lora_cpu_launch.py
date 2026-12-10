"""One CPU-only Colab qualification run for the frozen 202-task training pool."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
from google.colab import runtime

DATASET = 'raydestar/gemma-lora-cpu-20261014'
DRIVER_DATASET = 'raydestar/gemma-lora-cpu-launch-20261014'
EVIDENCE = 'raydestar/gemma-lora-cpu-evidence-20261014'
START = time.monotonic()
MARK = Path('/content/lora-cpu-attempt.json')
assert not MARK.exists(), 'Preserve the previous attempt; this cell does not retry.'
if shutil.which('nvidia-smi'):
    gpu = subprocess.run(['nvidia-smi', '--query-gpu=name', '--format=csv,noheader'], capture_output=True, text=True)
    assert not (gpu.returncode == 0 and gpu.stdout.strip()), 'Use a CPU runtime; leave the structural A100 alone.'
MARK.write_text(json.dumps({'started': time.time(), 'cpu_only': True, 'model_calls': 0}))
STAGE = Path('/content/lora-cpu-input')
DRIVER = Path('/content/lora-cpu-driver')
CODE = Path('/content/lora-cpu-code')
DATA = Path('/content/lora-cpu-data')
WORK = Path('/content/lora-cpu-environments')
OUT = Path('/content/lora-cpu-results')
UP = Path('/content/lora-cpu-evidence')
UP.mkdir(exist_ok=False)
PY = '/content/lora-cpu-python/bin/python'
CHILD = None


def run(command, **kwargs):
    return subprocess.run(command, check=True, **kwargs)


def release_cap():
    time.sleep(430 * 60)
    print('CPU allocation cap reached; closing the laboratory.', flush=True)
    runtime.unassign()


def capture():
    shutil.copy2(MARK, UP / MARK.name)
    for path in (Path('/content/lora-cpu-setup.log'), Path('/content/lora-cpu-controls.log'),
                 Path('/content/lora-cpu-runtime.json'), Path('/content/lora-cpu-freeze.txt'), WORK / 'routes.json'):
        if path.exists():
            shutil.copy2(path, UP / path.name)
    for path in WORK.glob('environments/**/install.log'):
        target = UP / 'environment-logs' / path.relative_to(WORK / 'environments')
        target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(path, target)
    if OUT.exists():
        shutil.copytree(OUT, UP / 'controls', dirs_exist_ok=True, ignore=shutil.ignore_patterns('task-view', 'sandboxes'))
    (UP / 'dataset-metadata.json').write_text(json.dumps({'title': 'Gemma LoRA CPU evidence 20261014',
        'id': EVIDENCE, 'isPrivate': True, 'licenses': [{'name': 'other'}]}))
    shutil.make_archive('/content/lora-cpu-evidence', 'zip', UP)
    result = subprocess.run(['kaggle', 'datasets', 'version', '-p', str(UP), '--dir-mode', 'zip',
                             '-m', '202-task repeated CPU controls'], capture_output=True, text=True, timeout=240)
    print('EVIDENCE_UPLOAD', result.returncode, result.stdout[-1200:], result.stderr[-400:], flush=True)
    if result.returncode:
        raise RuntimeError('Evidence upload failed; lora-cpu-evidence.zip remains available until release.')


threading.Thread(target=release_cap, daemon=True).start()
try:
    run([sys.executable, '-m', 'pip', 'install', '-q', 'kaggle', 'uv==0.12.7'], timeout=300)
    run(['kaggle', 'datasets', 'download', DRIVER_DATASET, '-p', str(DRIVER), '--unzip', '-q'], timeout=180)
    print('Downloading the frozen CPU inputs; no model files are requested.', flush=True)
    run(['kaggle', 'datasets', 'download', DATASET, '-p', str(STAGE), '--unzip', '-q'], timeout=1200)
    # Kaggle expands uploaded tar files into code/ and inputs/; verify their bytes individually.
    for name, expected in json.loads((DRIVER / 'expanded-members.json').read_text()).items():
        with (STAGE / name).open('rb') as stream:
            assert hashlib.file_digest(stream, 'sha256').hexdigest() == expected, name
    shutil.copytree(STAGE / 'inputs', DATA)
    shutil.copytree(STAGE / 'code', CODE)
    WHL = Path('/content/lora-cpu-wheels'); WHL.mkdir(exist_ok=False)
    names = ['swegemma-0.2.11-py3-none-any.whl', 'adk_submission-0.2.13-py3-none-any.whl',
             'adk_eval_core-0.1.0-py3-none-any.whl', 'google_adk-1.36.1-py3-none-any.whl',
             'google_genai-2.11.0-py3-none-any.whl', 'transformers-5.13.1-py3-none-any.whl',
             'tokenizers-0.22.2-cp39-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl',
             'safetensors-0.8.0-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl']
    for name in names:
        run(['kaggle', 'datasets', 'download', 'metric/gemma-4-developer-agent-wheelhouse', '-f', name,
             '-p', str(WHL), '-q'], timeout=180)
    for name, expected in json.loads((STAGE / 'official-wheel-hashes.json').read_text()).items():
        assert hashlib.sha256((WHL / name).read_bytes()).hexdigest() == expected, 'Official wheel changed: ' + name
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    env.update(CUDA_VISIBLE_DEVICES='', OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true',
               OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    with Path('/content/lora-cpu-setup.log').open('x') as log:
        run(['apt-get', 'install', '-y', '-qq', 'python3.12-venv'], stdout=log, stderr=subprocess.STDOUT, timeout=300)
        run(['uv', 'venv', '-q', '-p', '3.12', '--seed', '/content/lora-cpu-python'], env=env, timeout=120)
        run(['uv', 'pip', 'install', '-q', '--python', PY, '--index-strategy', 'unsafe-best-match',
             '--extra-index-url', 'https://download.pytorch.org/whl/cpu', '--find-links', str(WHL),
             *[str(WHL / n) for n in names], 'torch==2.10.0', 'torchvision', 'litellm==1.82.4', 'pytest', 'pytest-timeout'],
             stdout=log, stderr=subprocess.STDOUT, env=env, timeout=1200)
        run([PY, str(STAGE / 'runtime_probe.py'), str(STAGE / 'runtime-expected.json'),
             '/content/lora-cpu-runtime.json'], stdout=log, stderr=subprocess.STDOUT, env=env, timeout=120)
        with Path('/content/lora-cpu-freeze.txt').open('x') as freeze:
            run(['uv', 'pip', 'freeze', '--python', PY], stdout=freeze, env=env, timeout=120)
        print('Building 21 pinned environments and 202 task metadata environments.', flush=True)
        run([PY, str(CODE / 'dev/lora/onpolicy_environments.py'), '--data', str(DATA), '--work', str(WORK),
             '--base-python', PY, '--uv', shutil.which('uv'), '--shim-directory', str(CODE / 'eval/heldout'),
             '--bench-module', str(CODE / 'dev/kaggle-bench/dataset/bench_heldout.py')],
             stdout=log, stderr=subprocess.STDOUT, env=env, timeout=3600)
    seconds = min(21600, int(420 * 60 - (time.monotonic() - START)))
    assert seconds > 0, 'CPU setup exhausted the execution cap'
    print('CPU_CONTROLS_START', 202, 'tasks; gold/empty twice; parallel=2; no retries.', flush=True)
    command = [PY, '-u', str(CODE / 'dev/lora/onpolicy_remote_controls.py'), '--data', str(DATA),
               '--environments', str(WORK / 'routes.json'), '--bench-module',
               str(CODE / 'dev/kaggle-bench/dataset/bench_heldout.py'), '--output', str(OUT),
               '--max-seconds', str(seconds), '--parallel', '2']
    with Path('/content/lora-cpu-controls.log').open('x') as log:
        CHILD = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        while CHILD.poll() is None:
            time.sleep(30)
            if time.monotonic() - START > 420 * 60:
                os.killpg(CHILD.pid, signal.SIGKILL); CHILD.wait()
                raise TimeoutError('CPU execution cap reached')
            progress = OUT / 'results.jsonl'
            if progress.exists():
                rows = [json.loads(line) for line in progress.read_text().splitlines() if line.strip()]
                print('CPU_PROGRESS', json.dumps({'returned': len(rows), 'passed': sum(r['PASS'] for r in rows),
                                                 'scheduled': 202}), flush=True)
    summary = json.loads((OUT / 'summary.json').read_text())
    print('CPU_CONTROL_VERDICT', json.dumps({k: summary[k] for k in ('PASS', 'tasks', 'model_calls', 'wall_seconds')}), flush=True)
    if CHILD.returncode or not summary['PASS']:
        raise RuntimeError('Remote CPU controls did not qualify the complete frozen pool; evidence retained.')
except BaseException:
    (UP / 'error.txt').write_text(traceback.format_exc())
    raise
finally:
    if CHILD is not None and CHILD.poll() is None:
        os.killpg(CHILD.pid, signal.SIGKILL); CHILD.wait()
    try:
        capture()
    finally:
        print('CPU attempt ended; releasing runtime. Generation remains gated.', flush=True)
        runtime.unassign()
