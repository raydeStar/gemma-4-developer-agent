"""Why r1 and r2 disagree: per-run behaviour of c32's extra calls, and the losses. Metadata only."""
import json, glob, re
from readout import load
A, B = 'ext-budgetaware-v2', 'v2-c32'
CAP = 8 * 60 * 0.61
for run in ('r1', 'r2'):
    res = load(run)
    ext = [t for t in res if (res[t][B].get('tool_calls') or 0) > 28]
    solved_ext = [t for t in ext if res[t][B].get('resolved')]
    capped_ext = [t for t in ext if (res[t][B].get('duration_seconds') or 0) >= CAP * 0.97]
    # tasks where v2 stopped at its 28-call cap before the time cap (the targeted pool)
    pool = [t for t in res if (res[t][A].get('tool_calls') or 0) >= 28 and (res[t][A].get('duration_seconds') or 0) < CAP * 0.97 and not res[t][A].get('resolved')]
    pool_won = [t for t in pool if res[t][B].get('resolved')]
    print(f'{run}: c32 used calls 29-32 in {len(ext)} tasks -> solved {len(solved_ext)}, hit time cap {len(capped_ext)}')
    print(f'   targeted pool (v2 unresolved, stopped at 28 calls with time left): {len(pool)} -> c32 solved {len(pool_won)} {pool_won}')
    for t in sorted(t for t in res if bool(res[t][A].get('resolved')) != bool(res[t][B].get('resolved'))):
        a, b = res[t][A], res[t][B]
        f = lambda r: f"{'PASS' if r.get('resolved') else 'fail'} {r.get('tool_calls')}c {round(r.get('duration_seconds') or 0)}s {'empty' if not r.get('patch_chars') else 'patch'}"
        print(f'   {"WIN " if b.get("resolved") else "LOSS"} {t:18s} v2[{f(a)}]  c32[{f(b)}]')
