"""Offline sizing for thinking_budget 1024 / 512: upper bound on summed agent time saved, from existing traces.

Same method as research/r21-reset-20261026/FRONTIER_2026-10-26.md section C4 (analyze.py tokens()): per LLM call,
the thought-token upper bound is completion tokens minus the fitted tool-call and visible-text tokens; tokens above
the budget, times each run's fitted seconds per token, are the time a budget could remove. On time-capped episodes
the saved tokens are re-spent rather than banked, hence the second column. Thoughts cut at the budget can also
spill into visible text, so the real saving is below the bound. Reruns 3072/2048 to check it reproduces C4.

Run: python -I eval/dev-loop/20261027-thinking-light/sizing.py  -> sizing.json + console table
"""
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'research/r21-reset-20261026'))
import analyze as A  # noqa: E402  (reads runs_extract.json: structural metadata only)

BUDGETS = (3072, 2048, 1024, 512)
GROUPS = {'v2': lambda nm, b: b in (A.V2, A.V2REP), 'c32': lambda nm, b: b == 'v2-c32'}


def size(flt):
    calls = []
    for nm, run, r in A.arm_rows(flt):
        for c in A.calls_of(r):
            c['run'], c['row'] = nm, r
            calls.append(c)
    _, bA, v, ctc, _ = A.lstsq([[c['th'], c['ac'], c['vis'], c['ntc'], 1.0] for c in calls], [c['ct'] for c in calls])
    ub = [max(0.0, c['ct'] - bA * c['ac'] - ctc * c['ntc'] - v * c['vis']) for c in calls]
    spt = {nm: A.sec_per_token(A.RUNS[nm])[0] for nm in {c['run'] for c in calls}}
    rows = {id(c['row']): c for c in calls}.values()
    eps = [A.episode(c['row'], A.cap_of(A.RUNS[c['run']], c['row']['bundle'])) for c in rows]
    agent_total = sum(e['agent'] for e in eps)
    out = {'calls': len(calls), 'episodes': len(eps), 'agent_s_total': round(agent_total),
           'completion_tokens': sum(c['ct'] for c in calls), 'thought_ub_tokens': round(sum(ub))}
    for B in BUDGETS:
        ex_all = ex_unc = tok = 0.0
        for c, u in zip(calls, ub):
            sec = max(0.0, u - B) * spt[c['run']]
            tok += max(0.0, u - B)
            ex_all += sec
            if c['row']['err'] != 'time_cap':
                ex_unc += sec
        out[f'budget{B}'] = {'calls_over': sum(u > B for u in ub), 'share_calls_over': round(sum(u > B for u in ub) / len(ub), 3),
                             'tokens_over_share_of_completion': round(tok / out['completion_tokens'], 4),
                             'ub_saved_pct_all': round(ex_all / agent_total, 4),
                             'ub_saved_pct_uncapped_rows': round(ex_unc / agent_total, 4)}
    return out


def main():
    res = {g: size(f) for g, f in GROUPS.items()}
    published = json.loads((ROOT / 'research/r21-reset-20261026/analysis.json').read_text(encoding='utf-8'))['C']
    res['reproduces_C4'] = all(res[g][f'budget{B}']['ub_saved_pct_all'] == published[g][f'budget{B}_ub_saved_pct_all']
                               for g in GROUPS for B in (3072, 2048))
    m = published['think2048_measured']
    res['think2048_calibration'] = {'bound_v2_at_2048': res['v2']['budget2048']['ub_saved_pct_all'],
                                    'measured_v2_think2048': m['v2-think2048']['time_vs_v2'],
                                    'same_run_v2_repeat': m['ext-budgetaware-v2-rep']['time_vs_v2'], 'n_tasks': m['v2-think2048']['n']}
    (HERE / 'sizing.json').write_text(json.dumps(res, indent=2) + '\n', encoding='utf-8')
    for g in GROUPS:
        print(g, res[g]['episodes'], 'episodes', res[g]['calls'], 'calls')
        for B in BUDGETS:
            e = res[g][f'budget{B}']
            print(f'  {B:>5}: <= {e["ub_saved_pct_all"]:.1%} all, <= {e["ub_saved_pct_uncapped_rows"]:.1%} on uncapped rows, '
                  f'{e["share_calls_over"]:.1%} of calls over')
    print('reproduces C4:', res['reproduces_C4'], '| think2048 calibration:', res['think2048_calibration'])


if __name__ == '__main__':
    main()
