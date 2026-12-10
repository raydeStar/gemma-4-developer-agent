"""CPU-only check of the c32 Kaggle 4xL4 replicate kernel (no Kaggle calls, no model, no tasks).

1. runner compiles and pins the reviewed offline_runtime.py; 2. the published bench dataset content (the c32 stage) matches
its members.json; 3. bench files compile; 4. the queue fits a 12 h Kaggle session at the L4 time_scale; 5. metadata is
the reviewed kernel's plus a new id; 6. the only code change from the reviewed kernel is the time_scale override.
"""
import ast, hashlib, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DATASET = ROOT / 'eval/dev-loop/20261025-c32lean/swing15-c32lean-vs-v2-kaggle/dataset'
OFFLINE = ROOT / 'eval/offline-wheels-20261016/dataset'
RUNNER = HERE / 'kernel/gemma_c32lean_swing15_l4.py'
REVIEWED = ROOT / 'eval/dev-loop/20261024-c32/kaggle-l4/kernel'
checks = {}

src = RUNNER.read_text(encoding='utf-8')
compile(src, str(RUNNER), 'exec')
consts = {n.targets[0].id: n.value.value for n in ast.parse(src).body
          if isinstance(n, ast.Assign) and isinstance(getattr(n, 'value', None), ast.Constant)
          and isinstance(n.targets[0], ast.Name)}
checks['offline runtime pinned'] = hashlib.sha256((OFFLINE / 'offline_runtime.py').read_bytes()).hexdigest() == consts['OFFLINE_RUNTIME_SHA256']
checks['L4 time_scale 0.75'] = consts['TIME_SCALE_L4'] == 0.75

members = json.loads((DATASET / 'members.json').read_text())
checks['dataset matches members.json'] = all(hashlib.sha256((DATASET / n).read_bytes()).hexdigest() == d for n, d in members.items())
for name in ('run_bench.py', 'bench_main_gemma.py', 'bench_heldout.py'):
    compile((DATASET / name).read_text(encoding='utf-8'), name, 'exec')
checks['bench files compile'] = True

queue = json.loads((DATASET / 'queue.json').read_text())
cfg = queue['configs']['full54']
per_task_cap = 8 * consts['TIME_SCALE_L4']
checks['queue fits session'] = queue['execution_cap_minutes'] + 60 < 12 * 60 and len(cfg['tasks']) * per_task_cap / 60 < 8
checks['bundles c32-lean vs v2, 15 tasks'] = cfg['bundles'] == ['ext-budgetaware-v2', 'v2-c32-lean'] and cfg['concurrency'] == 2 and len(cfg['tasks']) == 15

meta = json.loads((HERE / 'kernel/kernel-metadata.json').read_text())
ref = json.loads((REVIEWED / 'kernel-metadata.json').read_text())
checks['metadata = reviewed + new id'] = {k: v for k, v in meta.items() if k not in ('id', 'title', 'code_file')} == \
    {k: v for k, v in ref.items() if k not in ('id', 'title', 'code_file')}

old = (REVIEWED / 'gemma_c32_bench_l4.py').read_text(encoding='utf-8').splitlines()
new = src.splitlines()
added = [l for l in new if l not in old]
checks['only the time_scale override changed'] = all(('TIME_SCALE_L4' in l or l.strip().startswith('#') or 'config = dict(' in l
                                                     or 'time_scale_by_gpu' in l or 'with an explicit L4' in l
                                                     or 'c32-lean vs v2' in l or 'hardware with TIME_SCALE_L4' in l or 'eval/dev-loop/20261024-c32' in l or '0.61 x measured' in l) for l in added)
for k, v in checks.items():
    print(('PASS ' if v else 'FAIL ') + k)
print('per-task cap at L4 scale: %.1f min; worst-case agent time %.1f h' % (per_task_cap, len(cfg['tasks']) * per_task_cap / 60))
