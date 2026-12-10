"""CPU-only check of the Kaggle held-out kernel (no Kaggle calls, no model, no tasks).

  python eval/kaggle-heldout-bench/cpu_check.py [--build-fallback]

1. The runner compiles; 2. the local copy of the bench dataset matches its members.json (it is the published
gemma-day-20261014 content); 2b. the runner pins the staged offline_runtime.py (setup_install.py is not run:
the kernel is offline, 2026-10-16); 3. run_bench.py / bench_main_gemma.py / bench_heldout.py compile; 4. the queue fits a
12 h Kaggle session; 5. kernel metadata is consistent; 6. the notebook-A fallback embeds the current runner.
"""
import ast, hashlib, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATASET = ROOT / 'eval/dev-loop/full54-v5l-vs-budgetfit-20261016/dataset'  # published v13 (sizes match)
OFFLINE = ROOT / 'eval/offline-wheels-20261016/dataset'
RUNNER = HERE / 'kernel/gemma_heldout_bench_l4.py'
FALLBACK = HERE / 'kernel-notebook-a-fallback'

src = RUNNER.read_text(encoding='utf-8')
compile(src, str(RUNNER), 'exec')
pinned = next(n.value.value for n in ast.parse(src).body
              if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'OFFLINE_RUNTIME_SHA256')
assert hashlib.sha256((OFFLINE / 'offline_runtime.py').read_bytes()).hexdigest() == pinned, 'offline runtime pin stale'
assert 'setup_install.py' not in [n.value for n in ast.walk(ast.parse(src))
                                  if isinstance(n, ast.Constant) and isinstance(n.value, str)], 'runner runs setup_install'
print('runner compiles')

members = json.loads((DATASET / 'members.json').read_text())
for name, digest in members.items():
    assert hashlib.sha256((DATASET / name).read_bytes()).hexdigest() == digest, name
print('local dataset matches members.json:', len(members), 'files')
for name in ('run_bench.py', 'bench_main_gemma.py', 'bench_heldout.py', 'bench_entry_gemma.py'):
    compile((DATASET / name).read_text(encoding='utf-8'), name, 'exec')
for needle in ("/content/kaggle_input/datasets/", "/content/py312/bin/py-spy"):
    assert needle in (DATASET / 'run_bench.py').read_text(), needle
print('offline runtime pinned + bench files compile')

queue = json.loads((DATASET / 'queue.json').read_text())
assert queue['execution_cap_minutes'] + 60 < 720
for phase in queue['phases']:
    c = queue['configs'][phase]
    assert c['task_source'] == 'heldout' and c['task_parallel'] == 1 and c['concurrency'] == 2 and c['time_scale'] == 1.0
    assert c['model_handle'] == 'google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2'
    assert c['heldout_work'].startswith('/content/') and c['max_bench_minutes'] < queue['execution_cap_minutes']
    print('phase', phase, c['bundles'], len(c['tasks']), 'tasks; cap', queue['execution_cap_minutes'], 'min')

meta = json.loads((HERE / 'kernel/kernel-metadata.json').read_text())
assert meta['code_file'] == RUNNER.name and meta['enable_internet'] is False and meta['enable_gpu']
assert meta['competition_sources'] == ['gemma-4-developer-agent']  # 4xL4 is granted only with it attached
assert meta['machine_shape'] == 'NvidiaL4' and meta['docker_image'].endswith(
    '37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461')
assert {'raydestar/gemma-day-20261014', 'raydestar/gemma-heldout',
        'metric/gemma-4-developer-agent-wheelhouse', 'raydestar/gemma-offline-wheels-20261016'} <= set(meta['dataset_sources'])
print('kernel metadata ok')

pulled = json.loads((HERE / 'pulled/notebook-a/kernel-metadata.json').read_text())
nb_name = pulled['code_file']
if '--build-fallback' in sys.argv:
    FALLBACK.mkdir(exist_ok=True)
    fb = {**pulled, 'enable_internet': False, 'dataset_sources': meta['dataset_sources'],
          'competition_sources': meta['competition_sources'], 'model_sources': meta['model_sources']}
    (FALLBACK / 'kernel-metadata.json').write_text(json.dumps(fb, indent=2) + '\n')
    nb = {'cells': [{'cell_type': 'markdown', 'metadata': {}, 'source': ['# Held-out bench on 4xL4 (runner: '
                     'eval/kaggle-heldout-bench/kernel/gemma_heldout_bench_l4.py)']},
                    {'cell_type': 'code', 'execution_count': None, 'metadata': {}, 'outputs': [],
                     'source': src.splitlines(keepends=True)}],
          'metadata': json.loads((HERE / 'pulled/notebook-a' / nb_name).read_text())['metadata'],
          'nbformat': 4, 'nbformat_minor': 4}
    (FALLBACK / nb_name).write_text(json.dumps(nb, indent=1) + '\n')
nb = json.loads((FALLBACK / nb_name).read_text())
assert ''.join(nb['cells'][1]['source']) == src, 'fallback notebook is stale: rerun with --build-fallback'
fb = json.loads((FALLBACK / 'kernel-metadata.json').read_text())
assert fb['id'] == pulled['id'] and fb['docker_image'] == pulled['docker_image'] and fb['enable_internet'] is False
print('notebook-A fallback embeds the current runner')
print('ALL CPU CHECKS PASSED')
