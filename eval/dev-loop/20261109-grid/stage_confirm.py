"""Stage the 21 Nov confirmation pairs for one grid cell, and check the staging (11 Nov 2026, Claude Opus 5.5).
CPU only; publishes and pushes nothing.

Plan (research/plan-20261109/PLAN_2026-11-09.md, "Promotion"; owner, 9 Nov: "Approved."): the best grid cell that is
no slower than the anchor gets two 23-task pairs against the anchor (v2-reads60) in the 21 Nov week under the existing
screen rule. This script stages that run once; the two pairs are versions 1 and 2 of the same kernel, as for the
earlier 23-task screens (eval/dev-loop/20261030-friday/README.md), fetched into out-v1 and out-v2.

  confirm-<cell>/dataset  prepare_screen.stage('v2-reads60', [<cell>]) on swing20 + canaries, then the cap set to
                          185 / 190 min as for the grid runs, the queue notes rewritten, members.json rehashed
  confirm-<cell>/kernel   the reviewed 23-task screen kernel with only its first docstring line changed; metadata with
                          only id (raydestar/gemma-confirm-<cell>-l4), title and code file changed

Then the checks of stage_check.py, for this folder: both arms byte-identical to their packaged archives (the cell's
from grid.json, v2-reads60's from eval/packages/v2-reads60-20261101); the 23 tasks of the finished v2-reads60 screen;
config as the reviewed screen with arms [v2-reads60, <cell>] and cap 185/190; members; common files and launch.py
(label and evidence slug only); kernel (line 1 only); label and slug used by no other staged run.
Writes confirm-<cell>/stage-check.json and refuses to overwrite a staged folder.

  python eval/dev-loop/20261109-grid/stage_confirm.py <cell> [--out <folder>] [--date YYYYMMDD]
      <cell>  a grid.json cell, e.g. v2r-t2048-c32 (the readout's top CANDIDATE)
      --out   stage somewhere else (an absolute path; used for the dry run of 11 Nov)
  python eval/dev-loop/20261109-grid/stage_confirm.py <cell> --check-only   (re-check a staged folder; launch_l4.py --check)
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'eval/dev-loop'))
import prepare_screen as ps  # noqa: E402

ANCHOR = 'v2-reads60'
ANCHOR_PACKAGE = ROOT / 'eval/packages/v2-reads60-20261101'
ANCHOR_SHA = 'e04d2560c5a48dbbb42faaf57a44e2071c2d5499357409cda90d2f364c9bec1b'
CAP, HARD_CAP = 185, 190
REF = ROOT / 'eval/dev-loop/20261030-friday/info23-v2-reads60-vs-v2'
REF_KERNEL = REF / 'kernel/gemma_info23_v2_reads60_l4.py'
GRID = json.loads((ROOT / 'research/plan-20261109/grid.json').read_text())
POLICY = json.loads((ROOT / 'experiments/process-v1/policy.json').read_text())
SCREEN = json.loads((ROOT / 'eval/dev-loop/screen_tasks.json').read_text())
LABEL_RE = re.compile(r"^LABEL='([^']*)'", re.M)
SLUG_RE = re.compile(r"^EVIDENCE_DATASET='([^']*)'", re.M)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def describe(cell):
    c = GRID[cell]
    think = 'thinking off' if c['thinking_budget'] == 0 else f"thinking {c['thinking_budget']}"
    return f"{cell} ({think}, {c['max_tool_calls']} calls)"


def names(cell):
    slug = f'gemma-confirm-{cell}-l4'
    return f'raydestar/{slug}', slug, 'gemma_confirm_' + cell.replace('-', '_') + '_l4.py'


def stage(cell, target, day):
    if cell not in GRID:
        raise SystemExit(f'{cell} is not a grid cell')
    label = f'grid-confirm-{cell}-vs-{ANCHOR}-{day}'
    if label in ps.staged_labels():
        raise SystemExit(f'{label} is already staged')
    info = ps.stage(ANCHOR, [cell], str(target), tasks='swing20', canaries=True, label=label)
    data = target / 'dataset'
    queue = json.loads((data / 'queue.json').read_text())
    note = (f'Grid confirmation pair (23 tasks: swing20 + canaries): {describe(cell)} vs {ANCHOR}, the anchor; the cell is '
            f'{ANCHOR} with only those settings changed. Two pairs = kernel versions 1 and 2 of this folder, read out '
            'under the 23-task screen rule (pooled net >= +3 ADVANCE). 2 arms concurrent per task, task_parallel=1. '
            'The Kaggle 4xL4 kernel overrides time_scale to 0.75. No promotion.')
    config = queue['configs']['full54']
    config['note'] = queue['purpose'] = note
    queue['execution_cap_minutes'], queue['hard_cap_minutes'] = CAP, HARD_CAP
    queue['cap_note'] = (f'Staged {day} for free Kaggle quota (owner, 9 Nov: "Approved." to the plan to 2 Dec): cap {CAP} min '
                         'of session (about 2.0 quota-h per 4xL4 session-hour), as for the grid runs.')
    (data / 'queue.json').write_text(json.dumps(queue, indent=2))
    (data / 'bench_config.json').write_text(json.dumps(config, indent=2))
    members = {p.name: sha(p.read_bytes()) for p in sorted(data.iterdir())
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (data / 'members.json').write_text(json.dumps(members, indent=2))

    kernel_id, slug, code = names(cell)
    kernel = target / 'kernel'
    kernel.mkdir()
    lines = REF_KERNEL.read_bytes().split(b'\n')
    assert lines[0].startswith(b'"""Kaggle 4xL4 held-out bench, v2-reads60 (bounded reads) vs v2')
    lines[0] = (f'"""Kaggle 4xL4 held-out bench, grid confirmation pair: {cell} vs {ANCHOR} on the 23-task screen '
                f'(swing20 + canaries; staged {day}): the staged queue on the scorer\'s').encode()
    (kernel / code).write_bytes(b'\n'.join(lines))
    compile((kernel / code).read_text(encoding='utf-8'), code, 'exec')
    meta = json.loads((REF / 'kernel/kernel-metadata.json').read_text())
    meta.update(id=kernel_id, title=slug, code_file=code)
    (kernel / 'kernel-metadata.json').write_text(json.dumps(meta, indent=2))
    return {'cell': cell, 'label': info['label'], 'evidence_dataset': info['evidence_dataset'], 'kernel': kernel_id,
            'tasks': info['tasks'], 'files': len(members)}


def differing_lines(a, b):
    la, lb = a.split(b'\n'), b.split(b'\n')
    return None if len(la) != len(lb) else [i for i, (x, y) in enumerate(zip(la, lb)) if x != y]


def check(cell, target):
    checks = {}
    d, k = target / 'dataset', target / 'kernel'
    ok = sha((ANCHOR_PACKAGE / 'submission.zip').read_bytes()) == ANCHOR_SHA
    ok &= sha((ROOT / GRID[cell]['package'] / 'submission.zip').read_bytes()) == GRID[cell]['archive_sha256']
    for arm, package in ((ANCHOR, ANCHOR_PACKAGE), (cell, ROOT / GRID[cell]['package'])):
        with zipfile.ZipFile(package / 'submission.zip') as z:
            packed = {name: z.read(name) for name in z.namelist()}
        staged = {p.name[len(arm) + 2:].replace('-SLASH-', '/'): p.read_bytes() for p in d.glob(arm + '__*')}
        ok &= staged == packed and len(staged) == 5
    checks['both arms are byte-identical to their packaged archives (v2-reads60 e04d2560; the cell as in grid.json)'] = bool(ok)

    ref_q = json.loads((REF / 'dataset/queue.json').read_text())
    q = json.loads((d / 'queue.json').read_text())
    c, ref_c = q['configs']['full54'], ref_q['configs']['full54']
    tasks = c['tasks']
    checks['the 23 tasks of the finished v2-reads60 screen, in order; none excluded or flagged'] = (
        tasks == ref_c['tasks'] == q['full54_tasks'] and len(tasks) == 23
        and not set(tasks) & (set(POLICY['excluded_task_ids']) | set(SCREEN['flagged'])))
    same = all(c[key] == ref_c[key] for key in ('mode', 'task_source', 'bench_dataset', 'heldout_work', 'concurrency',
                                                 'task_parallel', 'model_handle', 'time_scale', 'time_scale_by_gpu',
                                                 'max_bench_minutes'))
    checks['arms [v2-reads60, cell], two concurrent; other config as the reviewed screen; cap 185/190'] = (
        same and c['bundles'] == [ANCHOR, cell] and c['concurrency'] == 2 and c['task_parallel'] == 1
        and q['execution_cap_minutes'] == CAP and q['hard_cap_minutes'] == HARD_CAP and q['phases'] == ['full54']
        and json.loads((d / 'bench_config.json').read_text()) == c)

    members = json.loads((d / 'members.json').read_text())
    files = {p.name: sha(p.read_bytes()) for p in d.iterdir() if p.name not in ('members.json', 'dataset-metadata.json')}
    checks['members.json hashes every dataset file'] = members == files and len(files) == 20

    common = [p.name for p in (REF / 'dataset').iterdir() if '__' not in p.name
              and p.name not in ('members.json', 'queue.json', 'bench_config.json', 'launch.py')]
    launch = (d / 'launch.py').read_bytes()
    diff = differing_lines((REF / 'dataset/launch.py').read_bytes(), launch)
    changed = [launch.split(b'\n')[i].decode() for i in diff or []]
    label, slug = LABEL_RE.findall(launch.decode()), SLUG_RE.findall(launch.decode())
    checks['other dataset files equal the reviewed screen; launch.py differs only in label and evidence slug'] = (
        all((d / f).read_bytes() == (REF / 'dataset' / f).read_bytes() for f in common) and len(common) == 8
        and diff is not None and len(changed) == 2 and changed[0].startswith('LABEL=')
        and changed[1].startswith('EVIDENCE_DATASET=') and len(label) == 1 and len(slug) == 1
        and label[0].startswith(f'grid-confirm-{cell}-vs-{ANCHOR}-'))

    kernel_id, title, code = names(cell)
    kd = differing_lines(REF_KERNEL.read_bytes(), (k / code).read_bytes())
    meta = json.loads((k / 'kernel-metadata.json').read_text())
    ref_meta = json.loads((REF / 'kernel/kernel-metadata.json').read_text())
    checks['kernel is the reviewed screen kernel but for line 1; metadata but for id, title, code file'] = (
        kd == [0] and cell.encode() in (k / code).read_bytes().split(b'\n')[0]
        and {x: y for x, y in meta.items() if x not in ('id', 'title', 'code_file')}
        == {x: y for x, y in ref_meta.items() if x not in ('id', 'title', 'code_file')}
        and (meta['id'], meta['title'], meta['code_file']) == (kernel_id, title, code)
        and meta['enable_internet'] is False and meta['machine_shape'] == 'NvidiaL4')

    others = set()
    for path in (ROOT / 'eval/dev-loop').glob('**/dataset/launch.py'):
        if target not in path.parents:
            text = path.read_text(encoding='utf-8', errors='replace')
            others.update(LABEL_RE.findall(text) + SLUG_RE.findall(text))
    checks['label and evidence dataset used by no other staged run'] = not (set(label) | set(slug)) & others
    checks['the cell is a grid cell with thoughts carried, not the anchor itself'] = (
        cell in GRID and GRID[cell]['carry_thoughts'] and cell != ANCHOR)
    for name, good in checks.items():
        print(('PASS ' if good else 'FAIL ') + name)
    print(f"{sum(checks.values())}/{len(checks)} {'ALL PASS' if all(checks.values()) else 'SOME FAILED'}")
    (target / 'stage-check.json').write_text(json.dumps(checks, indent=1))
    return all(checks.values())


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cell')
    ap.add_argument('--out')
    ap.add_argument('--date', default=datetime.date.today().strftime('%Y%m%d'))
    ap.add_argument('--check-only', action='store_true')
    a = ap.parse_args()
    target = Path(a.out) if a.out else HERE / f'confirm-{a.cell}'
    if a.check_only:
        sys.exit(0 if check(a.cell, target) else 1)
    if target.exists():
        raise SystemExit(f'{target} exists; refusing to overwrite')
    print(json.dumps(stage(a.cell, target, a.date)), flush=True)
    sys.exit(0 if check(a.cell, target) else 1)
