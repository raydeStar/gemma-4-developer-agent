"""Write dev/colab/gemma_bench.ipynb: the Kaggle GPU bench (exact model, vLLM 0.19.1, official evaluator) on a Colab A100.

    python dev/colab/make_bench_notebook.py [<bench_config.json to embed as CONFIG_OVERRIDE> [<run label>]]

The notebook recreates the Kaggle notebook's /kaggle/input layout under /content/kaggle_input from Kaggle API downloads (competition data, the
official wheelhouse, the model, our bench dataset), installs the starter notebook's wheels on top of the scorer's torch
and litellm versions, then runs dev/kaggle-bench/dataset/bench_main_gemma.py unchanged (single GPU: tensor parallel 1)
as a background process. When it finishes, the results directory is uploaded to the private dataset
raydestar/gemma-colab-bench (one folder per run label), so they can be pulled with the Kaggle CLI.

Owner steps: Runtime > Change runtime type > A100 GPU; Colab Secrets: KAGGLE_API_TOKEN (Notebook access on); Run all.
Fidelity vs the Kaggle bench: same weights, vLLM, harness wheels, torch 2.10.0+cu128 and litellm 1.82.4; differences:
one A100-80GB instead of 4x L4 (faster decode, so time_scale must be calibrated) and Colab's base image instead of
Kaggle's (task tests import from this environment). The first run should repeat a finished Kaggle run's config.
Cost: A100 ~6.8 units/h; setup ~20-30 min (downloads + vLLM start), then about as long as the same Kaggle run.
"""

import json
from pathlib import Path

MODEL = "google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2"

CELLS = [
    ("markdown", """# Gemma 4 exact-model bench on Colab

Runs our Kaggle GPU bench (`bench_main_gemma.py`: real vLLM 0.19.1, the competition model, the official evaluator)
on one A100. Settings come from `bench_config.json` in the bench dataset; the cell below can override it.
Results are uploaded to the private Kaggle dataset `raydestar/gemma-colab-bench` when the run ends.
Needs: A100 runtime, Colab secret `KAGGLE_API_TOKEN`. **Disconnect the runtime when the upload is done.**"""),
    ("code", """# Which bench files and config to use. CONFIG_OVERRIDE replaces the dataset's bench_config.json when set.
BENCH_DATASET = __DATASET__
HELDOUT_DATASET = 'raydestar/gemma-heldout'  # private, prepared separately; used only for task_source=heldout
LABEL = __LABEL__          # folder name for this run's results in raydestar/gemma-colab-bench
CONFIG_OVERRIDE = __CONFIG__  # replaces the dataset's bench_config.json (None = use the dataset's)
WITH_ADAPTERS = __WITH_ADAPTERS__  # download raydestar/gemma-lora-adapters when this config declares adapter_sources
!nvidia-smi --query-gpu=name,memory.total --format=csv
!python --version; nproc; df -h /content | tail -1"""),
    ("code", f"""import csv, glob, io, json, os, shutil, subprocess, sys, zipfile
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
model_handle = cfg.get('model_handle', '{MODEL}')
allowed_handles = {{'google/gemma-4/other/gemma-4-' + size + '-it-qat-w4a16-ct/2'
                   for size in ('31b', '12b', 'e4b', 'e2b')}}
assert model_handle in allowed_handles, 'Use a pinned, supported competition model handle'
if not list((K / 'models' / model_handle).rglob('config.json')):
    kdl(['models', 'instances', 'versions', 'download', model_handle, '--untar'], K / 'models' / model_handle)
Path('/content/working').mkdir(exist_ok=True)
if CONFIG_OVERRIDE:
    (K / 'datasets' / BENCH_DATASET / 'bench_config.json').write_text(json.dumps(CONFIG_OVERRIDE, indent=2))
cfg = json.loads((K / 'datasets' / BENCH_DATASET / 'bench_config.json').read_text())
print('bundles', cfg['bundles'], 'tasks', len(cfg['tasks']), 'concurrency', cfg.get('concurrency'), 'time_scale', cfg.get('time_scale'))
!du -sh /content/kaggle_input/*/* | sort -h | tail -6"""),
    ("code", """# The starter notebook's install, on top of the scorer's torch / litellm versions (Kaggle bench, 2026-10-10:
# Python 3.12.13, torch 2.10.0+cu128, litellm 1.82.4, vllm 0.19.1). Colab's own Python is 3.13 (2026-10-10) and the
# wheelhouse is built for 3.12, so everything goes into a Python 3.12 venv made with uv. The task sandbox copies the
# running interpreter's site-packages paths into each task venv, so tests import from this venv too.
for k, v in {'LITELLM_LOCAL_MODEL_COST_MAP': 'True', 'TRANSFORMERS_NO_TF': '1', 'VLLM_WORKER_MULTIPROC_METHOD': 'spawn',
             'VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS': '1', 'VLLM_ENGINE_READY_TIMEOUT_S': '1200',
             'VLLM_NO_USAGE_STATS': '1', 'OTEL_SDK_DISABLED': 'true', 'PYTORCH_CUDA_ALLOC_CONF': 'expandable_segments:True'}.items():
    os.environ[k] = v
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'uv'], check=True)
# uv picks Ubuntu's python3.12, whose ensurepip lives in python3.12-venv; the harness builds a venv per task and needs it.
subprocess.run('apt-get install -y -qq python3.12-venv > /tmp/apt.log 2>&1', shell=True, check=True)
PY = '/content/py312/bin/python'
subprocess.run(['uv', 'venv', '-q', '-p', '3.12', '--seed', '--clear', '/content/py312'], check=True)  # clean on re-runs
WHEELHOUSE_DIR = K / 'datasets/metric/gemma-4-developer-agent-wheelhouse'
tmp_whl = Path('/tmp/wheelhouse')
tmp_whl.mkdir(parents=True, exist_ok=True)
for w in WHEELHOUSE_DIR.rglob('*.whl'):
    if 'cutlass' in w.name.lower():
        continue
    name = w.name.replace('cu128', '+cu128') if ('cu128' in w.name and '+' not in w.name) else w.name
    if not (tmp_whl / name).exists():
        os.symlink(w, tmp_whl / name)
wheels = sorted(str(w) for w in tmp_whl.glob('*.whl'))
print(len(wheels), 'wheelhouse wheels')
# 1. The full dependency sets of vLLM and the harness packages (torch from the cu128 index; Kaggle's image supplies
#    things like google-auth that the wheelhouse leaves out), with every version forced to the pinned Kaggle bench
#    image's (kaggle_image_overrides.txt, from dev/colab/kaggle_overrides.py). Without it, Colab's resolver pulled newer
#    openai/regex/pyzmq/uvloop/... and vLLM's API server froze twice on 2026-10-11; on Kaggle it never has. Overrides
#    drop extras such as fastapi[standard], so uvloop, httptools and email-validator (all in Kaggle's image) are named.
UV = ['uv', 'pip', 'install', '-q', '--python', PY]
OVERRIDES = K / 'datasets' / BENCH_DATASET / 'kaggle_image_overrides.txt'
assert OVERRIDES.exists(), 'bench dataset lacks kaggle_image_overrides.txt'
subprocess.run(UV + ['--index-strategy', 'unsafe-best-match', '--extra-index-url', 'https://download.pytorch.org/whl/cu128',
                     '--find-links', str(tmp_whl), '--override', str(OVERRIDES), 'vllm==0.19.1', 'torch==2.10.0',
                     'litellm==1.82.4', 'pytest', 'pytest-timeout', 'swegemma', 'adk-submission', 'adk-eval-core',
                     'google-adk==1.36.1', 'uvloop', 'httptools', 'email-validator'],
               check=True)
# 2. Exactly the starter's step: every wheelhouse wheel, no dependency changes.
subprocess.run(UV + ['--no-deps', '--reinstall', *wheels], check=True)
for pth in glob.glob('/content/py312/lib/python*/site-packages/*cutlass*.pth'):  # the starter removes broken cutlass hooks
    os.unlink(pth)
# The wheelhouse's transformers 5.13.1 needs huggingface_hub >= 1 (is_offline_mode); the overrides give Kaggle's 1.11.0.
subprocess.run(UV + ['--override', str(OVERRIDES), 'huggingface_hub>=1.0,<2'], check=True)
subprocess.run(UV + ['py-spy'], check=False)  # run_bench.py's stall watchdog dumps vLLM's stacks with it
subprocess.run([PY, '-c', 'import google.auth, google.genai, google.adk, swegemma.evaluate, adk_submission, vllm, litellm, yaml'],
               check=True)  # fail here, not 10 minutes into the bench
print(subprocess.run([PY, '-c', 'import sys, importlib.metadata as m; print(sys.version.split()[0], {p: m.version(p) for p in '
                      '("vllm", "torch", "swegemma", "adk-submission", "google-adk", "litellm", "starlette", "transformers")})'],
                     capture_output=True, text=True).stdout)
subprocess.run(f'uv pip freeze --python {PY} > /content/working/pip_freeze.txt', shell=True)"""),
    ("code", """# Run the unchanged Kaggle bench as a child process, then upload. The cell stays busy until it ends.
Path('/content/run_bench.py').write_text('''
import glob, json, os, shutil, subprocess, sys, threading, time, urllib.request
label = sys.argv[1]
bench_dataset, heldout_dataset = sys.argv[2:4]


def watchdog():
    # Colab A100, 2026-10-11: vLLM froze twice (no new tokens for 10+ minutes with requests running, GPU idle, even
    # /metrics timing out) while the harness waited. On a stall, save py-spy stacks of every vLLM process, once per stall.
    seen, last_gen, last_change, fails, dumped = False, None, time.time(), 0, False
    while True:
        time.sleep(60)
        try:
            body = urllib.request.urlopen('http://127.0.0.1:8000/metrics', timeout=20).read().decode()
            seen, fails = True, 0
            val = lambda name: sum(float(l.split()[-1]) for l in body.splitlines() if l.startswith(name))
            gen, running = val('vllm:generation_tokens_total'), val('vllm:num_requests_running')
            if gen != last_gen or running == 0:
                last_gen, last_change, dumped = gen, time.time(), False
                continue
        except Exception:
            fails += 1
        if not seen or dumped or time.time() - last_change < 180:
            continue
        dumped = True
        out = [time.strftime('%H:%M:%S') + f' stall: no new tokens for {time.time() - last_change:.0f}s, metrics failures {fails}']
        try:
            out.append(subprocess.run('nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader; '
                                      'top -b -n 1 -o %CPU | head -15', shell=True, capture_output=True, text=True,
                                      timeout=60).stdout)
            for pid in subprocess.run(['pgrep', '-f', 'vllm|VLLM'], capture_output=True, text=True).stdout.split():
                r = subprocess.run(['/content/py312/bin/py-spy', 'dump', '--pid', pid], capture_output=True, text=True,
                                   timeout=90)
                out += [f'== pid {pid}', r.stdout[-30000:], r.stderr[-2000:]]
        except Exception as exc:
            out.append(f'dump failed: {exc!r}')
        os.makedirs('/content/working/bench', exist_ok=True)
        with open('/content/working/bench/stall_dumps.txt', 'a') as f:
            f.write(chr(10).join(out) + chr(10))
        # A frozen server never recovers (the 2026-10-11 one spun in the gemma4 tool parser for an hour), so end it: the
        # remaining tasks then fail in seconds instead of 10 minutes each, and the run reaches its upload.
        subprocess.run(['pkill', '-9', '-f', 'vllm.entrypoints'])
        print('WATCHDOG stall dump written; vLLM server killed', flush=True)


threading.Thread(target=watchdog, daemon=True).start()
try:
    # bench_main_gemma.py unchanged except its /kaggle/... roots (bench mode only; Colab's /kaggle/input is read-only).
    bench = '/content/kaggle_input/datasets/' + bench_dataset
    cfg = json.load(open(bench + '/bench_config.json'))
    if cfg.get('task_source', 'competition') == 'heldout':
        code = '/content/kaggle_input/datasets/' + heldout_dataset
        os.environ['GEMMA_BENCH_DIR'] = bench
        os.environ['GEMMA_BENCH_CODE_DIR'] = code
        main = code + '/bench_main_gemma.py'
    else:
        main = glob.glob('/content/kaggle_input/**/bench_main_gemma.py', recursive=True)[0]
    src = open(main).read().replace('/kaggle/input', '/content/kaggle_input').replace('/kaggle/working', '/content/working')
    exec(compile(src, main, 'exec'))
finally:
    up = '/content/bench_upload'
    os.makedirs(up, exist_ok=True)
    dst = os.path.join(up, label)
    if os.path.exists('/content/working/bench'):
        shutil.copytree('/content/working/bench', dst, dirs_exist_ok=True)
        for f in ('/content/working/pip_freeze.txt', '/content/bench.log'):
            if os.path.exists(f):
                shutil.copy(f, dst)
    json.dump({'title': 'gemma-colab-bench', 'id': 'raydestar/gemma-colab-bench', 'licenses': [{'name': 'other'}]},
              open(os.path.join(up, 'dataset-metadata.json'), 'w'))
    r = subprocess.run(['kaggle', 'datasets', 'version', '-p', up, '--dir-mode', 'zip', '-m', label], capture_output=True, text=True)
    if r.returncode != 0:
        r = subprocess.run(['kaggle', 'datasets', 'create', '-p', up, '--dir-mode', 'zip'], capture_output=True, text=True)
    print('UPLOAD', r.returncode, r.stdout[-500:], r.stderr[-500:], flush=True)
''')
# Keep this cell busy until the bench ends: Colab idle-kills a runtime whose notebook runs no cell, even on Pro+ and even
# while a background process is working (the 2026-10-10 LoRA pilot lost epoch 2 that way).
import time
shutil.rmtree('/content/working/bench', ignore_errors=True)  # a previous run on this runtime is already uploaded
proc = subprocess.Popen([PY, '-u', '/content/run_bench.py', LABEL, BENCH_DATASET, HELDOUT_DATASET], stdout=open('/content/bench.log', 'w'),
                        stderr=subprocess.STDOUT,
                        # Colab's kernel sets PYTHONPATH=/env/python; keep Colab's own packages out of the 3.12 venv.
                        env={k: v for k, v in os.environ.items() if k != 'PYTHONPATH'})
while proc.poll() is None:
    time.sleep(300)
    rows = subprocess.run("grep -c 'resolved=' /content/bench.log", shell=True, capture_output=True, text=True).stdout.strip()
    print(time.strftime('%H:%M'), rows, 'task rows done', flush=True)
print('bench process exit', proc.returncode)
!grep -E "bench done|UPLOAD" /content/bench.log | tail -3"""),
    ("code", """# Progress from another tab or after a reconnect. The last line says UPLOAD 0 when results are on Kaggle.
!grep -E "vLLM ready|resolved=|bench done|UPLOAD|Error|Traceback" /content/bench.log | tail -40; nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader"""),
    ("markdown", """When `UPLOAD 0` appears: **Runtime > Disconnect and delete runtime** (stops the units). The agent pulls the results with
`kaggle datasets download raydestar/gemma-colab-bench`."""),
]


def main():
    import sys
    config = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")) if len(sys.argv) > 1 else None
    label = sys.argv[2] if len(sys.argv) > 2 else "colab-run1"
    nb = {"nbformat": 4, "nbformat_minor": 5,
          "metadata": {"accelerator": "GPU", "colab": {"gpuType": "A100", "machine_shape": "hm"},
                       "kernelspec": {"name": "python3", "display_name": "Python 3"}},
          "cells": []}
    for kind, src in CELLS:
        src = (src.replace("__LABEL__", repr(label)).replace("__CONFIG__", repr(config))
               .replace("__DATASET__", repr((config or {}).get('bench_dataset', 'raydestar/gemma-dev-bench-files')))
               .replace("__WITH_ADAPTERS__", repr(bool((config or {}).get('adapter_sources')))))
        cell = {"cell_type": kind, "metadata": {}, "source": src.splitlines(keepends=True)}
        if kind == "code":
            cell.update(outputs=[], execution_count=None)
        nb["cells"].append(cell)
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(__file__).with_name("gemma_bench.ipynb")
    out.write_text(json.dumps(nb, indent=1), encoding="utf-8")
    print(out)
    # The same code cells as one IPython script, published with the bench dataset: an already-running runtime repeats a
    # run with a two-line cell instead of re-uploading the notebook (which costs a fresh runtime and ~25 min of downloads):
    #   !kaggle datasets download raydestar/gemma-dev-bench-files -f colab_rerun.ipy -p /content -q --force
    #   %run -i /content/colab_rerun.ipy
    rerun = out.with_suffix('.ipy') if len(sys.argv) > 3 else Path(__file__).parents[1] / "kaggle-bench/dataset/colab_rerun.ipy"
    code = [c["source"] for c in nb["cells"] if c["cell_type"] == "code"][:-1]  # without the progress-check cell
    rerun.write_text("\n\n".join("".join(src) for src in code) + "\n", encoding="utf-8", newline="\n")
    print(rerun)


if __name__ == "__main__":
    main()
