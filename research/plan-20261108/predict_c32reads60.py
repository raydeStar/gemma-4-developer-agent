"""Locked prediction for the 14 Nov full54 x2, v2-c32-reads60 vs v2-c32 (9 Nov 2026, Claude; before any run).

CPU only. Same method as the 7 Nov v2-reads60 prediction (eval/dev-loop/20261030-friday/README.md): reads60's effect
per full54 pair after its screen was 0 / +1 / +2 / +3 at 40 / 24 / 26 / 10%. On top of c32 that is discounted once
more, because the two changes may overlap: reads60 cut calls by 9.6% and turns by 9.5% on the screen, and c32's gain
comes from four more calls, so some of what reads60 saves may already be spent by c32. Discount: move a quarter of
each non-zero weight to 0 -> 0 / +1 / +2 / +3 at 55 / 18 / 19.5 / 7.5%. Pooled net of two full54 pairs ~ Normal(2 x
effect, 4.08) (C1 null SD, research/paper-20261027/c1_power.json), integer net with a continuity correction.

  python research/plan-20261108/predict_c32reads60.py -> predict_c32reads60.json
"""
import json
from math import erf, sqrt
from pathlib import Path

SD = 4.08
PRIOR_V2 = {0: 0.40, 1: 0.24, 2: 0.26, 3: 0.10}
DISCOUNT = 0.25
W = {e: (p * (1 - DISCOUNT) if e else p + DISCOUNT * sum(q for k, q in PRIOR_V2.items() if k)) for e, p in PRIOR_V2.items()}


def cdf(x):
    return 0.5 * (1 + erf(x / sqrt(2)))


def probs(mu):
    up = 1 - cdf((2.5 - mu) / SD)
    down = cdf((-2.5 - mu) / SD)
    return up, 1 - up - down, down


mix = [0.0, 0.0, 0.0]
for e, w in W.items():
    for i, p in enumerate(probs(2 * e)):
        mix[i] += w * p
mean = sum(w * 2 * e for e, w in W.items())
# 80% band of the mixture by a fine grid
grid = [x / 10 for x in range(-200, 201)]
cum = []
for x in grid:
    cum.append(sum(w * cdf((x + 0.5 - 2 * e) / SD) for e, w in W.items()))
lo = next(x for x, c in zip(grid, cum) if c >= 0.10)
hi = next(x for x, c in zip(grid, cum) if c >= 0.90)
out = {'weights': W, 'pooled_net_mean': round(mean, 2), 'pooled_net_80pct': [round(lo), round(hi)],
       'p_confirmed': round(mix[0], 3), 'p_consistent': round(mix[1], 3), 'p_not_confirmed': round(mix[2], 3)}
print(json.dumps(out, indent=1))
(Path(__file__).resolve().parent / 'predict_c32reads60.json').write_text(json.dumps(out, indent=1))
