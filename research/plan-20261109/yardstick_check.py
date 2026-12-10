"""Does an editing yardstick predict an arm's solves? (9 Nov 2026, Claude Fable 5.2) CPU only, metadata only.

For every traced arm in the paper's run set (research/paper-20261027/runs.py: tool names, command categories, exit
status, timestamps, resolved flags; no task text, patches or tool output), per episode:
  first edit   the first edit_file / write_file call that returned ok, or a run_command classed as an edit that exited 0
  its position the number of counted tool calls before it, and the seconds since the task prompt
Per arm, on the tasks v2 has ever solved (c1_power.json, solved > 0): share of episodes with no edit, share with a
first edit within 12 calls, median seconds to first edit, and the solve rate.
Then, for every variant arm paired with the v2 arm of the same run on the same tasks: the difference in each yardstick
against the difference in solve rate, with the correlation across pairs and a sign count.

  python -I research/plan-20261109/yardstick_check.py   (from the workspace root) -> yardstick_check.json
"""
import json
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'paper-20261027'))
import runs as R  # noqa: E402

EDIT_CATS = ('python_heredoc_edit', 'shell_edit')
SOLVABLE = {k for k, v in json.loads((HERE.parent / 'paper-20261027/c1_power.json').read_text())['per_task'].items() if v['solved'] > 0}


def first_edit(steps, t0):
    calls = 0
    for s in steps:
        if s.get('src') != 'agent' or not s.get('fn'):
            continue
        fn = s['fn']
        ok = ((fn in ('edit_file', 'write_file') and s.get('st') == 'ok')
              or (fn == 'run_command' and s.get('cc') in EDIT_CATS and s.get('ec') == 0))
        if ok:
            t = s.get('t')
            return calls, (t - t0 if t is not None and t0 is not None else None)
        calls += bool(s.get('cnt'))
    return None, None


def arm_stats(rows):
    n = len(rows)
    edits = [first_edit(e['steps'], e.get('t0')) for e in rows]
    secs = [s for c, s in edits if c is not None and s is not None]
    return {'episodes': n, 'solve_rate': round(sum(R.solved(e) for e in rows) / n, 3),
            'no_edit_rate': round(sum(c is None for c, _ in edits) / n, 3),
            'edit_by_call_12_rate': round(sum(c is not None and c < 12 for c, _ in edits) / n, 3),
            'median_seconds_to_first_edit': round(statistics.median(secs), 1) if secs else None}


def corr(xs, ys):
    if len(xs) < 3 or statistics.pstdev(xs) == 0 or statistics.pstdev(ys) == 0:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    return round(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (len(xs) * statistics.pstdev(xs) * statistics.pstdev(ys)), 3)


def main():
    arms, pairs = [], []
    for name, r in R.runs().items():
        by = {}
        for e in r['rows']:
            if not e.get('infra') and e.get('steps') and e['task'] in SOLVABLE:
                by.setdefault(e['bundle'], {})[e['task']] = e
        for b, rows in by.items():
            arms.append({'run': name, 'bundle': b, **arm_stats(list(rows.values()))})
        if R.V2 not in by:
            continue
        for b, rows in by.items():
            if b == R.V2:
                continue
            common = sorted(set(rows) & set(by[R.V2]))
            if len(common) < 8:
                continue
            c, v = arm_stats([rows[k] for k in common]), arm_stats([by[R.V2][k] for k in common])
            pairs.append({'run': name, 'bundle': b, 'tasks': len(common),
                          'd_solve_rate': round(c['solve_rate'] - v['solve_rate'], 3),
                          'd_no_edit_rate': round(c['no_edit_rate'] - v['no_edit_rate'], 3),
                          'd_edit_by_call_12_rate': round(c['edit_by_call_12_rate'] - v['edit_by_call_12_rate'], 3)})
    out = {'solvable_tasks': len(SOLVABLE), 'arms': arms, 'pairs_vs_v2_same_run': pairs, 'across_arms': {}, 'across_pairs': {}}
    for key in ('no_edit_rate', 'edit_by_call_12_rate'):
        out['across_arms'][f'corr(solve_rate, {key})'] = corr([a['solve_rate'] for a in arms], [a[key] for a in arms])
        d = f'd_{key}'
        out['across_pairs'][f'corr(d_solve_rate, {d})'] = corr([p['d_solve_rate'] for p in pairs], [p[d] for p in pairs])
        want = -1 if key == 'no_edit_rate' else 1
        moved = [p for p in pairs if p[d] and p['d_solve_rate']]
        out['across_pairs'][f'{d}: sign agrees with solves'] = f"{sum((p[d] > 0) == (want * p['d_solve_rate'] > 0) for p in moved)} of {len(moved)}"
    # episode level, within task: does an episode that edits early solve more often than one on the same task that does not?
    by_task = {}
    for name, r in R.runs().items():
        for e in r['rows']:
            if not e.get('infra') and e.get('steps') and e['task'] in SOLVABLE:
                c, _ = first_edit(e['steps'], e.get('t0'))
                by_task.setdefault(e['task'], []).append((c is not None and c < 12, c is not None, R.solved(e)))
    def within(idx):
        num = den = 0
        for rows in by_task.values():
            a = [s for *f, s in rows if f[idx]]
            b = [s for *f, s in rows if not f[idx]]
            if a and b:
                w = min(len(a), len(b))
                num += w * (sum(a) / len(a) - sum(b) / len(b))
                den += w
        return round(num / den, 3) if den else None
    out['within_task'] = {'episodes': sum(len(v) for v in by_task.values()),
                          'solve_rate_gap_if_edit_within_12_calls': within(0), 'solve_rate_gap_if_any_edit': within(1)}
    (HERE / 'yardstick_check.json').write_text(json.dumps(out, indent=1))
    print('arms', len(arms), 'pairs', len(pairs))
    print(json.dumps({k: out[k] for k in ('across_arms', 'across_pairs', 'within_task')}, indent=1))
    for p in sorted(pairs, key=lambda p: p['d_solve_rate']):
        print(f"  {p['bundle']:18s} {p['run']:22s} n={p['tasks']:2d} d_solve {p['d_solve_rate']:+.3f}  d_no_edit {p['d_no_edit_rate']:+.3f}  d_edit12 {p['d_edit_by_call_12_rate']:+.3f}")


if __name__ == '__main__':
    main()
