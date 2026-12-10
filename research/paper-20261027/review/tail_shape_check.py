"""Tail shape (6 Nov 2026, Claude, for draft 2 section 5) of a lucky v2-class team at 18 entries: share of a >=15 tail that lands at >=17, all six c2 settings,
with and without the two incident-window cosmorin draws. Metadata only; prints to stdout.

  python -I research/paper-20261027/review/tail_shape_check.py
"""
import json
import sys
from pathlib import Path

PAPER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PAPER))
import c2_maxofn as M  # noqa: E402

C1 = json.loads((PAPER / 'c1_power.json').read_text())
base = [v['p'] for v in C1['per_task'].values()]
all_draws = dict(M.DRAWS)
for label, draws in (('all draws', all_draws),
                     ('no cosmorin', {k: v for k, v in all_draws.items() if not k.startswith('cosmorin')})):
    M.DRAWS = draws
    for homog in (False, True):
        for tau in M.TAU_GRID:
            shift, _ = M.fit_shift(base, tau, homog)
            d = M.draw_dist(base, shift, tau, M.N_PUBLIC, homog)
            b18 = M.best_of(d, 18)
            share = b18[17] / b18[15]
            print(f'{label:12s} homog={homog!s:5s} tau={tau}: share>=17 of >=15 = {share:.3f} -> {(1 - share) / share:.1f} to 1')
