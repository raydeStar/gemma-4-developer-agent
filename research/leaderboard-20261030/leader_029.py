"""What a 0.29 leader does to our odds. (30 Oct 2026, Claude)

CPU only. Reuses the 29 Oct second-pick model (research/second-pick-20261029/second_pick.py) unchanged and adds one
stronger team to the v2-class pack. The leader's true hosted mean is unknown; three scenarios bracket it:
  lucky   12/58 public mean: a v2-class-plus config that drew 17 once (its first 17 entries topped out at 14);
  real14  14/58: a config as good as its old best on average;
  real16  16/58: a genuinely new config, 17 being an ordinary draw.
Like the pack, the leader has 25 completed runs and picks its top two public. tau = 0.25 (the memo's middle case).

  python research/leaderboard-20261030/leader_029.py   (from the workspace root) -> leader_029.json
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'second-pick-20261029'))
import second_pick as sp  # noqa: E402

c2 = sp.c2
TAU = 0.25
LEADER_PUBLIC_MEANS = {'lucky': 12.0, 'real14': 14.0, 'real16': 16.0}


def public_mean(t):
    return float(t.w @ (t.pub @ np.arange(c2.N_PUBLIC + 1)))


def effect_for(shift, target):
    """Bench effect per 54 whose hosted public mean is `target` of 58 (bisection)."""
    lo, hi = 0.0, 30.0
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if public_mean(sp.Tables(shift, TAU, mid)) < target else (lo, mid)
    return (lo + hi) / 2


def main():
    shift, _ = c2.fit_shift(sp.BASE, TAU, False)
    v2 = sp.Tables(shift, TAU, 0)
    p32, p7, _ = sp.wall_posterior()
    rng = np.random.default_rng(sp.RNG_SEED + 30)
    packs = {(n, m): sp.pack_best(rng, v2, n, m) for n, m in ((20, 25), (50, 25))}
    leaders = {}
    for name, target in LEADER_PUBLIC_MEANS.items():
        e = effect_for(shift, target)
        t = sp.Tables(shift, TAU, e)
        leaders[name] = {'bench_effect_per_54': round(e, 2), 'public_mean_of_58': round(public_mean(t), 2),
                         'finals': sp.pack_best(rng, t, 1, 25)}
    c32_true = {e: sp.Tables(shift, TAU, e) for e in sp.EFFECT_WEIGHTS}
    belief = {'v2': v2, 'c32-7m': v2, 'c32': sp.Tables(shift, TAU, sp.BELIEF_C32)}
    out = {'tau': TAU, 'reps': sp.REPS, 'v2_public_mean_of_58': round(public_mean(v2), 2),
           'leaders': {k: {kk: vv for kk, vv in v.items() if kk != 'finals'} for k, v in leaders.items()},
           'leader_private_mean_of_62': {k: round(float(v['finals'].mean()), 2) for k, v in leaders.items()},
           'weighted_over_c32_effect': {}}
    for policy in ('A', 'D'):
        rows = {}
        for e, t in c32_true.items():
            true = {'v2': v2, 'c32-7m': v2, 'c32': t}
            final, _, _ = sp.our_finals(rng, policy, p32, p7, true, belief)
            for (n, m), pk in packs.items():
                for lname in ('none',) + tuple(leaders):
                    field = pk if lname == 'none' else np.concatenate([pk, leaders[lname]['finals']], axis=1)
                    rows.setdefault((n, lname), []).append((sp.EFFECT_WEIGHTS[e], sp.standing(final, field)))
        for (n, lname), vals in rows.items():
            key = f'policy {policy} | pack {n} | leader {lname}'
            out['weighted_over_c32_effect'][key] = {
                k: round(sum(w * s[k] for w, s in vals), 4)
                for k in ('p_first', 'p_top3', 'expected_prize_usd', 'p_first_ties_lost', 'expected_prize_usd_ties_lost')}
            print(key, out['weighted_over_c32_effect'][key])
    (HERE / 'leader_029.json').write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ('v2_public_mean_of_58', 'leaders', 'leader_private_mean_of_62')}, indent=1))


if __name__ == '__main__':
    main()
