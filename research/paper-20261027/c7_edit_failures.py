"""C7: do failed edits predict failure? Adds the c32 arms and a within-task comparison (27 Oct, Claude). Metadata only.

Failed edit = same definition as research/strategy-reset-20261027/edit_failure_check.py: an edit_file step with status
adk_error (ADK argument rejection) or error (FileEditError), excluding BudgetExceeded. Episodes that made at least one
edit_file call are compared. The within-task view pools each arm's episodes per task across runs and averages
(solve rate with a failed edit - without) over tasks that have both kinds, weighted n1*n0/(n1+n0), so task
difficulty cannot drive the difference.

Run: python -I research/paper-20261027/c7_edit_failures.py   (from the workspace root) -> c7_edit_failures.json
"""
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import runs as R  # noqa: E402

ARMS = {
    'v2 (as 27 Oct: runs_extract only)': lambda run, b: b == R.V2 and run not in R.NEW_RUNS,
    'v2 (all runs incl. 26-27 Oct Kaggle)': lambda run, b: b == R.V2,
    'v2-c32 (32 calls / 8 min)': lambda run, b: b == 'v2-c32',
    'v2-c32-7m (32 calls / 7 min)': lambda run, b: b == 'v2-c32-7m',
    'all v2-lineage arms': lambda run, b: b.startswith(('ext-budgetaware-v2', 'v2-')),
}


def episode(e):
    """Same counting as edit_failure_check.episode (copied so that script stays untouched)."""
    fails = run = maxrun = edits = 0
    burn, prev = 0.0, float(e.get('t0') or 0)
    for s in e.get('steps') or []:
        end = s.get('to') or s.get('t') or prev
        if s.get('fn') == 'edit_file':
            edits += 1
            if s.get('st') in ('adk_error', 'error') and s.get('ety') != 'BudgetExceeded':
                fails += 1
                run += 1
                maxrun = max(maxrun, run)
                burn += max(0.0, end - prev)
            else:
                run = 0
        elif s.get('st') == 'ok':
            run = 0
        prev = max(prev, end)
    return {'task': e['task'], 'solved': R.solved(e), 'edits': edits, 'fails': fails, 'maxrun': maxrun, 'burn': burn}


def rate(g):
    return round(sum(x['solved'] for x in g) / len(g), 3) if g else None


def weighted_diff(groups):
    num = den = 0.0
    for clean, failed in groups:
        w = len(clean) * len(failed) / (len(clean) + len(failed))
        num += w * (sum(failed) / len(failed) - sum(clean) / len(clean))
        den += w
    return num / den if den else None


def within_task(eps):
    by = {}
    for x in eps:
        if x['edits']:
            by.setdefault(x['task'], ([], []))[1 if x['fails'] else 0].append(x['solved'])
    groups = [g for g in by.values() if g[0] and g[1]]
    est = weighted_diff(groups)
    if len(groups) < 10:
        return {'tasks_with_both': len(groups), 'weighted_diff_failed_minus_clean': round(est, 3) if est is not None else None}
    rng = random.Random(20261027)  # resample tasks, fixed seed
    boots = sorted(weighted_diff([rng.choice(groups) for _ in groups]) for _ in range(2000))
    return {'tasks_with_both': len(groups), 'weighted_diff_failed_minus_clean': round(est, 3),
            'bootstrap_95pct_over_tasks': [round(boots[50], 3), round(boots[1949], 3)]}


def main():
    all_runs = R.runs()
    out = {}
    for name, pick in ARMS.items():
        eps = [episode(e) for run, r in all_runs.items() for e in r['rows']
               if e.get('steps') is not None and pick(run, e['bundle'])]
        edited = [x for x in eps if x['edits']]
        clean, failed = [x for x in edited if not x['fails']], [x for x in edited if x['fails']]
        out[name] = {
            'episodes': len(eps), 'edited': len(edited),
            'share_with_failed_edit': round(len(failed) / len(eps), 3) if eps else None,
            'solve_rate_edited_no_fail': rate(clean), 'solve_rate_failed_edit': rate(failed),
            'solve_rate_3plus_consecutive': rate([x for x in edited if x['maxrun'] >= 3]),
            'mean_seconds_on_failed_edits_all_episodes': round(sum(x['burn'] for x in eps) / len(eps), 1) if eps else None,
            'within_task': within_task(eps),
        }
        print(name, out[name])
    (HERE / 'c7_edit_failures.json').write_text(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
