"""Kaggle Benchmarks notebook runner: the official harness against Gemma 4 31B on Kaggle's model proxy.

API-PROXY engine billed to the owner's Kaggle AI allowance ($10/day), no GPU quota. Needs a Benchmarks task notebook
(only those get MODEL_PROXY_URL / MODEL_PROXY_API_KEY) with inputs: this dataset, the competition data, and the
gemma-4-developer-agent-wheelhouse dataset. Run from a cell:

    import glob; exec(open(glob.glob('/kaggle/input/**/kaggle_ai_runner.py', recursive=True)[0]).read())

Flow: install the harness from the official wheels (PyPI only for what the minimal image lacks) -> rebuild bundles from flat files -> start
api_proxy.py (upstream kaggle: model-name mapping, unsupported sampling fields dropped, cost guard) -> run the
swegemma CLI per bundle with the subprocess sandbox -> results in /kaggle/working/ai_runs/<bundle>.
Fidelity notes: temperature cannot be set on this proxy; thinking is on by default; 4 CPUs (concurrency <= 2).
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(glob.glob('/kaggle/input/**/kaggle_ai_runner.py', recursive=True)[0]).parent
CFG = json.loads((HERE / 'runner_config.json').read_text())
DATA = Path(glob.glob('/kaggle/input/**/gemma-4-developer-agent/tasks.jsonl', recursive=True)[0]).parent
WHEELS = sorted(glob.glob('/kaggle/input/**/swegemma-*.whl', recursive=True))
OUT = Path('/kaggle/working/ai_runs') / time.strftime('%Y%m%d-%H%M')  # one folder per run
OUT.mkdir(parents=True, exist_ok=True)
log = {'config': CFG, 'started': time.time(), 'data': str(DATA), 'steps': []}


def save():
    (OUT / 'runner_log.json').write_text(json.dumps(log, indent=2, default=str))


def step(name, **kw):
    log['steps'].append({'t': time.time(), 'step': name, **kw})
    save()
    print(name, kw if kw else '', flush=True)


# 1. Harness from the official wheelhouse (+ PyPI for what the minimal image lacks).
wheel_dir = Path(WHEELS[-1]).parent if WHEELS else None
if wheel_dir is None:
    raise SystemExit('swegemma wheel not found: attach the gemma-4-developer-agent-wheelhouse dataset')
# The Benchmarks image is minimal (no cachetools, pandas, docker, transformers...), so allow PyPI for what the
# wheelhouse lacks (Internet is on in these notebooks); the harness itself still comes from the official wheels.
# google_adk pinned to the scoring version: the Benchmarks image ships google-adk 1.39.1, which drags starlette >= 1.3
# and breaks FastAPI task tests (e.g. Router(on_startup=...) removed).
pip = subprocess.run([sys.executable, '-m', 'pip', 'install', '--find-links', str(wheel_dir), '--quiet',
                      'swegemma', 'adk_submission', 'google_adk==1.36.1'], capture_output=True, text=True)
step('pip', returncode=pip.returncode, stderr=pip.stderr[-1500:], wheel_dir=str(wheel_dir))
# The task sandboxes inherit this environment's site-packages; the minimal Benchmarks image has no pytest.
# Task tests import from this environment (subprocess sandbox, system site-packages). starlette 0.50.0 satisfies both
# google_adk 1.36.1 (>=0.49.1,<1) and FastAPI snapshots like fastapi_14786 (>=0.40,<0.51).
# FastAPI's own tests import inline_snapshot / dirty_equals (hundreds of imports per snapshot), which the official
# wheels lack; without them those tests fail whatever the patch (same versions as the GPU bench's supplemental wheels).
pip2 = subprocess.run([sys.executable, '-m', 'pip', 'install', '--find-links', str(DATA / 'wheels'), '--quiet',
                       'pytest', 'pytest-timeout', CFG.get('starlette_pin', 'starlette==0.50.0'),
                       'inline_snapshot==0.35.2', 'dirty_equals==0.11'], capture_output=True, text=True)
step('pip test tools', returncode=pip2.returncode, stderr=pip2.stderr[-800:])
ver = subprocess.run([sys.executable, '-c', 'import importlib.metadata as m; print(*(m.version(p) for p in ("swegemma", "adk-submission", "google-adk", "starlette")))'],
                     capture_output=True, text=True)
step('versions', out=ver.stdout.strip(), err=ver.stderr[-300:])

# 2. Bundles from flat files (<bundle>__<path, with -SLASH- for />).
AGENTS = Path('/kaggle/working/agents')
for name in CFG['bundles']:
    dst = AGENTS / name
    shutil.rmtree(dst, ignore_errors=True)
    dst.mkdir(parents=True)
    for src in HERE.glob(f'{name}__*'):
        target = dst / src.name.split('__', 1)[1].replace('-SLASH-', '/')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, target)

# 3. Local proxy to Kaggle's model proxy (uses the real MODEL_PROXY_* from this notebook's environment).
port = 8011
proxy = subprocess.Popen([sys.executable, str(HERE / 'api_proxy.py'), '--host', '127.0.0.1', '--port', str(port),
                          '--upstream', 'kaggle', '--log', str(OUT / 'api_calls.jsonl'),
                          '--spend-file', str(OUT / 'kaggle_spend.json'), '--spend-cap', str(CFG.get('spend_cap', 9.0))],
                         stdout=open(OUT / 'proxy.log', 'w'), stderr=subprocess.STDOUT)
time.sleep(3)
step('proxy started', alive=proxy.poll() is None)

# 4. One CLI process per bundle, all at once (same conditions for every arm), each with its own concurrency.
child_env = {**os.environ, 'MODEL_PROXY_URL': f'http://127.0.0.1:{port}/v1', 'MODEL_PROXY_API_KEY': 'local',
             'DEVLOOP_COMPETITION_DIR': str(DATA), 'DEVLOOP_WHEELS_DIR': str(DATA / 'wheels'),
             'OTEL_SDK_DISABLED': 'true', 'LITELLM_LOCAL_MODEL_COST_MAP': 'true'}
procs = {}
for name in CFG['bundles']:
    bundle = AGENTS / name
    ev = __import__('yaml').safe_load((bundle / 'eval_config.yaml').read_text())
    ev = ev.get('evaluation', ev)
    results = OUT / name
    cmd = [sys.executable, str(HERE / 'swegemma_hosted.py'), 'eval', '--tasks', str(DATA / 'tasks.jsonl'),
           '--snapshots-dir', str(DATA / 'snapshots'), '--submission-dir', str(bundle), '--results-dir', str(results),
           '--sandbox', 'subprocess', '--concurrency', str(CFG.get('concurrency', 1)), '--display', 'quiet',
           '--max-tool-calls', str(ev['max_tool_calls']), '--max-turns', str(ev['max_turns']),
           '--timeout-seconds', str(ev['timeout_seconds']),
           '--max-time-minutes', str(round(ev['max_time_minutes'] * CFG.get('time_scale', 1.0), 3)),
           '--task-ids', *CFG['tasks']]
    procs[name] = subprocess.Popen(cmd, env=child_env, stdout=open(OUT / f'{name}.console.log', 'w'),
                                   stderr=subprocess.STDOUT)
    step('started', bundle=name, tasks=len(CFG['tasks']))

def graded(name):
    rows = []
    for f in (OUT / name).glob('**/*task_results.jsonl'):
        rows += [json.loads(l) for l in open(f) if l.strip()]
    return rows


deadline = time.time() + CFG.get('max_minutes', 600) * 60
last_progress = time.time()
while any(p.poll() is None for p in procs.values()):
    if time.time() > deadline:
        for p in procs.values():
            p.terminate()
        step('runner time cap reached')
        break
    if time.time() - last_progress > 300:  # progress in the cell output (survives a lost editor connection)
        last_progress = time.time()
        print(time.strftime('%H:%M'), {n: f"{sum(r.get('resolved', False) for r in graded(n))}/{len(graded(n))}" for n in procs},
              flush=True)
    time.sleep(30)
for name, p in procs.items():
    rows = graded(name)
    step('finished', bundle=name, exit=p.returncode, resolved=sum(r.get('resolved', False) for r in rows), graded=len(rows))
    # Per-task results in the cell output too, so they survive even if /kaggle/working cannot be reached.
    print(name, ' '.join(f"{r['instance_id']}:{'P' if r.get('resolved') else 'F'}{'!' if r.get('error') else ''}"
                         for r in sorted(rows, key=lambda r: r['instance_id'])), flush=True)
try:
    print('spend', (OUT / 'kaggle_spend.json').read_text(), flush=True)
except OSError:
    pass
proxy.terminate()
log['finished'] = time.time()
save()
print('ai runner done:', OUT, flush=True)
