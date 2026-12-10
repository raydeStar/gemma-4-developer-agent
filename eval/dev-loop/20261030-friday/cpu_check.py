"""CPU-only check of the Kaggle 4xL4 runs staged for the Fri 30 Oct quota reset (no Kaggle calls, no model, no tasks).
Three staged 26 Oct (optA, optB, confirm); the v24 screen added 27 Oct; the c32 confirm (owner F2) and the c32-7m5 23-task screen added 29 Oct;
the v2-shell (Codex T1) 23-task screen added 31 Oct; the v2-reads60 23-task screen added 1 Nov; the v2-reads60 full54
confirmation added 7 Nov; the v2-c32-reads60 vs v2-c32 full54 confirmation added 9 Nov (replaces it at the 14 Nov reset).

Per run: runner compiles, pins the reviewed offline_runtime.py, L4 time_scale 0.75; staged dataset matches members.json;
bench files compile; the queue fits a 12 h session; arms and task count are as planned; every arm's files equal its
packaged archive (or the author's V10 hashes for v2); metadata is the reviewed kernel's plus a new id; the only code
change from the reviewed c32-7m kernel is the first docstring line.
"""
import ast, hashlib, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OFFLINE = ROOT / 'eval/offline-wheels-20261016/dataset'
REVIEWED = ROOT / 'eval/dev-loop/20261026-c32-7m/kaggle-l4/kernel'
V2_SHA = {'agent.yaml': '680799291cc7d156d06fb7bfb5577f683ccc0d555b00e8ddb662d577f9bfa5e4',
          'configs/sampling.yaml': '571a934e89911734927533f1d36cbcc7b8d493592febe63b217e911cf7ed4926',
          'eval_config.yaml': '916cf6cb34a6cc3de39837fa72cac681599b9ac2a3ee0b893adadfd36474c531',
          'prompts/system.md': '7f8dde62578a247ffbfc1a519b712ae65849fcfae1ee70c49e0628cab74cbef6'}
PACKAGES = {'v2-c32-7m': 'eval/packages/v2-c32-7m-20261026', 'v2-k1024': 'eval/packages/v2-k1024-20261026',
            'v2-c32-7m-k1024': 'eval/packages/v2-c32-7m-k1024-20261026', 'ext-idris-v24': 'eval/packages/ext-idris-v24-20261027',
            'v2-c32': 'eval/packages/v2-c32-20261024', 'v2-c32-7m5': 'eval/packages/v2-c32-7m5-20261029',
            'v2-shell': 'eval/packages/v2-shell-20261031', 'v2-reads60': 'eval/packages/v2-reads60-20261101',
            'v2-c32-reads60': 'eval/packages/v2-c32-reads60-20261109'}
SWING20 = ['pydicom_1000', 'marshmallow_1702', 'pvlib_1154', 'marshmallow_1810', 'pydicom_1050', 'pvlib_1165',
           'pvlib_1193', 'sqlfluff_2998', 'pydicom_800', 'pvlib_1349', 'pvlib_1606', 'sqlfluff_4151', 'pvlib_1707',
           'pydicom_965', 'sqlfluff_4834', 'pvlib_1224', 'pvlib_1589', 'sqlfluff_2419', 'sqlfluff_2573', 'sqlfluff_4753']
# 23-task screen (29 Oct): swing20 from screen_tasks.json plus its 3 canaries = every non-flagged full54 task solved at least
# once in 11 full54 runs (the other 30 were never solved in 25 tries each).
_TABLE = json.loads((ROOT / 'eval/dev-loop/screen_tasks.json').read_text())
INFO23 = sorted(set(_TABLE['swing20']) | set(_TABLE['canaries']))
RUNS = {
    'optA-swing20-v2k1024-vs-v2': (['ext-budgetaware-v2', 'v2-k1024'], sorted(SWING20), 145),
    'optB-swing20-c327mk1024-vs-c327m': (['v2-c32-7m', 'v2-c32-7m-k1024'], sorted(SWING20), 145),
    'confirm-full54-c327m-vs-v2': (['ext-budgetaware-v2', 'v2-c32-7m'], None, 400),
    'v24-swing20-v24-vs-v2': (['ext-budgetaware-v2', 'ext-idris-v24'], sorted(SWING20), 145),  # added 2026-10-27
    'confirm-full54-c32-vs-v2': (['ext-budgetaware-v2', 'v2-c32'], None, 400),  # added 2026-10-29 (owner F2)
    'info23-c32-7m5-vs-v2': (['ext-budgetaware-v2', 'v2-c32-7m5'], INFO23, 165),  # 2026-10-29
    'info23-v2-shell-vs-v2': (['ext-budgetaware-v2', 'v2-shell'], INFO23, 165),  # 2026-10-31 (owner: "Yes, build T1")
    'info23-v2-reads60-vs-v2': (['ext-budgetaware-v2', 'v2-reads60'], INFO23, 165),  # 2026-11-01 (owner: "Yes, build it")
    'confirm-full54-v2reads60-vs-v2': (['ext-budgetaware-v2', 'v2-reads60'], None, 400),  # 2026-11-07 (owner: "Yes, at reset")
    'confirm-full54-c32reads60-vs-c32': (['v2-c32', 'v2-c32-reads60'], None, 400),  # 2026-11-09 (owner: "Yes, switch it")
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


ref_meta = json.loads((REVIEWED / 'kernel-metadata.json').read_text())
ref_code = (REVIEWED / 'gemma_c32_7m_swing20_l4.py').read_text(encoding='utf-8').splitlines()
full54 = json.loads((ROOT / 'eval/dev-loop/screen_tasks.json').read_text())
all_ok = True
report = {}
for run, (bundles, tasks, cap) in RUNS.items():
    base = HERE / run
    data, kdir = base / 'dataset', base / 'kernel'
    meta = json.loads((kdir / 'kernel-metadata.json').read_text())
    runner = kdir / meta['code_file']
    src = runner.read_text(encoding='utf-8')
    compile(src, str(runner), 'exec')
    consts = {n.targets[0].id: n.value.value for n in ast.parse(src).body
              if isinstance(n, ast.Assign) and isinstance(getattr(n, 'value', None), ast.Constant)
              and isinstance(n.targets[0], ast.Name)}
    checks = {}
    checks['offline runtime pinned'] = sha(OFFLINE / 'offline_runtime.py') == consts['OFFLINE_RUNTIME_SHA256']
    checks['L4 time_scale 0.75'] = consts['TIME_SCALE_L4'] == 0.75
    members = json.loads((data / 'members.json').read_text())
    checks['dataset matches members.json'] = all(sha(data / n) == d for n, d in members.items())
    for name in ('run_bench.py', 'bench_main_gemma.py', 'bench_heldout.py'):
        compile((data / name).read_text(encoding='utf-8'), name, 'exec')
    checks['bench files compile'] = True
    queue = json.loads((data / 'queue.json').read_text())
    cfg = queue['configs']['full54']
    checks['queue cap as planned and fits session'] = (queue['execution_cap_minutes'] == cap
                                                       and queue['execution_cap_minutes'] + 60 < 12 * 60)
    want_tasks = tasks if tasks is not None else sorted(cfg['tasks'])
    checks['arms and tasks as planned'] = (cfg['bundles'] == bundles and cfg['concurrency'] == 2 and cfg['task_parallel'] == 1
                                           and sorted(cfg['tasks']) == want_tasks
                                           and (tasks is not None or len(cfg['tasks']) == 54))
    files_ok = True
    for b in bundles:
        want = V2_SHA if b == 'ext-budgetaware-v2' else json.loads((ROOT / PACKAGES[b] / 'package.json').read_text())['members']
        files_ok &= all(sha(data / (b + '__' + m.replace('/', '-SLASH-'))) == d for m, d in want.items())
    checks['arm files == packaged archives / author V10'] = files_ok
    checks['metadata = reviewed + new id'] = ({k: v for k, v in meta.items() if k not in ('id', 'title', 'code_file')} ==
                                              {k: v for k, v in ref_meta.items() if k not in ('id', 'title', 'code_file')}
                                              and meta['id'] != ref_meta['id'])
    new = src.splitlines()
    checks['only the first docstring line changed'] = len(new) == len(ref_code) and [
        i for i, (a, b) in enumerate(zip(ref_code, new)) if a != b] == [0]
    report[run] = checks
    for k, v in checks.items():
        all_ok &= v
        print(('PASS ' if v else 'FAIL ') + run + ': ' + k)
(HERE / 'cpu-check.json').write_text(json.dumps(report, indent=2))
print('ALL PASS' if all_ok else 'SOME FAILED')
