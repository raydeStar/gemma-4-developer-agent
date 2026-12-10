"""What does giving up one final pick (to an E4B small-model entry) cost on the main board? (8 Nov 2026, Claude)

CPU only. Same model and inputs as slots_1108.py, policy D (c32 on every slot), 'after F2 (+5)' weights. Compares our
final private score when we keep the better of two picks (both main-board) against keeping only our single best
public pick on the main board (the other pick spent on an E4B entry).

  python research/plan-20261108/onepick_1108.py   (from the workspace root) -> onepick_1108.json
"""
import json

import numpy as np

import slots_1108 as s

sp, c2 = s.sp, s.c2


def finals(rng, picks, p32, true, belief):
    n, reps = s.UPLOADS['D'], sp.REPS
    done = rng.random((reps, n)) < p32[:, None]
    k = len(s.EXISTING)
    priv = np.zeros((reps, k + n), dtype=int)
    score = np.full((reps, k + n), -1e9)
    for j, (b, pub) in enumerate(s.EXISTING):
        priv[:, j] = true[b].sample_given_pub(rng, pub, reps)
        score[:, j] = belief[b].e_priv_given_pub[pub]
    pb, pv = true['c32'].sample(rng, (reps, n))
    priv[:, k:] = pv
    score[:, k:] = np.where(done, belief['c32'].e_priv_given_pub[np.clip(pb, 0, c2.N_PUBLIC)], -1e9)
    score = score + rng.random(score.shape) * 1e-6
    top = np.argsort(-score, axis=1)[:, :picks]
    return np.take_along_axis(priv, top, axis=1).max(axis=1)


def main():
    p32, _, _ = sp.wall_posterior()
    shift, _ = c2.fit_shift(sp.BASE, s.TAU, False)
    v2 = sp.Tables(shift, s.TAU, 0)
    rng = np.random.default_rng(sp.RNG_SEED + 1109)
    packs = {n: sp.pack_best(rng, v2, n, 25) for n in (20, 50)}
    lead = sp.pack_best(rng, sp.Tables(shift, s.TAU, s.ld.effect_for(shift, 14.0)), 1, 25)
    belief = {'v2': v2, 'c32-7m': v2, 'c32': sp.Tables(shift, s.TAU, sp.BELIEF_C32)}
    weights = s.WEIGHTS['after F2 (+5)']
    out = {}
    for picks in (2, 1):
        per = {e: finals(rng, picks, p32, {'v2': v2, 'c32-7m': v2, 'c32': sp.Tables(shift, s.TAU, e)}, belief)
               for e in weights}
        for n in (20, 50):
            for lname, field in (('none', packs[n]), ('real14', np.concatenate([packs[n], lead], axis=1))):
                vals = [(w, sp.standing(per[e], field)) for e, w in weights.items()]
                key = f'{picks} main-board pick(s) | pack {n} | leader {lname}'
                out[key] = {k: round(sum(w * v[k] for w, v in vals), 4) for k in ('p_first', 'p_top3', 'expected_prize_usd')}
                print(key, out[key])
    (s.HERE / 'onepick_1108.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
