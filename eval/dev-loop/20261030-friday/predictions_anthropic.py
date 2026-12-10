"""Anthropic's locked predictions, 28 Oct, before any of these results (CPU only; reuses the C1/C2 paper models).

  python -I eval/dev-loop/20261030-friday/predictions_anthropic.py  -> PREDICTIONS_ANTHROPIC_2026-10-28.json

1. Hosted 57711443 (c32-7m, uploaded 27 Oct 19:25 UTC): P(finishes the wall) and its public score if it does.
2. Friday confirm x2 (c32-7m vs v2, two full54 pairs): pooled net, verdict probabilities, pooled duration.
3. Friday v24 time/wall check (if leftover quota runs it): total duration vs v2.

Solve effect prior for c32-7m, per full54 run, centred on 0: the 26 Oct swing20 screen was net 0 (5W/5L, three of
c32's late-edit tasks lost), truncating c32's traces at 7 min gives -4 (rule A) to -1 (rule C) over two runs
(FRONTIER_2026-10-26 B3), against c32's +11 over 4 runs at 8 min. Time and wall numbers are judgement, stated below.
"""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
PAPER = ROOT / 'research/paper-20261027'
sys.path.insert(0, str(PAPER))
import c1_power as c1  # noqa: E402
import c2_maxofn as c2  # noqa: E402

EFFECT_PRIOR = {-2: 0.1, -1: 0.2, 0: 0.4, 1: 0.2, 2: 0.1}  # c32-7m minus v2, solves per full54 run
P_WALL = 0.75  # c32-7m at ~0.915 of v2's bench time; finished: 0.925 (x2), 1.00 (x2); timed out: ~0.93-1.03 (x4)
TAU = 0.25  # run-level shared luck, the C2 middle case


def quantile(dist, q):
    acc = 0.0
    for k, v in enumerate(dist):
        acc += v
        if acc >= q:
            return k
    return len(dist) - 1


def hosted():
    per_task = json.loads((PAPER / 'c1_power.json').read_text())['per_task']
    base = [v['p'] for v in per_task.values()]
    shift, _ = c2.fit_shift(base, TAU, False)
    v2_mean = sum(c2.task_ps(base, shift, c2.N_PUBLIC, False))
    mix = [0.0] * (c2.N_PUBLIC + 1)
    for effect, w in EFFECT_PRIOR.items():
        target = v2_mean + effect * c2.N_PUBLIC / 54
        lo, hi = -3.0, 3.0
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if sum(c2.task_ps(base, shift + mid, c2.N_PUBLIC, False)) < target else (lo, mid)
        for k, v in enumerate(c2.draw_dist(base, shift + lo, TAU, c2.N_PUBLIC, False)):
            mix[k] += w * v
    score = lambda k: math.floor(100 * k / 58) / 100  # noqa: E731  public = k/58 truncated
    mean = sum(k * v for k, v in enumerate(mix))
    return {'p_finishes_wall': P_WALL, 'p_timeout_or_error': round(1 - P_WALL, 2),
            'expected_resolution_utc': '2026-10-28 19:25 to 22:25 (24-27 h after upload)',
            'if_scored': {'v2_class_mean_solves_of_58': round(v2_mean, 2), 'mean_solves_of_58': round(mean, 2),
                          'median_score': score(quantile(mix, 0.5)),
                          'interval_80pct': [score(quantile(mix, 0.1)), score(quantile(mix, 0.9))],
                          **{f'P(score >= {score(k):.2f})': round(sum(mix[k:]), 3) for k in (9, 11, 13, 14)}},
            'unconditional': {f'P(scores >= {score(k):.2f})': round(P_WALL * sum(mix[k:]), 3) for k in (11, 13)}}


def confirm():
    data = json.loads((PAPER / 'c1_power.json').read_text())
    p = {t: v['p'] for t, v in data['per_task'].items()}
    tasks = sorted(p)
    pooled = {}
    for effect, w in EFFECT_PRIOR.items():
        q = c1.shifted(p, c1.solve_shift(p, effect))
        for x, v in c1.net_dist(p, q, tasks, 2).items():
            pooled[x] = pooled.get(x, 0.0) + w * v
    mean = sum(x * v for x, v in pooled.items())
    cum, lo, hi = 0.0, None, None
    for x in sorted(pooled):
        cum += pooled[x]
        lo = x if lo is None and cum >= 0.1 else lo
        hi = x if hi is None and cum >= 0.9 else hi
    return {'tasks_per_run': len(tasks), 'pooled_net_mean': round(mean, 2), 'pooled_net_80pct': [lo, hi],
            'P(CONFIRMED, >= +3)': round(sum(v for x, v in pooled.items() if x >= 3), 3),
            'P(WALL-SAFE EQUIVALENT, -2..+2)': round(sum(v for x, v in pooled.items() if -2 <= x <= 2), 3),
            'P(PARK, <= -3)': round(sum(v for x, v in pooled.items() if x <= -3), 3),
            'pooled_duration_change': {'point': '-6%', 'interval_80pct': ['-10%', '-2%'],
                                       'why': 'swing20 screen -8.5% (one run), truncation at 7 min -4.0% [-8.8, +1.0]; '
                                              'shrunk toward the truncation estimate'},
            'verdict': 'WALL-SAFE EQUIVALENT'}


def v24():
    return {'p_runs': 0.7, 'why_p_runs': 'needs >= 5.05 quota-h left after two confirm runs (22 h expected, 26.6 h cap)',
            'total_duration_vs_v2': {'point': '+3%', 'interval_80pct': ['-5%', '+10%'],
                                     'why': 'T 1.0 / top_k 64 alone measured +6.8% (one full54); shorter prompt and '
                                            'no graph tools shave prompt tokens; its submit-early rule is a '
                                            'count-tracking rule, which v2 follows rarely (C3)'},
            'P(eligible for week 2, duration <= v2 +5%)': 0.6,
            'net_solves_info_only': {'point': 0, 'interval_80pct': [-3, 3]}}


def main():
    out = {'locked_by': 'Anthropic (Claude)', 'locked_before': 'any result of 57711443, the Friday confirm runs or v24',
           'effect_prior_c32_7m_per_full54': EFFECT_PRIOR, 'tau': TAU,
           'hosted_57711443': hosted(), 'friday_confirm_x2': confirm(), 'friday_v24_time_check': v24()}
    path = Path(__file__).with_name('PREDICTIONS_ANTHROPIC_2026-10-28.json')
    path.write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
