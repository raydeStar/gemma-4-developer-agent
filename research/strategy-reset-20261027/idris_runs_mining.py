"""Candidate mining from the 0.24 author's public practice runs (27 Oct, Claude). Metadata only.

Input: research/external/20261027/muhammedidris28_gemma4-agent-runs_runs/runs.jsonl (Kaggle dataset
muhammedidris28/gemma4-agent-runs, Apache-2.0, downloaded 27 Oct with owner OK; 574 rows, 18 runs of v11-v22b; no v24).
Rows whose task is in experiments/process-v1/policy.json excluded_task_ids are dropped before anything is read.

1. His versions compared on identical task sets.
2. v24's prompt rule "a source edit must exist by tool call 12": does an early first edit predict solving within a task,
   in his runs and in our v2 traces (research/paper-20261027/runs.py)? Weighted within-task difference, as in C7.

Run: python -I research/strategy-reset-20261027/idris_runs_mining.py   (from the workspace root)
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'research/paper-20261027'))
import runs as R  # noqa: E402

SRC = ROOT / 'research/external/20261027/muhammedidris28_gemma4-agent-runs_runs/runs.jsonl'
GROUPS = {'dev40 (34 tasks)': ['kaggle_v11_dev40', 'kaggle_v13_dev40', 'kaggle_v14_dev40', 'kaggle_v15_dev40'],
          'dev (20 tasks)': ['kaggle_v17_solv23', 'kaggle_v18_solv23', 'kaggle_v18b_solv23c4', 'kaggle_v19_solv23'],
          'dev2 (22 tasks)': ['kaggle_v17_dev2', 'kaggle_v18_dev2', 'kaggle_v18b_dev2c4', 'kaggle_v19_dev2',
                              'kaggle_v20_dev2half', 'kaggle_v20b_dev2'],
          'all46 (42 tasks)': ['kaggle_v20_base_all46', 'kaggle_v20_all46', 'kaggle_v21_all46', 'kaggle_v22b_all46']}
EARLY = 12
EDIT_TOOLS = ('edit_file', 'write_file')


def within_task(pairs):
    """pairs: (task, early: bool, solved: bool). Weighted (early - late) solve-rate difference over tasks with both."""
    by = {}
    for task, early, ok in pairs:
        by.setdefault(task, ([], []))[1 if early else 0].append(ok)
    num = den = 0.0
    used = 0
    for late, early in by.values():
        if late and early:
            w = len(late) * len(early) / (len(late) + len(early))
            num += w * (sum(early) / len(early) - sum(late) / len(late))
            den += w
            used += 1
    n_e = sum(e for _, e, _ in pairs)
    return {'episodes': len(pairs), 'early': n_e,
            'solve_rate_early': round(sum(o for _, e, o in pairs if e) / n_e, 3) if n_e else None,
            'solve_rate_late_or_none': round(sum(o for _, e, o in pairs if not e) / (len(pairs) - n_e), 3)
            if len(pairs) > n_e else None,
            'tasks_with_both': used, 'within_task_diff_early_minus_late': round(num / den, 3) if den else None}


def our_first_edit_call(e):
    n = 0
    for s in e.get('steps') or []:
        if s.get('cnt'):
            n += 1
            if s.get('fn') in EDIT_TOOLS and s.get('st') == 'ok':
                return n
    return None


def main():
    rows = [json.loads(line) for line in SRC.read_text(encoding='utf-8').splitlines() if line.strip()]
    kept = [r for r in rows if r['task'] not in R.EXCLUDED]
    out = {'rows': len(rows), 'dropped_excluded': len(rows) - len(kept), 'runs': {}, 'groups': {}}
    for r in kept:
        x = out['runs'].setdefault(r['run'], {'agent': r['agent'], 'tasks': 0, 'solved': 0, 'empty_patch': 0})
        x['tasks'] += 1
        x['solved'] += bool(r['resolved'])
        x['empty_patch'] += bool(r['empty_patch'])
    by = {(r['run'], r['task']): r for r in kept}
    for g, run_names in GROUPS.items():
        common = set.intersection(*({t for (rn, t) in by if rn == name} for name in run_names))
        out['groups'][g] = {'common_tasks': len(common),
                            **{name: sum(bool(by[(name, t)]['resolved']) for t in common) for name in run_names}}
    # His first source edit: first_edit_step counts agent steps; his tool_calls includes it. Use the step index as given.
    his = [(r['task'], 0 < (r['first_edit_step'] or 0) <= EARLY, bool(r['resolved'])) for r in kept
           if r['steps'] and r['first_edit_step'] is not None]
    out['his_first_edit_by_step_12'] = within_task(his)
    ours = [(e['task'], (our_first_edit_call(e) or 99) <= EARLY, R.solved(e))
            for r in R.runs().values() for e in r['rows'] if e['bundle'] == R.V2 and e.get('steps')]
    out['our_v2_first_edit_by_call_12'] = within_task(ours)
    print(json.dumps(out, indent=1))
    (Path(__file__).with_suffix('.json')).write_text(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
