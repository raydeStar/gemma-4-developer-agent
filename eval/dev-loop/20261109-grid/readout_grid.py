"""Readout for the operating-point grid runs (11 Nov 2026, Claude Fable 5.2). CPU only, metadata only.

Rule fixed 11 Nov, before any grid run (README.md, "Readout rule"). Per cell, in this order:
  1. episodes with no successful source edit, of 23 (the yardstick of PLAN_2026-11-09.md section 4)
  2. solves, of 23
  3. summed duration against the anchor (v2-reads60's two runs on this panel, same hardware and time scale)
Reference: the six anchor-class arms already run on this panel (v2 four times, v2-reads60 twice).
A cell is a CANDIDATE for the 21 Nov confirmation pairs when it is complete, no slower than the anchor's mean, and either
  (a) has fewer no-edit episodes than every reference arm and at least the reference's mean solves (rounded), or
  (b) solves more than every reference arm.
The same conditions with a longer duration give SLOW (not hosted-safe as built). Anything else complete is FLAT.
An arm with a missing or infrastructure row is INCOMPLETE and is not ranked. Candidates rank by fewest no-edit
episodes, then most solves, then shortest duration. One arm on 23 tasks proves nothing; the label only chooses
what gets the paired runs.

Reads tool names, command categories, exit status, timestamps and resolved flags through the paper's extractor
(research/paper-20261027/runs.py); no task text, patches, thoughts or tool output.

  python -I eval/dev-loop/20261109-grid/readout_grid.py                       -> the reference table only
  python -I eval/dev-loop/20261109-grid/readout_grid.py <run root> [...]      -> readout-grid.json
      run root = eval/dev-loop/20261109-grid/run<N>/out-v1/<label>/working/full54 (relative to the workspace root)
"""
import json
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'research/plan-20261109'))
import yardstick_check as Y  # noqa: E402  (first_edit; brings the paper's loader in as Y.R)

R = Y.R
PANEL = json.loads((HERE / 'run1/dataset/queue.json').read_text())['full54_tasks'] if (HERE / 'run1').exists() else None
FRI = 'eval/dev-loop/20261030-friday/'
REFERENCE_ROOTS = [FRI + f'info23-v2-{name}-vs-v2/out-v{v}/kaggle-l4-ext-budgetaware-v2-vs-v2-{name}/working/full54'
                   for name in ('shell', 'reads60') for v in (1, 2)]
REFERENCE_BUNDLES = (R.V2, 'v2-reads60')
ANCHOR = 'v2-reads60'


def arm_stats(rows, tasks):
    by = {e['task']: e for e in rows}
    missing = [t for t in tasks if t not in by]
    infra = [t for t in tasks if t in by and (by[t].get('infra') or not by[t].get('steps'))]
    good = [by[t] for t in tasks if t in by and t not in infra]
    edits = [Y.first_edit(e['steps'], e.get('t0')) for e in good]
    calls = [c for c, _ in edits if c is not None]
    secs = [s for c, s in edits if c is not None and s is not None]
    tokens = [s['ct'] for e in good for s in e['steps'] if s.get('src') == 'agent' and s.get('ct')]
    return {'episodes': len(good), 'missing': missing, 'infra': infra, 'complete': not missing and not infra,
            'no_edit': sum(c is None for c, _ in edits), 'solved': sum(R.solved(e) for e in good),
            'duration_min': round(sum(e.get('dur') or 0 for e in good) / 60, 1),
            'time_cap_hits': sum(e.get('err') == 'time_cap' for e in good),
            'call_cap_hits': sum(any(s.get('ety') == 'BudgetExceeded' for s in e['steps']) for e in good),  # a refused call
            'median_first_edit_call': statistics.median(calls) if calls else None,
            'median_seconds_to_first_edit': round(statistics.median(secs)) if secs else None,
            'tool_calls': sum(e.get('tool_calls') or 0 for e in good), 'model_turns': sum(e.get('llm_calls') or 0 for e in good),
            'completion_tokens_per_turn': round(statistics.mean(tokens)) if tokens else None}


def load(root, tasks=None):
    run = R._load_new(root, 'Kaggle 4xL4 conc2')
    by = {}
    for e in run['rows']:
        by.setdefault(e['bundle'], []).append(e)
    tasks = tasks or sorted({e['task'] for e in run['rows']})
    return {b: arm_stats(rows, tasks) for b, rows in by.items()}, run['time_scale']


def reference(tasks=None):
    arms = []
    for root in REFERENCE_ROOTS:
        stats, scale = load(root, tasks)
        arms += [{'root': root, 'bundle': b, 'time_scale': scale, **s} for b, s in stats.items() if b in REFERENCE_BUNDLES]
    anchor = [a for a in arms if a['bundle'] == ANCHOR]
    return {'arms': arms, 'min_no_edit': min(a['no_edit'] for a in arms), 'max_solved': max(a['solved'] for a in arms),
            'mean_solved': round(statistics.mean(a['solved'] for a in arms), 2),
            'anchor_mean_duration_min': round(statistics.mean(a['duration_min'] for a in anchor), 2)}


def label(s, ref):
    if not s['complete']:
        return 'INCOMPLETE'
    good = ((s['no_edit'] < ref['min_no_edit'] and s['solved'] >= round(ref['mean_solved']))
            or s['solved'] > ref['max_solved'])
    if not good:
        return 'FLAT'
    return 'CANDIDATE' if s['duration_ratio'] <= 1.0 else 'SLOW'


def readout(roots, tasks=PANEL):
    ref = reference(tasks)
    cells = []
    for root in roots:
        stats, scale = load(root, tasks)
        for b, s in stats.items():
            s['duration_ratio'] = round(s['duration_min'] / ref['anchor_mean_duration_min'], 3)
            cells.append({'root': root, 'cell': b, 'time_scale': scale, 'label': label(s, ref), **s})
    order = {'CANDIDATE': 0, 'SLOW': 1, 'FLAT': 2, 'INCOMPLETE': 3}
    cells.sort(key=lambda c: (order[c['label']], c['no_edit'], -c['solved'], c['duration_min']))
    return {'reference': ref, 'cells': cells}


def show(rows, name):
    print(f"{name:34s} {'no-edit':>7s} {'solved':>6s} {'min':>6s} {'ratio':>6s} {'t-cap':>5s} {'c-cap':>5s} {'1st edit':>8s} {'tok/turn':>8s}")
    for r in rows:
        ratio = f"{r['duration_ratio']:.3f}" if 'duration_ratio' in r else ''
        print(f"{r.get('label', ''):10s} {r.get('cell') or r['bundle']:23s} {r['no_edit']:7d} {r['solved']:6d} {r['duration_min']:6.1f} "
              f"{ratio:>6s} {r['time_cap_hits']:5d} {r['call_cap_hits']:5d} {str(r['median_first_edit_call']):>8s} "
              f"{str(r['completion_tokens_per_turn']):>8s}" + ('' if r['complete'] else f"  missing {r['missing']} infra {r['infra']}"))


def main(argv):
    if not argv:
        ref = reference(PANEL)
        show(ref['arms'], 'reference arms (23 tasks)')
        print(json.dumps({k: v for k, v in ref.items() if k != 'arms'}))
        return
    out = readout(argv)
    show(out['reference']['arms'], 'reference arms (23 tasks)')
    print(json.dumps({k: v for k, v in out['reference'].items() if k != 'arms'}))
    show(out['cells'], 'grid cells')
    (HERE / 'readout-grid.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main(sys.argv[1:])
