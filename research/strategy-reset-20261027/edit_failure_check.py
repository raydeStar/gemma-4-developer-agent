"""Edit-failure incidence on real v2 traces (27 Oct, Claude). Metadata only: reads research/r21-reset-20261026/
runs_extract.json (tool name, status, error type, timestamps, resolved flag). No patch text, thoughts or tool output.

A failed edit is an edit_file step with status adk_error (ADK argument rejection, not counted against the call budget)
or error (FileEditError), excluding BudgetExceeded. Seconds burned = time from the previous event to the failed step's
end. Fair comparison: episodes that made at least one edit_file call.

Run: python -I research/strategy-reset-20261027/edit_failure_check.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = json.loads((ROOT / 'research/r21-reset-20261026/runs_extract.json').read_text())['runs']


def episode(e):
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
    return {'solved': str(e['resolved']) == 'True', 'edits': edits, 'fails': fails, 'maxrun': maxrun, 'burn': burn}


eps = [episode(e) for v in RUNS.values() if v.get('n_traced') for e in v['rows'] if e['bundle'] == 'ext-budgetaware-v2']
groups = {
    'all v2 episodes': eps,
    'made >=1 edit, no failed edit': [x for x in eps if x['edits'] and not x['fails']],
    '>=1 failed edit': [x for x in eps if x['fails']],
    '>=3 consecutive failed edits': [x for x in eps if x['maxrun'] >= 3],
}
out = {}
for name, g in groups.items():
    out[name] = {'episodes': len(g), 'solved': sum(x['solved'] for x in g),
                 'solve_rate': round(sum(x['solved'] for x in g) / len(g), 3) if g else None,
                 'mean_failed_edits': round(sum(x['fails'] for x in g) / len(g), 2) if g else None,
                 'mean_seconds_burned': round(sum(x['burn'] for x in g) / len(g), 1) if g else None}
    print(name, out[name])
(Path(__file__).with_suffix('.json')).write_text(json.dumps(out, indent=2))
