"""Paired readout for the c32 screen. Uses resolved flags, test exit codes, durations, tool calls and patch sizes only
(no test_output_tail, no hidden tests or gold patches)."""
import json, glob, re, statistics, sys
BS = chr(92)
EXPOSED = {'marshmallow_1524'}  # exposure-flagged since 2026-10-16
CAP_S = 8 * 60 * 0.61

def load(run):
    res = {}
    for f in glob.glob(f'evidence-{run}/evidence/working/full54/groups/*/summary.json'):
        for r in json.load(open(f, encoding='utf-8')).get('runs', []):
            m = re.search(r'/results/([^/]+)/traces/trace_(.+)\.json', (r.get('trace_path') or '').replace(BS, '/'))
            if m:
                res.setdefault(m.group(2), {})[m.group(1)] = r
    return res

out = {}
tot = {'w': 0, 'l': 0, 'v2': 0, 'c32': 0}
for run in ('r1', 'r2'):
    res = load(run)
    tasks = sorted(t for t, v in res.items() if len(v) == 2)
    A, B = 'ext-budgetaware-v2', 'v2-c32'
    flagged = sorted({t for t in tasks for arm in (A, B) if res[t][arm].get('exception') or res[t][arm].get('skipped')
                      or res[t][arm].get('test_exit_code') in (2, 4)})
    wins = [t for t in tasks if res[t][B].get('resolved') and not res[t][A].get('resolved')]
    losses = [t for t in tasks if res[t][A].get('resolved') and not res[t][B].get('resolved')]
    def stats(arm):
        rows = [res[t][arm] for t in tasks]
        dur = [r.get('duration_seconds') or 0 for r in rows]
        return {'resolved': sum(bool(r.get('resolved')) for r in rows),
                'mean_s': round(statistics.mean(dur), 1),
                'cap_hits': sum(d >= CAP_S * 0.97 for d in dur),
                'used_29_32': sum((r.get('tool_calls') or 0) > 28 for r in rows),
                'at_call_cap': sum((r.get('tool_calls') or 0) >= (28 if arm == A else 32) for r in rows),
                'empty_patch': sum(not (r.get('patch_chars') or 0) for r in rows)}
    sa, sb = stats(A), stats(B)
    mech = [t for t in wins if (res[t][B].get('tool_calls') or 0) > 28]
    v2_refused29 = [t for t in wins if (res[t][A].get('tool_calls') or 0) >= 28]
    sens = [t for t in tasks if t not in flagged and t not in EXPOSED]
    out[run] = {'tasks': len(tasks), 'v2': sa, 'c32': sb, 'wins': wins, 'losses': losses, 'net': len(wins) - len(losses),
                'flagged_rows_tasks': flagged,
                'wins_using_calls_29_32': mech, 'wins_where_v2_hit_28': v2_refused29,
                'time_change_pct': round(100 * (sb['mean_s'] / sa['mean_s'] - 1), 1),
                'sensitivity_excl_flagged_and_exposed': {'n': len(sens),
                    'v2': sum(bool(res[t][A].get('resolved')) for t in sens), 'c32': sum(bool(res[t][B].get('resolved')) for t in sens)}}
    tot['w'] += len(wins); tot['l'] += len(losses); tot['v2'] += sa['resolved']; tot['c32'] += sb['resolved']
out['combined'] = {**tot, 'net': tot['w'] - tot['l']}
print(json.dumps(out, indent=1))
json.dump(out, open('readout.json', 'w'), indent=1)
