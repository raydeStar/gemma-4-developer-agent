"""Colab CPU control: reference vs empty patches on held-out tasks, with the real verifier and no model.

Reproduces the GPU bench's base (Ubuntu python3.12 + uv venv + scorer harness wheels) without vLLM or
model files. Checks the .pth src-shim fix (bench_heldout.install_shim) on sqlfluff/marshmallow.
Expected: every gold row resolves, every empty row does not.
"""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
from google.colab import userdata

for k in ('KAGGLE_API_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY'):
    try:
        if userdata.get(k): os.environ[k] = userdata.get(k)
    except Exception:
        pass
assert os.environ.get('KAGGLE_API_TOKEN') or os.environ.get('KAGGLE_KEY'), 'add KAGGLE_API_TOKEN in Colab Secrets'
run = lambda cmd, **kw: subprocess.run(cmd, check=True, **kw)
run([sys.executable, '-m', 'pip', 'install', '-q', '-U', 'kaggle', 'uv'])

K = Path('/content/kaggle_input')
BENCH = K / 'datasets/raydestar/gemma-day-20261013'
HELD = K / 'datasets/raydestar/gemma-heldout'
WHL = Path('/content/control-wheels')
for slug, dest in [('raydestar/gemma-day-20261013', BENCH), ('raydestar/gemma-heldout', HELD)]:
    if not dest.exists():
        run(['kaggle', 'datasets', 'download', slug, '-p', str(dest), '--unzip', '-q'])
WHEELS = ['swegemma-0.2.11-py3-none-any.whl', 'adk_submission-0.2.13-py3-none-any.whl',
          'adk_eval_core-0.1.0-py3-none-any.whl', 'google_adk-1.36.1-py3-none-any.whl',
          'google_genai-2.11.0-py3-none-any.whl', 'transformers-5.13.1-py3-none-any.whl',
          'tokenizers-0.22.2-cp39-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl',
          'safetensors-0.8.0-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl']
WHL.mkdir(exist_ok=True)
for name in WHEELS:
    if not (WHL / name).exists():
        run(['kaggle', 'datasets', 'download', 'metric/gemma-4-developer-agent-wheelhouse', '-f', name, '-p', str(WHL), '-q'])

# Same base as the GPU launch: uv picks Ubuntu's python3.12 (the interpreter whose stdlib sitecustomize.py
# shadowed the shim). CPU torch stands in for cu128 torch; nothing graded imports it.
run('apt-get install -y -qq python3.12-venv > /tmp/apt.log 2>&1', shell=True)
PY = '/content/py312/bin/python'
run(['uv', 'venv', '-q', '-p', '3.12', '--seed', '--clear', '/content/py312'])
run(['uv', 'pip', 'install', '-q', '--python', PY, '--index-strategy', 'unsafe-best-match',
     '--extra-index-url', 'https://download.pytorch.org/whl/cpu', '--find-links', str(WHL),
     *[str(WHL / n) for n in WHEELS], 'torch==2.10.0', 'torchvision', 'litellm==1.82.4', 'pytest', 'pytest-timeout'])
base = subprocess.check_output([PY, '-c', 'import sys,sitecustomize;print(sys.version.split()[0], sitecustomize.__file__)'],
                               text=True, env={k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}).strip()
print('base python and sitecustomize:', base, flush=True)

cfg = json.loads((BENCH / 'bench_config.json').read_text())
isolation = subprocess.run(['unshare', '-Urn', 'true'], capture_output=True, text=True)
cfg['patch_network_isolation'] = isolation.returncode == 0
cfg['heldout_dir'] = str(HELD)
OUT = Path('/content/working/patch-control')
assert not OUT.exists(), 'previous control output present; use a fresh runtime'
cfg_path = Path('/content/control_config.json'); cfg_path.write_text(json.dumps(cfg, indent=2))
env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}  # Colab sets PYTHONPATH=/env/python
env.update(GEMMA_BENCH_DIR=str(BENCH), GEMMA_BENCH_CODE_DIR=str(BENCH), GEMMA_BENCH_CONFIG=str(cfg_path),
           GEMMA_BENCH_OUT=str(OUT), GEMMA_BENCH_INPUT_ROOT=str(K))
t0 = time.time()
with open('/content/control.log', 'w') as log:
    rc = subprocess.run([PY, str(BENCH / 'bench_main_gemma.py')], env=env, stdout=log, stderr=subprocess.STDOUT).returncode
summary = json.loads((OUT / 'summary.json').read_text()) if (OUT / 'summary.json').exists() else {'runs': []}
rows = [{'task': r.get('task'), 'arm': r.get('bundle'), 'resolved': r.get('resolved'),
         'exit': r.get('test_exit_code'), 'error': (r.get('exception') or r.get('error_message') or '')[:120]}
        for r in summary['runs']]
gold = [r for r in rows if r['arm'] == 'gold']; empty = [r for r in rows if r['arm'] == 'empty']
verdict = {'returncode': rc, 'minutes': round((time.time() - t0) / 60, 1), 'base': base,
           'network_isolation': cfg['patch_network_isolation'], 'isolation_probe': isolation.stderr.strip()[:200],
           'tasks': len(cfg['tasks']), 'gold_resolved': sum(r['resolved'] is True for r in gold), 'gold_rows': len(gold),
           'empty_resolved': sum(r['resolved'] is True for r in empty), 'empty_rows': len(empty),
           'PASS': len(gold) == len(empty) == len(cfg['tasks']) and all(r['resolved'] is True for r in gold)
                   and not any(r['resolved'] is True for r in empty)}
(OUT / 'verdict.json').write_text(json.dumps({'verdict': verdict, 'rows': rows}, indent=2))
shutil.make_archive('/content/patch-control', 'zip', OUT)
print('CONTROL_VERDICT', json.dumps(verdict))
for r in rows:
    if (r['arm'] == 'gold') != (r['resolved'] is True):
        print('MISMATCH', json.dumps(r))
if rc and not rows:
    print(open('/content/control.log').read()[-3000:])
