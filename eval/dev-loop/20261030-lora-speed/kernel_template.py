"""Kaggle 4xL4 LoRA decode-speed probe on the scorer's real flags (staged 2026-10-30, Claude).

Builds the harness runtime exactly as our bench kernels do (offline_runtime.setup from the reviewed
raydestar/gemma-offline-wheels-20261016), then runs the embedded probe.py (sha256 below; source
eval/dev-loop/20261030-lora-speed/probe.py) under that interpreter. The probe starts vLLM three times through the
scorer's own adk_submission 0.2.13 VllmServer: no adapter, our RFT adapter sliced to rank 8, and the RFT adapter as
trained (rank 32). It times identical streamed requests. Rule and conditions: probe.py's docstring.

Inputs: competition wheelhouse, offline wheels, the 31B model, raydestar/gemma-lora-rft-adapters-v2-20261021
(rft_v2_r32_e2). No bench dataset, no tasks, no task data. Internet off (competition attached, as 4xL4 requires).
Outputs: /kaggle/working/lora-speed/ (result.json, kaggle-run.json, logs). No retries; failures are recorded.
"""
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
OFFLINE_DATASET = 'raydestar/gemma-offline-wheels-20261016'
OFFLINE_RUNTIME_SHA256 = 'def8ed16a08d18154db2c28f22359cd47744b273886d6c88f1c9eb4b348d9d6a'
WHEELHOUSE_DATASET = 'metric/gemma-4-developer-agent-wheelhouse'
ADAPTER_DATASET = 'raydestar/gemma-lora-rft-adapters-v2-20261021'
ADAPTER_PREFIX = 'rft_v2_r32_e2__'
MODEL_HANDLE = 'google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2'
PROBE_CAP_MINUTES = 80  # the probe itself; the whole session is expected at ~55 min

KI = Path('/kaggle/input')
CONTENT = Path('/content')
OUT = Path('/kaggle/working/lora-speed')
OUT.mkdir(parents=True, exist_ok=False)  # one attempt per session
record = {'started_unix': time.time()}

PROBE_SHA256 = '@@PROBE_SHA256@@'
PROBE_SOURCE = '@@PROBE_SOURCE@@'


def save_record():
    (OUT / 'kaggle-run.json').write_text(json.dumps(record, indent=2, default=str))


def sh(cmd, timeout=120):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    return (r.stdout + r.stderr).strip()


def locate(candidates, marker):
    hits = [Path(c) for c in candidates if (Path(c) / marker).exists()]
    assert hits, f'Missing Kaggle input: none of {candidates} contains {marker}'
    return hits[0]


try:
    assert hashlib.sha256(PROBE_SOURCE.encode()).hexdigest() == PROBE_SHA256, 'embedded probe differs from its hash'
    gpu = sh('nvidia-smi --query-gpu=name,memory.total --format=csv,noheader')
    record['gpu'] = gpu
    record['input_listing'] = sh('ls /kaggle/input /kaggle/input/* 2>&1 | head -40')
    save_record()
    print('GPU', gpu, flush=True)
    assert len(gpu.splitlines()) == 4 and all('L4' in line for line in gpu.splitlines()), 'Expected 4x NVIDIA L4'

    wheel_src = KI / 'datasets' / WHEELHOUSE_DATASET
    if not list(wheel_src.rglob('*.whl')):
        wheel_src = locate([KI / WHEELHOUSE_DATASET.split('/')[1]], '.')
    assert list(wheel_src.rglob('*.whl')), 'Wheelhouse not attached'
    model_src = locate([KI / 'models' / MODEL_HANDLE, KI / 'models' / MODEL_HANDLE.replace('/other/', '/Other/')],
                       'config.json')
    offline_src = locate([KI / 'datasets' / OFFLINE_DATASET, KI / OFFLINE_DATASET.split('/')[1]],
                         'wheels-manifest.json')
    adapter_ds = locate([KI / 'datasets' / ADAPTER_DATASET, KI / ADAPTER_DATASET.split('/')[1]],
                        ADAPTER_PREFIX + 'adapter_config.json')
    runtime_sha = hashlib.sha256((offline_src / 'offline_runtime.py').read_bytes()).hexdigest()
    assert runtime_sha == OFFLINE_RUNTIME_SHA256, 'offline_runtime.py differs from the reviewed version'

    # The dataset stores the adapter flat; the probe wants a PEFT directory.
    src = OUT / 'adapter_src_r32'
    src.mkdir()
    for name in ('adapter_config.json', 'adapter_model.safetensors'):
        (src / name).symlink_to(adapter_ds / (ADAPTER_PREFIX + name))
    record['adapter_config'] = json.loads((src / 'adapter_config.json').read_text())
    record['adapter_bytes'] = (src / 'adapter_model.safetensors').stat().st_size
    save_record()

    sys.path.insert(0, str(offline_src))
    import offline_runtime
    print('SETUP offline_runtime (competition wheelhouse + offline wheels; no network)', flush=True)
    t0 = time.monotonic()
    PY = offline_runtime.setup(wheel_src, offline_src, OUT / 'runtime', content=CONTENT)
    record['install_minutes'] = round((time.monotonic() - t0) / 60, 1)
    record['python'] = PY
    save_record()

    probe = OUT / 'probe.py'
    probe.write_text(PROBE_SOURCE)
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    with open(OUT / 'probe.log', 'w') as log:
        proc = subprocess.Popen([PY, '-u', str(probe), '--model', str(model_src), '--adapter-src', str(src),
                                 '--out', str(OUT)], stdout=log, stderr=subprocess.STDOUT, env=env,
                                start_new_session=True)
        deadline = time.monotonic() + PROBE_CAP_MINUTES * 60
        while proc.poll() is None:
            time.sleep(20)
            if time.monotonic() > deadline:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                record['cutoff'] = True
                break
    record['probe_returncode'] = proc.returncode
    result = json.loads((OUT / 'result.json').read_text()) if (OUT / 'result.json').exists() else {}
    record['verdict'] = result.get('verdict', {'label': 'INCONCLUSIVE', 'error': 'no result.json'})
except BaseException:
    record['verdict'] = {'label': 'ERROR'}
    (OUT / 'error.txt').write_text(traceback.format_exc())
    traceback.print_exc()
finally:
    record['finished_unix'] = time.time()
    record['session_minutes'] = round((time.monotonic() - START) / 60, 1)
    save_record()
    print('VERDICT', json.dumps(record.get('verdict')), record.get('session_minutes'), 'min', flush=True)
    # Exit 0 so Kaggle keeps the output; the verdict carries success or failure.
