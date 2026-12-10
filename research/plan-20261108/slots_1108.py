"""Which archive should the remaining daily upload slots carry? (8 Nov 2026, Claude)

CPU only. Reuses the 29 Oct second-pick model (research/second-pick-20261029/second_pick.py) and the 30 Oct leader
scenarios (research/leaderboard-20261030/leader_029.py) unchanged, with today's hosted record:
  c32     1 finish in 9 uploads (58108656, public 0.15 = 9/58; 8 timeouts before it)
  c32-7m  2 finishes in 2 (57711443, 57749966, both 0.15 = 9/58)
  v2      anchor 57671612 finished, 0.18 = 11/58 (plus the author's run, as before)
Completed runs we can already pick: v2 11/58, c32-7m 9/58 twice, c32 9/58.
Policies for the uploads left before 2 Dec:
  A  c32-7m on every slot (a finish takes ~26.7 h with the one-pending limit: ~20 uploads)
  D  c32 on every slot (timeouts resolve in ~12 h, so every daily slot: ~23 uploads)
c32's true bench effect per 54 is weighted two ways: the 29 Oct weights, and weights moved up after F2 (+5 pooled
over two full54 pairs, 7 Nov). tau = 0.25 (the memo's middle case). Fields: v2-class packs of 20 or 50 teams with 25
completed runs each, with and without one leader whose true public mean is 14/58.

  python research/plan-20261108/slots_1108.py   (from the workspace root) -> slots_1108.json
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'second-pick-20261029'))
sys.path.insert(0, str(HERE.parent / 'leaderboard-20261030'))
import second_pick as sp  # noqa: E402
import leader_029 as ld  # noqa: E402

c2 = sp.c2
TAU = 0.25
UPLOADS = {'A': 20, 'D': 23}
WEIGHTS = {'29 Oct weights': {0: 0.3, 1: 0.3, 2: 0.3, 2.75: 0.1},
           'after F2 (+5)': {0: 0.15, 1: 0.25, 2: 0.4, 2.75: 0.2}}
EXISTING = (('v2', 11), ('c32-7m', 9), ('c32-7m', 9), ('c32', 9))

sp.WALL['c32'] = (1.02, 0.025, [False] * 8 + [True], 'plain')
sp.WALL['c32-7m'] = (0.94, 0.03, [True, True], 'plain')


def finals(rng, policy, p32, p7, true, belief):
    n = UPLOADS[policy]
    reps = sp.REPS
    name = 'c32' if policy == 'D' else 'c32-7m'
    p = p32 if policy == 'D' else p7
    done = rng.random((reps, n)) < p[:, None]
    k = len(EXISTING)
    priv = np.zeros((reps, k + n), dtype=int)
    score = np.full((reps, k + n), -1e9)
    for j, (b, pub) in enumerate(EXISTING):
        priv[:, j] = true[b].sample_given_pub(rng, pub, reps)
        score[:, j] = belief[b].e_priv_given_pub[pub]
    pb, pv = true[name].sample(rng, (reps, n))
    priv[:, k:] = pv
    score[:, k:] = np.where(done, belief[name].e_priv_given_pub[np.clip(pb, 0, c2.N_PUBLIC)], -1e9)
    score = score + rng.random(score.shape) * 1e-6
    top2 = np.argpartition(-score, 1, axis=1)[:, :2]
    return np.take_along_axis(priv, top2, axis=1).max(axis=1), done.sum(axis=1)


def main():
    p32, p7, wall = sp.wall_posterior()
    shift, _ = c2.fit_shift(sp.BASE, TAU, False)
    v2 = sp.Tables(shift, TAU, 0)
    rng = np.random.default_rng(sp.RNG_SEED + 1108)
    packs = {n: sp.pack_best(rng, v2, n, 25) for n in (20, 50)}
    lead = sp.pack_best(rng, sp.Tables(shift, TAU, ld.effect_for(shift, 14.0)), 1, 25)
    belief = {'v2': v2, 'c32-7m': v2, 'c32': sp.Tables(shift, TAU, sp.BELIEF_C32)}
    c32_true = {e: sp.Tables(shift, TAU, e) for e in (0, 1, 2, 2.75)}
    out = {'tau': TAU, 'reps': sp.REPS, 'uploads': UPLOADS, 'existing_completed': EXISTING,
           'wall': {k: wall[k]['p_finish_one_upload'] for k in ('c32', 'c32-7m')},
           'wall_80pct': {k: wall[k]['p_finish_80pct_range'] for k in ('c32', 'c32-7m')}, 'rows': {}}
    print('P(finish one upload):', out['wall'], out['wall_80pct'])
    per = {}
    for policy in ('A', 'D'):
        for e, t in c32_true.items():
            true = {'v2': v2, 'c32-7m': v2, 'c32': t}
            final, completed = finals(rng, policy, p32, p7, true, belief)
            per[(policy, e)] = (final, float(completed.mean()))
    for wname, weights in WEIGHTS.items():
        for policy in ('A', 'D'):
            for n in (20, 50):
                for lname, field in (('none', packs[n]), ('real14', np.concatenate([packs[n], lead], axis=1))):
                    vals = [(w, sp.standing(per[(policy, e)][0], field)) for e, w in weights.items()]
                    key = f'{wname} | policy {policy} | pack {n} | leader {lname}'
                    out['rows'][key] = {k: round(sum(w * s[k] for w, s in vals), 4)
                                        for k in ('p_first', 'p_top3', 'expected_prize_usd')}
                    out['rows'][key]['mean_new_completed_runs'] = round(
                        sum(w * per[(policy, e)][1] for e, w in weights.items()), 1)
                    print(key, out['rows'][key])
    (HERE / 'slots_1108.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
