"""Referee checks for PAPER_DRAFT.md at commit f992be9a (4 Nov 2026, Claude, arguments review). Metadata only.

CPU-only. Reuses the paper's own model code (c1_power.py, c2_maxofn.py, c32_pooled.py) and the shared loader
(runs.py -> research/r21-reset-20261026/extract_runs.py). Reads resolved flags only; no patch text, thoughts, tool
output, test output, task content, hidden tests or holdout material. Prints to stdout; writes no file.

Checks:
  A. c32 leave-one-run-out: how much of the pooled +12 (p 0.034) rests on one run.
  B. Do the time-cut variants (c32-7m, c32-7m5) contradict c32's estimated gain? P(net <= observed) if each kept
     all, half, or none of c32's estimated logit shift.
  C. The 0.29 leader under the paper's own max-of-N model: per-team vs board-wide probability, and how a lucky
     v2-class tail would split between 15-16 and 17+.
  D. Max-of-N sensitivity to dropping the two cosmorin draws dated 21-22 Oct (inside the scorer incident window
     recorded in research/r21-reset-20261026/EXTERNAL_2026-10-26.md section 2.1).
  E. Width of the 95% interval for v2's run-to-run SD (nine full54 runs), against the model's 2.04.

Run from the workspace root:  python -I research/paper-20261027/review/claude_review_checks.py
"""
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
sys.path.insert(0, str(PAPER))
import c1_power as C  # noqa: E402
import c2_maxofn as M  # noqa: E402
import runs as R  # noqa: E402

C1 = json.loads((PAPER / 'c1_power.json').read_text())
P = {k: v['p'] for k, v in C1['per_task'].items()}
F2 = R.ROOT / 'eval/dev-loop/20261030-friday/confirm-full54-c32-vs-v2'
C7M5 = R.ROOT / 'eval/dev-loop/20261030-friday/info23-c32-7m5-vs-v2'


def paired(run, cand):
    rows = {(e['bundle'], e['task']): e for e in run['rows'] if not e.get('infra')}
    tasks = sorted(k for (b, k) in rows if b == cand and (R.V2, k) in rows and k in P)
    return tasks, sum(R.solved(rows[(cand, k)]) - R.solved(rows[(R.V2, k)]) for k in tasks)


def load_extra(root_glob_base):
    out = []
    for out_dir in sorted(root_glob_base.glob('out-v*')):
        for root in sorted(out_dir.glob('*/working/full54')):
            run = R._load_new(root.relative_to(R.ROOT).as_posix(), 'Kaggle 4xL4 conc2')
            run['rows'] = [e for e in run['rows'] if e['task'] not in R.EXCLUDED]
            out.append((out_dir.name, run))
    return out


def null_of(task_sets):
    d = {0: 1.0}
    for ts in task_sets:
        d = C.conv(d, C.net_dist(P, P, ts, 1))
    return d


def alt_of(task_sets, shift):
    q = C.shifted(P, shift)
    d = {0: 1.0}
    for ts in task_sets:
        d = C.conv(d, C.net_dist(P, q, ts, 1))
    return d


def le(dist, x):
    return sum(v for k, v in dist.items() if k <= x)


def expected_net(task_sets, shift):
    q = C.shifted(P, shift)
    return sum(q[k] - P[k] for ts in task_sets for k in ts)


def solve_shift_for(task_sets, target):
    lo, hi = -5.0, 5.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if expected_net(task_sets, mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def main():
    all_runs = R.runs()
    # A. c32 runs as c32_pooled.py builds them
    c32 = [(r['run'], all_runs[r['run']]) for r in C1['variants_vs_v2']['v2-c32']['runs']]
    c32 += [(f'F2 {n}', run) for n, run in load_extra(F2)]
    per = [(name,) + paired(run, 'v2-c32') for name, run in c32]
    print('A. c32 runs:', [(n, len(t), net) for n, t, net in per])
    tot = sum(x[2] for x in per)
    print(f'   pooled {tot:+d}, P(>=) {C.tail(null_of([x[1] for x in per]), tot):.3f}')
    for i, (n, t, net) in enumerate(per):
        rest = [x for j, x in enumerate(per) if j != i]
        r_net = sum(x[2] for x in rest)
        print(f'   without {n:10s}: pooled {r_net:+d} over {len(rest)} runs, P(>=) {C.tail(null_of([x[1] for x in rest]), r_net):.3f}')

    # B. time-cut variants against c32's estimated shift (moment fit: expected pooled net over c32's task sets = observed)
    d_hat = solve_shift_for([x[1] for x in per], tot)
    per54 = sum(C.shifted(P, d_hat)[k] - P[k] for k in C.FULL54)
    print(f'B. c32 moment shift {d_hat:.3f} = {per54:+.2f} per full54')
    t7m, n7m = paired(all_runs['c32_7m_screen'], 'v2-c32-7m')
    c7m5 = [paired(run, 'v2-c32-7m5') for _, run in load_extra(C7M5)]
    cases = [('c32-7m (1 x 20)', [t7m], n7m), ('c32-7m5 (2 x 23)', [t for t, _ in c7m5], sum(n for _, n in c7m5)),
             ('both time cuts pooled', [t7m] + [t for t, _ in c7m5], n7m + sum(n for _, n in c7m5))]
    for label, ts, obs in cases:
        tasks = sum(len(t) for t in ts)
        row = {f'keep {int(f * 100)}%': round(le(alt_of(ts, f * d_hat), obs), 3) for f in (1.0, 0.5)}
        row['no effect'] = round(le(null_of(ts), obs), 3)
        row['expected net if kept all'] = round(expected_net(ts, d_hat), 2)
        print(f'   {label}: {tasks} paired tasks, observed {obs:+d}; P(net <= observed):', row)

    # C/D. max-of-N, main model and tau sensitivities, with and without the two incident-window cosmorin draws
    base = [v['p'] for v in C1['per_task'].values()]
    teams_ge12_30oct = 1 + 6 + 55 + 244  # research/leaderboard-20261030/leaderboard-summary-20261030T1430Z.json
    draws_all = dict(M.DRAWS)
    draws_clean = {k: v for k, v in M.DRAWS.items() if not k.startswith('cosmorin')}
    for label, draws in (('all four draws (as in the paper)', draws_all), ('without the 21-22 Oct cosmorin draws', draws_clean)):
        M.DRAWS = draws
        print(f'C/D. {label}')
        for tau in M.TAU_GRID:
            shift, _ = M.fit_shift(base, tau, False)
            d = M.draw_dist(base, shift, tau, M.N_PUBLIC, False)
            mean = sum(k * v for k, v in enumerate(d))
            b18, b17, b23 = M.best_of(d, 18), M.best_of(d, 17), M.best_of(d, 23)
            per_team = b18[17]
            cond = b18[17] / b18[12]
            p_any = 1 - (1 - cond) ** teams_ge12_30oct
            at_15_16 = teams_ge12_30oct * (b18[15] - b18[17]) / b18[12]
            print(f'   tau {tau}: mean {mean:.2f}/58 ({mean / 58:.3f}); E[best of 23] {sum(b23[1:]):.2f}; '
                  f'P(best17>=14) {b17[14]:.3f}; 26 Oct board n=17 -> >=13 {246 * b17[13] / b17[12]:.0f}, '
                  f'>=14 {246 * b17[14] / b17[12]:.0f}, >=15 {246 * b17[15] / b17[12]:.1f}')
            print(f'           0.29: per team (18 entries) {per_team:.4f}; any of {teams_ge12_30oct} teams at >=12 '
                  f'reaching 17 {p_any:.2f}; expected teams at 15-16 under the same model {at_15_16:.1f}; '
                  f'share of a >=15 tail landing at >=17 {b18[17] / b18[15]:.3f}')
    M.DRAWS = draws_all

    # E. chi-square interval for the SD of nine runs (8 df): quantiles 2.180 and 17.535
    sd_obs = C1['v2_full54_counts']['sd']
    lo, hi = sd_obs * math.sqrt(8 / 17.535), sd_obs * math.sqrt(8 / 2.180)
    print(f"E. v2 full54 SD {sd_obs} over nine runs: 95% interval {lo:.2f}-{hi:.2f}; model single-arm SD "
          f"{C1['v2_full54_counts']['model_single_arm_sd']}")


if __name__ == '__main__':
    main()
