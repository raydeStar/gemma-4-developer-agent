"""Stage grid runs 1-4 for the 14 Nov week (11 Nov 2026, Claude Fable 5.2). CPU only; publishes and pushes nothing.

Each run is two grid cells on the 23-task screen panel (swing20 + the 3 canaries), both arms concurrent per task, on
Kaggle 4xL4 at the calibrated two-arm time scale 0.75 (set by the kernel). There is no anchor arm: the anchor's record
on this panel is the reference (research/plan-20261109/PLAN_2026-11-09.md, section 3). Run order as revised on outside
evidence (research/plan-20261109/EXTERNAL_EVIDENCE_2026-11-10.md).

Per run, under eval/dev-loop/20261109-grid/run<N>/:
  dataset/  prepare_screen.stage() output (the first cell rides in its "baseline" slot, which the bench treats like any
            other arm), then the session cap raised to 185 min with a cap note, the queue notes rewritten for a grid
            run, and members.json rehashed.
  kernel/   the reviewed 23-task screen kernel (info23-v2-reads60-vs-v2) with only its first docstring line changed,
            and its metadata with only the id, title and code file changed.
The cap is 185 min, not the earlier screens' 165: those sessions took 133-138 min with v2-class arms, the session is
the sum over tasks of the slower arm plus about 10 min, and a cell with more calls can run every task to the 6-minute
scaled time cap (23 x about 400 s + 10 min = about 165 min). A run cut off by its cap is wasted.

  python eval/dev-loop/20261109-grid/stage_runs.py   (from the workspace root; refuses to overwrite a staged run)
"""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'eval/dev-loop'))
import prepare_screen as ps  # noqa: E402

RUNS = {1: ('v2r-t2048-c32', 'v2r-t0-c60'), 2: ('v2r-t512-c44', 'v2r-t2048-c44'),
        3: ('v2r-t1024-c44', 'v2r-t0-c44'), 4: ('v2r-t512-c60', 'v2r-t1024-c60')}
STAGED = '20261111'
CAP, HARD_CAP = 185, 190
REF = ROOT / 'eval/dev-loop/20261030-friday/info23-v2-reads60-vs-v2'
REF_KERNEL = REF / 'kernel/gemma_info23_v2_reads60_l4.py'
GRID = json.loads((ROOT / 'research/plan-20261109/grid.json').read_text())


def label(n):
    return f'grid-run{n}-' + '-and-'.join(RUNS[n]) + f'-{STAGED}'


def describe(cell):
    c = GRID[cell]
    think = 'thinking off' if c['thinking_budget'] == 0 else f"thinking {c['thinking_budget']}"
    return f"{cell} ({think}, {c['max_tool_calls']} calls)"


def stage_run(n):
    a, b = RUNS[n]
    target = HERE / f'run{n}'
    if label(n) in ps.staged_labels():
        raise SystemExit(f'{label(n)} is already staged')
    info = ps.stage(a, [b], str(target), tasks='swing20', canaries=True, label=label(n))
    data = target / 'dataset'
    queue = json.loads((data / 'queue.json').read_text())
    note = (f'Operating-point grid run {n} (23 tasks: swing20 + canaries): {describe(a)} and {describe(b)}, both '
            'v2-reads60 with only those settings changed; no anchor arm (the anchor record on this panel is the '
            'reference). 2 arms concurrent per task, task_parallel=1. The Kaggle 4xL4 kernel overrides time_scale to '
            '0.75. No promotion.')
    config = queue['configs']['full54']
    config['note'] = queue['purpose'] = note
    queue['execution_cap_minutes'], queue['hard_cap_minutes'] = CAP, HARD_CAP
    queue['cap_note'] = (f'Staged 2026-11-11 for free Kaggle quota (owner, 9 Nov: "Approved." to the plan to 2 Dec): cap {CAP} '
                         'min of session (about 2.0 quota-h per 4xL4 session-hour), 20 min above the earlier 23-task '
                         'screens because cells with more calls can run more tasks to the time cap.')
    (data / 'queue.json').write_text(json.dumps(queue, indent=2))
    (data / 'bench_config.json').write_text(json.dumps(config, indent=2))
    members = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(data.iterdir())
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (data / 'members.json').write_text(json.dumps(members, indent=2))

    kernel = target / 'kernel'
    kernel.mkdir()
    lines = REF_KERNEL.read_bytes().split(b'\n')
    assert lines[0].startswith(b'"""Kaggle 4xL4 held-out bench, v2-reads60 (bounded reads) vs v2')
    lines[0] = (f'"""Kaggle 4xL4 held-out bench, operating-point grid run {n}: {a} and {b} on the 23-task screen '
                f'(swing20 + canaries; staged 2026-11-11), no anchor arm: the staged queue on the scorer\'s').encode()
    code = f'gemma_grid_run{n}_l4.py'
    (kernel / code).write_bytes(b'\n'.join(lines))
    compile((kernel / code).read_text(encoding='utf-8'), code, 'exec')
    meta = json.loads((REF / 'kernel/kernel-metadata.json').read_text())
    meta.update(id=f'raydestar/gemma-grid-run{n}-l4', title=f'gemma-grid-run{n}-l4', code_file=code)
    (kernel / 'kernel-metadata.json').write_text(json.dumps(meta, indent=2))
    return {'run': n, 'cells': [a, b], 'label': info['label'], 'evidence_dataset': info['evidence_dataset'],
            'kernel': meta['id'], 'tasks': info['tasks'], 'files': len(members)}


if __name__ == '__main__':
    for n in RUNS:
        print(json.dumps(stage_run(n)), flush=True)
