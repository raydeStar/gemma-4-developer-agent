"""CPU-only check of the c32-7m Kaggle 4xL4 screen kernel (no Kaggle calls, no model, no tasks).

1. runner compiles and pins the reviewed offline_runtime.py, L4 time_scale 0.75; 2. the staged bench dataset matches its
members.json; 3. bench files compile; 4. the queue fits a 12 h Kaggle session; 5. arms are exactly v2 and the packaged
c32-7m archive, 20 frozen tasks, 2 concurrent; 6. metadata is the reviewed kernel's plus a new id; 7. the only code change
from the reviewed c32-lean kernel is the docstring header.
"""
import ast, hashlib, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DATASET = ROOT / 'eval/dev-loop/20261026-c32-7m/swing20-c32-7m-vs-v2-kaggle/dataset'
OFFLINE = ROOT / 'eval/offline-wheels-20261016/dataset'
RUNNER = HERE / 'kernel/gemma_c32_7m_swing20_l4.py'
REVIEWED = ROOT / 'eval/dev-loop/20261025-c32lean/kaggle-l4/kernel'
PACKAGE = ROOT / 'eval/packages/v2-c32-7m-20261026/package.json'
V2_SHA = {'agent.yaml': '680799291cc7d156d06fb7bfb5577f683ccc0d555b00e8ddb662d577f9bfa5e4',
          'configs/sampling.yaml': '571a934e89911734927533f1d36cbcc7b8d493592febe63b217e911cf7ed4926',
          'eval_config.yaml': '916cf6cb34a6cc3de39837fa72cac681599b9ac2a3ee0b893adadfd36474c531',
          'prompts/system.md': '7f8dde62578a247ffbfc1a519b712ae65849fcfae1ee70c49e0628cab74cbef6'}
PANEL = ['pydicom_1000', 'marshmallow_1702', 'pvlib_1154', 'marshmallow_1810', 'pydicom_1050', 'pvlib_1165', 'pvlib_1193',
         'sqlfluff_2998', 'pydicom_800', 'pvlib_1349', 'pvlib_1606', 'sqlfluff_4151', 'pvlib_1707', 'pydicom_965',
         'sqlfluff_4834', 'pvlib_1224', 'pvlib_1589', 'sqlfluff_2419', 'sqlfluff_2573', 'sqlfluff_4753']
checks = {}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def flat(bundle, member):
    return DATASET / (bundle + '__' + member.replace('/', '-SLASH-'))


src = RUNNER.read_text(encoding='utf-8')
compile(src, str(RUNNER), 'exec')
consts = {n.targets[0].id: n.value.value for n in ast.parse(src).body
          if isinstance(n, ast.Assign) and isinstance(getattr(n, 'value', None), ast.Constant)
          and isinstance(n.targets[0], ast.Name)}
checks['offline runtime pinned'] = sha(OFFLINE / 'offline_runtime.py') == consts['OFFLINE_RUNTIME_SHA256']
checks['L4 time_scale 0.75'] = consts['TIME_SCALE_L4'] == 0.75

members = json.loads((DATASET / 'members.json').read_text())
checks['dataset matches members.json'] = all(sha(DATASET / n) == d for n, d in members.items())
for name in ('run_bench.py', 'bench_main_gemma.py', 'bench_heldout.py'):
    compile((DATASET / name).read_text(encoding='utf-8'), name, 'exec')
checks['bench files compile'] = True

queue = json.loads((DATASET / 'queue.json').read_text())
cfg = queue['configs']['full54']
checks['queue fits session'] = (queue['execution_cap_minutes'] + 60 < 12 * 60
                                and len(cfg['tasks']) * 8 * consts['TIME_SCALE_L4'] / 60 < 8)
checks['arms v2 vs c32-7m, frozen 20 tasks, 2 concurrent'] = (
    cfg['bundles'] == ['ext-budgetaware-v2', 'v2-c32-7m'] and cfg['concurrency'] == 2
    and cfg['task_parallel'] == 1 and len(cfg['tasks']) == 20 and sorted(cfg['tasks']) == sorted(PANEL))
package = json.loads(PACKAGE.read_text())['members']
checks['c32-7m files == packaged archive 12034feb'] = all(sha(flat('v2-c32-7m', m)) == d for m, d in package.items())
checks['v2 files == author V10 hashes'] = all(sha(flat('ext-budgetaware-v2', m)) == d for m, d in V2_SHA.items())

meta = json.loads((HERE / 'kernel/kernel-metadata.json').read_text())
ref = json.loads((REVIEWED / 'kernel-metadata.json').read_text())
checks['metadata = reviewed + new id'] = ({k: v for k, v in meta.items() if k not in ('id', 'title', 'code_file')} ==
                                          {k: v for k, v in ref.items() if k not in ('id', 'title', 'code_file')})

old = (REVIEWED / 'gemma_c32lean_swing15_l4.py').read_text(encoding='utf-8').splitlines()
new = src.splitlines()
checks['only the docstring header changed'] = len(old) == len(new) and [i for i, (a, b) in enumerate(zip(old, new)) if a != b] == [0, 2]

for k, v in checks.items():
    print(('PASS ' if v else 'FAIL ') + k)
(HERE / 'cpu-check.json').write_text(json.dumps(checks, indent=2))
