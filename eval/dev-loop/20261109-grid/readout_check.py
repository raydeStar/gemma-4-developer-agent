"""CPU check of readout_grid.py (11 Nov 2026, Claude Fable 5.2): the label rule on synthetic arms, and the whole path on
the finished v2-reads60 screen outputs read as if they were grid cells (nothing is written).

  python -I eval/dev-loop/20261109-grid/readout_check.py   (from the workspace root) -> readout-check.json
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import readout_grid as G  # noqa: E402

REF = {'min_no_edit': 4, 'max_solved': 15, 'mean_solved': 11.83, 'anchor_mean_duration_min': 115.95}


def arm(no_edit, solved, ratio, complete=True):
    return {'no_edit': no_edit, 'solved': solved, 'duration_ratio': ratio, 'complete': complete}


def main():
    checks = {
        'fewer no-edit episodes than every reference arm, mean solves, no slower: CANDIDATE': G.label(arm(3, 12, 1.0), REF) == 'CANDIDATE',
        'the same but slower than the anchor: SLOW': G.label(arm(3, 12, 1.001), REF) == 'SLOW',
        'fewer no-edit episodes but solves below the reference mean: FLAT': G.label(arm(2, 11, 0.9), REF) == 'FLAT',
        'no-edit equal to the best reference arm, solves not above every reference arm: FLAT': G.label(arm(4, 15, 0.9), REF) == 'FLAT',
        'solves above every reference arm, whatever the no-edit count: CANDIDATE': G.label(arm(9, 16, 0.95), REF) == 'CANDIDATE',
        'solves above every reference arm but slower: SLOW': G.label(arm(9, 16, 1.2), REF) == 'SLOW',
        'a missing or infrastructure row: INCOMPLETE, whatever the numbers': G.label(arm(0, 23, 0.5, complete=False), REF) == 'INCOMPLETE',
    }
    ref = G.reference(G.PANEL)
    arms = ref['arms']
    checks['reference: six complete arms of 23 episodes; v2 solved 9, 10, 11, 15 and v2-reads60 11, 15'] = (
        len(arms) == 6 and all(a['complete'] and a['episodes'] == 23 for a in arms)
        and sorted(a['solved'] for a in arms if a['bundle'] == G.R.V2) == [9, 10, 11, 15]
        and sorted(a['solved'] for a in arms if a['bundle'] == G.ANCHOR) == [11, 15])
    checks['reference: every arm ran at time scale 0.75'] = all(a['time_scale'] == 0.75 for a in arms)
    checks['reference: within these six arms, fewer no-edit episodes go with more solves'] = (
        sorted(arms, key=lambda a: a['no_edit'])[0]['solved'] == ref['max_solved'])
    out = G.readout(G.REFERENCE_ROOTS[2:])  # the two v2-reads60 screen runs, read as grid cells
    cells = out['cells']
    checks['whole path: four cells from two run roots, each labelled, ratios against the anchor mean'] = (
        len(cells) == 4 and all(c['label'] in ('CANDIDATE', 'SLOW', 'FLAT') for c in cells)
        and all(abs(c['duration_ratio'] - c['duration_min'] / ref['anchor_mean_duration_min']) < 0.001 for c in cells))
    checks['whole path: no reference arm is a CANDIDATE against the reference (the rule needs more than they showed)'] = (
        all(c['label'] == 'FLAT' for c in cells))
    short = [t for t in G.PANEL if t != G.PANEL[0]]
    stats, _ = G.load(G.REFERENCE_ROOTS[3], G.PANEL + ['not_a_task_1'])
    checks['a task with no row makes the arm INCOMPLETE'] = all(
        not s['complete'] and s['missing'] == ['not_a_task_1'] for s in stats.values())
    stats, _ = G.load(G.REFERENCE_ROOTS[3], short)
    checks['rows outside the task list are not counted'] = all(s['episodes'] == 22 for s in stats.values())
    for name, ok in checks.items():
        print(('PASS ' if ok else 'FAIL ') + name)
    print(f"{sum(checks.values())}/{len(checks)} {'ALL PASS' if all(checks.values()) else 'SOME FAILED'}")
    (HERE / 'readout-check.json').write_text(json.dumps(checks, indent=1))


if __name__ == '__main__':
    main()
