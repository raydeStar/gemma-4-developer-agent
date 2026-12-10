"""Readout of the c32-7m vs v2 Kaggle 4xL4 screen against the rule fixed in README.md (written before results).

Metadata only: resolved flags, harness error category, durations, test exit codes and trace timestamps (via the R21
extractor). Never reads patch text, test output, thoughts or tool output.

Agent time per episode = trace span from the task prompt to the last event; time-capped episodes count the scaled
cap (v2 8 min, c32-7m 7 min, times the run's time_scale), as in research/r21-reset-20261026/FRONTIER_2026-10-26.md.

Run: python -I eval/dev-loop/20261026-c32-7m/readout.py <run root containing summary.json or groups/>
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'research/r21-reset-20261026'))
import extract_runs as ex  # noqa: E402

CONTROL, CANDIDATE = 'ext-budgetaware-v2', 'v2-c32-7m'
CAP_MIN = {CONTROL: 8, CANDIDATE: 7}
STABLE = ['pvlib_1224', 'pvlib_1589', 'sqlfluff_2419', 'sqlfluff_2573', 'sqlfluff_4753']
LATE_EDIT = ['marshmallow_1810', 'pvlib_1154', 'pvlib_1193', 'pydicom_965', 'sqlfluff_4834']
PANEL = ['pydicom_1000', 'marshmallow_1702', 'pvlib_1154', 'marshmallow_1810', 'pydicom_1050', 'pvlib_1165', 'pvlib_1193',
         'sqlfluff_2998', 'pydicom_800', 'pvlib_1349', 'pvlib_1606', 'sqlfluff_4151', 'pvlib_1707', 'pydicom_965',
         'sqlfluff_4834'] + STABLE


def agent_seconds(rec, scale):
    if rec.get('err') == 'time_cap':
        return CAP_MIN[rec['bundle']] * 60 * scale
    steps = rec.get('steps') or []
    ends = [x for s in steps for x in (s.get('t'), s.get('to')) if x is not None]
    if rec.get('t0') is None or not ends:
        return None
    return max(ends) - rec['t0']


def summarise(rows, tasks, scale):
    out = {'tasks': len(tasks)}
    for b in (CONTROL, CANDIDATE):
        out[b] = {'solved': sum(rows[(b, t)]['resolved'] for t in tasks),
                  'time_capped': sum(rows[(b, t)].get('err') == 'time_cap' for t in tasks),
                  'call_capped': sum(rows[(b, t)].get('err') == 'call_cap' for t in tasks)}
    wins = [t for t in tasks if rows[(CANDIDATE, t)]['resolved'] and not rows[(CONTROL, t)]['resolved']]
    losses = [t for t in tasks if rows[(CONTROL, t)]['resolved'] and not rows[(CANDIDATE, t)]['resolved']]
    out.update(net=len(wins) - len(losses), wins=wins, losses=losses)
    agent = {b: [agent_seconds(rows[(b, t)], scale) for t in tasks] for b in (CONTROL, CANDIDATE)}
    missing = [t for i, t in enumerate(tasks) if agent[CONTROL][i] is None or agent[CANDIDATE][i] is None]
    keep = [i for i, t in enumerate(tasks) if t not in missing]
    a = {b: sum(agent[b][i] for i in keep) for b in agent}
    d = {b: sum(rows[(b, tasks[i])].get('dur') or 0 for i in keep) for b in agent}
    out.update(agent_time_missing=missing,
               agent_seconds={b: round(v, 1) for b, v in a.items()},
               agent_time_change_pct=round(100 * (a[CANDIDATE] / a[CONTROL] - 1), 2) if a[CONTROL] else None,
               duration_change_pct=round(100 * (d[CANDIDATE] / d[CONTROL] - 1), 2) if d[CONTROL] else None)
    return out


def main(run_root):
    cfg, raw, sources = ex.load_rows(run_root)
    scale = float(cfg.get('time_scale') or 0.75)
    rows, flagged, infra = {}, set(), []
    for (bundle, task), (r, gdir) in raw.items():
        if 'exception' in r or r.get('skipped'):
            infra.append((bundle, task))
            continue
        rec = {'bundle': bundle, 'task': task, 'resolved': bool(r.get('resolved')),
               'err': ex.err_cat(r.get('error_message')), 'dur': r.get('duration_seconds'), 'exit': r.get('test_exit_code')}
        if r.get('test_exit_code') in (2, 4):
            flagged.add(task)
        tp = ex.find_trace(run_root, gdir, r)
        if tp is not None:
            rec['t0'], rec['steps'] = ex.parse_trace(tp)
        rows[(bundle, task)] = rec
    expected = {(b, t) for b in (CONTROL, CANDIDATE) for t in PANEL}
    complete = expected <= set(rows) and not infra
    result = {'run_root': run_root, 'time_scale': scale, 'complete': complete,
              'missing_rows': sorted(expected - set(rows)), 'infrastructure_rows': infra, 'flagged_tasks': sorted(flagged),
              'sources': sources}
    if complete:
        allv = summarise(rows, PANEL, scale)
        sens = summarise(rows, [t for t in PANEL if t not in flagged], scale)
        stable_losses = [t for t in allv['losses'] if t in STABLE]
        late = {t: {b: rows[(b, t)]['resolved'] for b in (CONTROL, CANDIDATE)} for t in LATE_EDIT}
        t = allv['agent_time_change_pct']
        if allv['net'] < 0 or stable_losses or (t is not None and t > 0):
            verdict = 'PARK'
        elif allv['net'] >= 0 and not stable_losses and t is not None and t <= -3:
            verdict = 'ADVANCE'
        else:
            verdict = 'INCONCLUSIVE'
        result.update(all=allv, sensitivity_without_flagged=sens, stable_task_losses=stable_losses,
                      late_edit_tasks=late, verdict=verdict)
    else:
        result['verdict'] = 'INCONCLUSIVE (incomplete or infrastructure rows)'
    (HERE / 'readout.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != 'sources'}, indent=2))


if __name__ == '__main__':
    main(sys.argv[1])
