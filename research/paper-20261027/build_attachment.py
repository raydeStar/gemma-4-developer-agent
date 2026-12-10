"""Build the paper's attachment (owner, 9 Nov: "Scripts, ids masked") and check it reproduces our numbers (Claude).

Writes attachment/data.json from the same run metadata the paper's scripts read (runs.py; no task content), with the 54
task ids masked as T01..T54 in order of v2's shrunk success rate (as in Figure 1). Then runs attachment/paper_models.py
in a subprocess and checks its output against the committed c1_power.json, c32_pooled.json and c2_maxofn.json.
Finally scans every attachment file for real task ids, internal paths and other accounts' names. This builder and the
mask stay in the repository; only attachment/ is published.

  python -I research/paper-20261027/build_attachment.py   (from the workspace root) -> review/attachment_check.json
"""
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import c1_power as C  # noqa: E402
import c32_pooled as P  # noqa: E402
import runs as R  # noqa: E402

OUT = HERE / 'attachment'
TASK_RE = re.compile(r'(pydicom|pvlib|sqlfluff|marshmallow|astroid|pylint|requests|flask|django|sympy|xarray|sphinx|'
                     r'seaborn|matplotlib|pytest|scikit|fastapi)[_-]\d+', re.I)
FORBIDDEN = ('eval/', 'research/', 'C:\\', '/mnt/', 'raydestar', 'icfoer', 'cosmorin', 'Ayric', 'STATUS.md')


def build():
    all_runs = R.runs()
    t = C.tallies(all_runs)
    p, _ = C.eb_rates(t)
    order = sorted(t, key=lambda k: (-p[k], k))
    mask = {k: f'T{i + 1:02d}' for i, k in enumerate(order)}
    m = lambda ks: sorted(mask[k] for k in ks)  # noqa: E731
    data = {'note': ('Metadata only, from the paper "Small effects under a hard wall". Task ids are masked as T01..T54 '
                     'in order of v2\'s shrunk success rate (T01 highest). solved/n: v2 solves and episodes per task over '
                     'all our runs. swing20: the 20-task screening panel. Paired runs list their task sets and the net '
                     '(variant solves minus v2 solves on those tasks).'),
            'tasks': [{'id': mask[k], 'solved': t[k][0], 'n': t[k][1], 'swing20': k in C.SWING20} for k in order]}

    pairs = []
    for name, r in all_runs.items():
        rows = {(e['bundle'], e['task']): e for e in r['rows'] if not e.get('infra')}
        for b in r['bundles']:
            if b.endswith('-rep') and b[:-4] in r['bundles']:
                tasks = sorted(k for (bb, k) in rows if bb == b and (b[:-4], k) in rows)
                net = sum(R.solved(rows[(b, k)]) - R.solved(rows[(b[:-4], k)]) for k in tasks)
                pairs.append({'run': name, 'arm': b[:-4], 'arm_is_v2': b[:-4] == R.V2, 'tasks': m(tasks),
                              'net_rep_minus_orig': net})
    data['identical_arm_pairs'] = pairs

    counts = []
    for name, r in all_runs.items():
        rows = [e for e in r['rows'] if e['bundle'] == R.V2 and not e.get('infra') and e['task'] in C.FULL54]
        if len(rows) == 54:
            counts.append({'run': name, 'hw': r['hw'], 'time_scale': r['time_scale'], 'solved': sum(map(R.solved, rows))})
    data['v2_full54_counts'] = counts

    variants = {}
    for name, r in all_runs.items():
        rows = {(e['bundle'], e['task']): e for e in r['rows'] if not e.get('infra')}
        if R.V2 not in r['bundles']:
            continue
        for b in r['bundles']:
            if b in C.V2_ARMS or b.endswith('-rep'):
                continue
            tasks = sorted(k for (bb, k) in rows if bb == b and (R.V2, k) in rows and k in p)
            net = sum(R.solved(rows[(b, k)]) - R.solved(rows[(R.V2, k)]) for k in tasks)
            variants.setdefault(b, []).append({'run': name, 'tasks': m(tasks), 'net': net})
    data['variants_vs_v2'] = variants

    c1 = json.loads((HERE / 'c1_power.json').read_text())
    named = [(r['run'], all_runs[r['run']]) for r in c1['variants_vs_v2'][P.CAND]['runs']]
    for out_dir in sorted(P.F2.glob('out-v*')):
        for root in sorted(out_dir.glob('*/working/full54')):
            run = R._load_new(root.relative_to(R.ROOT).as_posix(), 'Kaggle 4xL4 conc2')
            run['rows'] = [e for e in run['rows'] if e['task'] not in R.EXCLUDED]
            named.append((f'F2 {out_dir.name}', run))
    c32 = []
    for name, run in named:
        tasks, net = P.paired(run)
        c32.append({'run': name, 'tasks': m([k for k in tasks if k in p]), 'net': net})
    data['c32_all_paired_runs'] = c32
    OUT.mkdir(exist_ok=True)
    (OUT / 'data.json').write_text(json.dumps(data, indent=1), encoding='utf-8')
    return mask


def check(mask):
    proc = subprocess.run([sys.executable, '-I', str(OUT / 'paper_models.py')], capture_output=True, text=True)
    got = json.loads((OUT / 'paper_models_out.json').read_text(encoding='utf-8'))
    pw, mx = got['power_model'], got['maxofn_model']
    c1 = json.loads((HERE / 'c1_power.json').read_text())
    c32 = json.loads((HERE / 'c32_pooled.json').read_text())
    c2 = json.loads((HERE / 'c2_maxofn.json').read_text())
    strip = lambda d: {k: v for k, v in d.items() if k != 'runs'}  # noqa: E731
    rules_c1 = c1['our_rules']
    checks = {
        'script runs with the standard library only (exit 0)': proc.returncode == 0,
        'per-task tallies and p match c1_power.json under the mask':
            {mask[k]: v for k, v in c1['per_task'].items()} == pw['per_task'],
        'episodes, prior, expected solves match': all(pw[k] == c1[k] for k in (
            'episodes', 'tasks', 'prior', 'expected_v2_solves_full54', 'expected_v2_solves_swing20')),
        'identical-arm pairs match': pw['identical_arm_pairs'] == c1['identical_arm_pairs'],
        'v2 full54 counts match': pw['v2_full54_counts'] == c1['v2_full54_counts'],
        'power table matches': pw['power'] == c1['power'],
        'confirmation and screen rules match': (
            pw['our_rules']['confirm (full54 x2): CONFIRMED at pooled >= +3'] == rules_c1['confirm (full54 x2): CONFIRMED at pooled >= +3']
            and pw['our_rules']['swing20 screen x1: ADVANCE needs net >= +2'] == rules_c1['v24 screen (swing20 x1): ADVANCE needs net >= +2']),
        'every variant pooled against v2 matches': pw['variants_vs_v2'] == c1['variants_vs_v2'],
        'pairs for 80% power match': pw['full54_pairs_for_80pct_power_at_5pct_fpr'] == c1['full54_pairs_for_80pct_power_at_5pct_fpr'],
        'c32 six-run pooling matches c32_pooled.json': (
            strip(pw['c32_all_paired_runs']) == {k: v for k, v in c32.items() if k not in ('runs', 'candidate')}
            and pw['c32_all_paired_runs']['runs'] == c32['runs']),
        'max-of-N models match c2_maxofn.json': mx['models'] == json.loads(json.dumps(c2['models']))
            and mx['board_26_oct'] == c2['board_26_oct'],
    }
    leaks = {}
    write_kernel()
    for f in sorted(p for p in OUT.rglob('*') if p.is_file()):
        if f.name != 'kernel-metadata.json':  # push config (names the owner's account), not published content
            text = f.read_text(encoding='utf-8')
            hits = sorted(set(TASK_RE.findall(text))) + [w for w in FORBIDDEN if w in text]
            hits += [k for k in mask if k in text]
            if hits:
                leaks[f.name] = hits
    checks['no real task id, internal path or other account name in any attachment file'] = not leaks
    checks['Kaggle kernel (data inline) runs from an empty folder and writes the same output'] = kernel_check()
    for k, v in checks.items():
        print(('PASS ' if v else 'FAIL ') + k)
    print(f"{sum(checks.values())}/{len(checks)} {'ALL PASS' if all(checks.values()) else 'SOME FAILED'}")
    if proc.returncode:
        print(proc.stderr[-2000:])
    (HERE / 'review/attachment_check.json').write_text(json.dumps({'checks': checks, 'leaks': leaks,
                                                                   'stdout': proc.stdout}, indent=2))


KERNEL = OUT / 'kaggle'
KERNEL_ID = 'raydestar/gemma-agent-paper-models'
KERNEL_FILE = 'gemma_agent_paper_models.py'


def write_kernel():
    """attachment/kaggle/: paper_models.py with data.json inline, as a private CPU script kernel (no inputs, no internet)."""
    src = (OUT / 'paper_models.py').read_text(encoding='utf-8')
    data = (OUT / 'data.json').read_text(encoding='utf-8')
    tail = "\n\nif __name__ == '__main__':\n    main()\n"
    assert src.endswith(tail) and "'''" not in data
    code = (src[:-len(tail)] + "\n\n# data.json, inline so the notebook needs no attached dataset.\nDATA_JSON = r'''" + data
            + "'''\n\nif __name__ == '__main__':\n    main(json.loads(DATA_JSON), Path.cwd())\n")
    KERNEL.mkdir(exist_ok=True)
    (KERNEL / KERNEL_FILE).write_text(code, encoding='utf-8')
    meta = {'id': KERNEL_ID, 'title': 'Gemma agent paper models', 'code_file': KERNEL_FILE, 'language': 'python',
            'kernel_type': 'script', 'is_private': True, 'enable_gpu': False, 'enable_tpu': False,
            'enable_internet': False, 'keywords': [], 'dataset_sources': [], 'kernel_sources': [],
            'competition_sources': [], 'model_sources': []}
    (KERNEL / 'kernel-metadata.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')


def kernel_check():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run([sys.executable, '-I', str(KERNEL / KERNEL_FILE)], cwd=tmp, capture_output=True, text=True)
        out = Path(tmp) / 'paper_models_out.json'
        return proc.returncode == 0 and out.is_file() and json.loads(out.read_text(encoding='utf-8')) == json.loads(
            (OUT / 'paper_models_out.json').read_text(encoding='utf-8'))


if __name__ == '__main__':
    check(build())
