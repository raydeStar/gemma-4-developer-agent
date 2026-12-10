"""C6: under fixed call and time limits, does a thinking cap shorten episodes? (27 Oct, Claude). Metadata only.

Clean pairs (only thinking_budget differs, same run, same tasks): v2 4096 vs v2-k1024 (option A, Kaggle 4xL4) and
v2 4096 vs v2-think2048 (notes_think, Colab A100-40). Side row, confounded: v2-fast6 (thinking 2048, output 4096,
6-min cap, prompt edit). Per episode: agent steps (model turns), completion tokens, long turns, tool calls, agent
seconds (t0 to the last trace event, raw), and whether the episode hit the time cap or used every tool call.
Tokens are compared both over all paired tasks and over tasks where neither arm hit a cap, since a binding clock
bounds tokens by time rather than by choice.

Run: python -I research/paper-20261027/c6_thinking.py   (from the workspace root) -> c6_thinking.json
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import runs as R  # noqa: E402

PAIRS = [('optA', 'v2-k1024', 1024, 'clean'), ('notes_think', 'v2-think2048', 2048, 'clean'),
         ('v2fast6', 'v2-fast6', 2048, 'confounded: output 4096, 6-min cap, prompt edit')]
CALL_LIMIT = 28


def episode(e):
    steps = [s for s in e.get('steps') or [] if s.get('src') == 'agent']
    ends = [x for s in e.get('steps') or [] for x in (s.get('t'), s.get('to')) if x is not None]
    ct = [s.get('ct') or 0 for s in steps]
    return {'steps': len(steps), 'tokens': sum(ct), 'long_turns_ge_2048': sum(c >= 2048 for c in ct),
            'max_turn': max(ct, default=0), 'tool_calls': e.get('tool_calls') or 0,
            'seconds': (max(ends) - e['t0']) if ends and e.get('t0') is not None else None,
            'ended': 'time_cap' if e.get('err') == 'time_cap' else 'all_calls' if (e.get('tool_calls') or 0) >= CALL_LIMIT
            else 'early', 'solved': R.solved(e)}


def totals(eps):
    keys = ('steps', 'tokens', 'long_turns_ge_2048', 'tool_calls', 'seconds', 'solved')
    return {k: round(sum(x[k] for x in eps), 1) for k in keys}


def change(a, b):
    return {k: round(100 * (b[k] / a[k] - 1), 1) if a[k] else None for k in a}


def main():
    all_runs = R.runs()
    out = []
    for run, cand, budget, note in PAIRS:
        rows = {(e['bundle'], e['task']): e for e in all_runs[run]['rows'] if e.get('steps')}
        tasks = sorted(t for (b, t) in rows if b == cand and (R.V2, t) in rows)
        ep = {b: {t: episode(rows[(b, t)]) for t in tasks} for b in (R.V2, cand)}
        tasks = [t for t in tasks if ep[R.V2][t]['seconds'] is not None and ep[cand][t]['seconds'] is not None]
        free = [t for t in tasks if ep[R.V2][t]['ended'] == ep[cand][t]['ended'] == 'early']
        res = {'run': run, 'hw': all_runs[run]['hw'], 'candidate': cand, 'thinking_budget': budget, 'note': note,
               'tasks': len(tasks), 'tasks_neither_capped': len(free)}
        for label, ts in (('all_paired', tasks), ('neither_capped', free)):
            a, b = totals([ep[R.V2][t] for t in ts]), totals([ep[cand][t] for t in ts])
            res[label] = {'v2': a, cand: b, 'change_pct': change(a, b),
                          'tokens_per_step': [round(a['tokens'] / a['steps'], 1) if a['steps'] else None,
                                              round(b['tokens'] / b['steps'], 1) if b['steps'] else None],
                          'capped_episodes': [sum(ep[x][t]['ended'] != 'early' for t in ts) for x in (R.V2, cand)]}
        # Agent seconds grouped by how the v2 episode ended
        res['seconds_by_v2_ending'] = {}
        for end in ('time_cap', 'all_calls', 'early'):
            ts = [t for t in tasks if ep[R.V2][t]['ended'] == end]
            a, b = sum(ep[R.V2][t]['seconds'] for t in ts), sum(ep[cand][t]['seconds'] for t in ts)
            res['seconds_by_v2_ending'][end] = {'tasks': len(ts), 'v2': round(a, 1), cand: round(b, 1),
                                                'change_pct': round(100 * (b / a - 1), 1) if a else None}
        # Per-task direction: did the cap move tokens and steps the opposite ways?
        res['tasks_fewer_tokens_more_steps'] = sum(ep[cand][t]['tokens'] < ep[R.V2][t]['tokens'] and
                                                   ep[cand][t]['steps'] > ep[R.V2][t]['steps'] for t in tasks)
        out.append(res)
        print(run, 'seconds by v2 ending', res['seconds_by_v2_ending'])
        for label in ('all_paired', 'neither_capped'):
            print(run, cand, label, res[label]['change_pct'], 'tok/step', res[label]['tokens_per_step'],
                  'capped', res[label]['capped_episodes'], 'n', res['tasks'] if label == 'all_paired' else len(free))
    (HERE / 'c6_thinking.json').write_text(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
