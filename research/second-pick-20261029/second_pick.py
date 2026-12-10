"""Second pick: what the last five weeks of uploads should be, scored on P(first on private). (29 Oct 2026, Claude)

CPU only. Reuses the C2 model (research/paper-20261027/c2_maxofn.py) and C1's per-task bench rates. No task content.

  python research/second-pick-20261029/second_pick.py   (from the workspace root; needs numpy) -> second_pick.json

1. Wall. A probit fit of every hosted finish and timeout against the bundle's bench time vs v2
   (FRONTIER_2026-10-26 §A1, plus 57671612 v2 and 57711443 c32-7m). Bench ratios carry their own measurement error,
   and repeated runs of one bundle share it. Output: each bundle's chance of finishing one hosted run, with the
   uncertainty kept (finishes of the same bundle are correlated through it).
2. Tournament. We and a pack of v2-class teams each pick two completed runs; the final score is the better private
   score of the two. Picks are made on public scores, which share run-level luck (C2's tau) with private, so
   picking the best public run buys some private score when tau > 0. Policies for our remaining uploads:
     A   leader repeats only (c32-7m);
     B1  c32 at 8 min until one run completes, then leader repeats;  B2  the same until two complete;
     D   c32 at 8 min on every slot.
   A bench effect e per 54 tasks becomes a logit shift on C1's bench rates, applied to the hosted rates (so a
   bench +2.75/54 is worth less on the harder hosted tasks).
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent / 'paper-20261027'
sys.path.insert(0, str(PAPER))
import c2_maxofn as c2  # noqa: E402

RNG_SEED = 20261029
REPS = 20000

# ---------------------------------------------------------------------------------------------------------------
# 1. Wall
# bundle: bench time vs v2 (mean, sd of that estimate), hosted outcomes (True = finished), kind
WALL = {
    'budget-fit': (0.925, 0.033, [True, True], 'plain'),        # 56967114, 57312769; -7.5% [-13.8, -0.7]
    'v2': (1.00, 0.0, [True, True], 'plain'),                   # 57671612 (ours); the author's 0.22 run
    'c32-7m': (0.94, 0.03, [True], 'plain'),                    # 57711443; screen -8.5% (1 run), truncation -4%
    'c32': (1.02, 0.025, [False], 'plain'),                     # 57605562; traces +3.0% [-2.5, +8.9], duration 0.0
    'c32-lean': (1.00, 0.036, [False], 'plain'),                # 57639992; -2.1% [-9.9, +4.2], +1.0% w/o pydicom_1000
    'v5l': (0.965, 0.035, [False], 'skills'),                   # 57278072; bf x 1.036-1.06
    'bf-verifyskill4': (0.96, 0.04, [False], 'skills'),         # 57054295; bf x 1.00-1.07
    'v5c': (1.29, 0.04, [False], 'skills'),                     # 57217483; bf x 1.37-1.42
}
TARGETS = ('c32', 'c32-7m')
C_GRID = np.linspace(0.85, 1.15, 121)   # cliff, in v2 bench-time units
S_GRID = np.linspace(0.005, 0.10, 48)   # per-run hosted noise, SD of log total time
GH_Z, GH_W = np.polynomial.hermite_e.hermegauss(21)
GH_W = GH_W / GH_W.sum()


def ndtr(x):
    """Standard normal CDF (Abramowitz-Stegun 26.2.17, error < 1e-7)."""
    x = np.asarray(x, dtype=float)
    t = 1 / (1 + 0.2316419 * np.abs(x))
    poly = t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))))
    upper = 1 - np.exp(-x * x / 2) / math.sqrt(2 * math.pi) * poly
    return np.where(x >= 0, upper, 1 - upper)


def p_finish(c, s, r):
    return ndtr((np.log(c) - np.log(r)) / s)


def bundle_nodes(mean, sd):
    return (np.array([mean]), np.array([1.0])) if sd == 0 else (mean + sd * GH_Z, GH_W)


def outcome_lik(p, outcomes):
    out = np.ones_like(p)
    for finished in outcomes:
        out = out * (p if finished else 1 - p)
    return out


def wall_posterior(drop=(), c32_outcomes=None):
    """Joint posterior samples of (P finish c32, P finish c32-7m), REPS draws, plus a summary."""
    c, s = np.meshgrid(C_GRID, S_GRID, indexing='ij')
    log_post = np.zeros_like(c)
    for name, (mean, sd, outcomes, _) in WALL.items():
        if name in TARGETS or name in drop:
            continue
        if name == 'v2' and 'v2-author' in drop:
            outcomes = outcomes[:1]
        rs, ws = bundle_nodes(mean, sd)
        lik = sum(w * outcome_lik(p_finish(c, s, r), outcomes) for r, w in zip(rs, ws))
        log_post += np.log(lik + 1e-300)
    base = np.exp(log_post - log_post.max())
    # Targets: joint over (c, s, r_c32 node, r_c32-7m node)
    r1, w1 = bundle_nodes(*WALL['c32'][:2])
    r2, w2 = bundle_nodes(*WALL['c32-7m'][:2])
    P1 = p_finish(c[..., None, None], s[..., None, None], r1[None, None, :, None])
    P2 = p_finish(c[..., None, None], s[..., None, None], r2[None, None, None, :])
    weight = (base[..., None, None] * w1[None, None, :, None] * w2[None, None, None, :]
              * outcome_lik(P1, c32_outcomes or WALL['c32'][2]) * outcome_lik(P2, WALL['c32-7m'][2]))
    cw = weight.sum(axis=(1, 2, 3))
    cw = np.cumsum(cw / cw.sum())
    P1 = np.broadcast_to(P1, weight.shape).ravel()
    P2 = np.broadcast_to(P2, weight.shape).ravel()
    weight = weight.ravel() / weight.sum()
    rng = np.random.default_rng(RNG_SEED)
    idx = rng.choice(weight.size, size=REPS, p=weight)
    p32, p7 = P1[idx], P2[idx]
    summary = {
        'dropped': list(drop),
        'cliff_posterior_median_vs_v2': round(float(C_GRID[np.searchsorted(cw, 0.5)]), 3),
        'cliff_80pct': [round(float(C_GRID[np.searchsorted(cw, q)]), 3) for q in (0.1, 0.9)],
    }
    for name, p in (('c32', p32), ('c32-7m', p7)):
        summary[name] = {
            'p_finish_one_upload': round(float(p.mean()), 3),
            'p_finish_80pct_range': [round(float(np.quantile(p, q)), 2) for q in (0.1, 0.9)],
            'p_at_least_one_of_n': {n: round(float((1 - (1 - p) ** n).mean()), 3) for n in (1, 2, 3, 4, 6, 8)},
            'p_at_least_two_of_n': {n: round(float((1 - (1 - p) ** n - n * p * (1 - p) ** (n - 1)).mean()), 3)
                                    for n in (2, 3, 4, 6, 8)},
        }
    return p32, p7, summary


# ---------------------------------------------------------------------------------------------------------------
# 2. Tournament
BASE = [v['p'] for v in json.loads((PAPER / 'c1_power.json').read_text())['per_task'].values()]
NODES = np.arange(-12, 13) / 4
NODE_W = np.exp(-NODES ** 2 / 2)
NODE_W = NODE_W / NODE_W.sum()
FUTURE_UPLOADS = 28        # after pending 57749966: ~30 Oct to ~29 Nov at ~26.7 h a run, with a margin
BELIEF_C32 = 1.5           # our shrunk belief in c32's bench effect, used only to choose our two picks
EFFECT_WEIGHTS = {0: 0.3, 1: 0.3, 2: 0.3, 2.75: 0.1}   # c32's true bench effect per 54, for the weighted summary


def bench_logit(effect):
    """Logit shift on C1's bench rates that adds `effect` solves per 54."""
    target = sum(BASE) + effect
    lo, hi = -3.0, 3.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if sum(c2.task_ps(BASE, mid, 54, False)) < target else (lo, mid)
    return lo


class Tables:
    """Per-node public/private pmfs for one bundle at one tau."""

    def __init__(self, shift, tau, effect):
        d = bench_logit(effect) if effect else 0.0
        nodes, w = (NODES, NODE_W) if tau else (np.array([0.0]), np.array([1.0]))
        self.w = w
        self.pub = np.array([c2.poisson_binomial(c2.task_ps(BASE, shift + d + tau * z, c2.N_PUBLIC, False)) for z in nodes])
        self.priv = np.array([c2.poisson_binomial(c2.task_ps(BASE, shift + d + tau * z, c2.N_PRIVATE, False)) for z in nodes])
        self.pub_cdf = np.cumsum(self.pub, axis=1)
        self.priv_cdf = np.cumsum(self.priv, axis=1)
        post = self.w[:, None] * self.pub                      # node posterior given public k
        post = post / post.sum(axis=0, keepdims=True)
        self.e_priv_given_pub = np.nan_to_num(post.T @ (self.priv @ np.arange(c2.N_PRIVATE + 1)))
        self.hosted_private_mean = float(self.w @ (self.priv @ np.arange(c2.N_PRIVATE + 1)))

    @staticmethod
    def _inv(cdf, node, u):
        k = cdf.shape[1]
        flat = (cdf + np.arange(cdf.shape[0])[:, None]).ravel()
        return np.searchsorted(flat, node + u * 0.9999999) - node * k

    def sample(self, rng, shape, node=None):
        if node is None:
            node = rng.choice(len(self.w), size=shape, p=self.w)
        pub = self._inv(self.pub_cdf, node, rng.random(shape))
        priv = self._inv(self.priv_cdf, node, rng.random(shape))
        return pub, priv

    def sample_given_pub(self, rng, k, shape):
        post = self.w * self.pub[:, k]
        node = rng.choice(len(self.w), size=shape, p=post / post.sum())
        return self._inv(self.priv_cdf, node, rng.random(shape))


def pack_best(rng, v2, n, m, chunk=2000):
    """Each of n v2-class teams has m completed runs and picks its top two public; returns (REPS, n) finals."""
    out = np.empty((REPS, n), dtype=np.int16)
    for a in range(0, REPS, chunk):
        b = min(REPS, a + chunk)
        pub, priv = v2.sample(rng, (b - a, n, m))
        key = pub + rng.random(pub.shape) * 0.5                   # random tie-break
        top2 = np.argpartition(-key, 1, axis=2)[..., :2]
        out[a:b] = np.take_along_axis(priv, top2, axis=2).max(axis=2)
    return out


def our_finals(rng, policy, p32, p7, true, belief):
    """Our final private score per rep under an upload policy."""
    slots = FUTURE_UPLOADS + 1                                    # pending 57749966 (c32-7m) + future uploads
    bundle = np.zeros((REPS, slots), dtype=np.int8)               # 0 = c32-7m, 1 = c32
    done = np.zeros((REPS, slots), dtype=bool)
    banked = np.zeros(REPS, dtype=int)
    want = {'A': 0, 'B1': 1, 'B2': 2, 'D': 10 ** 6}[policy]
    u = rng.random((REPS, slots))
    for t in range(slots):
        is32 = (banked < want) if t else np.zeros(REPS, dtype=bool)
        bundle[:, t] = is32
        done[:, t] = u[:, t] < np.where(is32, p32, p7)
        banked += done[:, t] & is32
    pub = np.full((REPS, slots + 2), -1)
    priv = np.zeros((REPS, slots + 2), dtype=int)
    score = np.full((REPS, slots + 2), -1e9)
    # existing completed runs: v2 57671612 (11/58) and c32-7m 57711443 (9/58), private drawn given their public
    for j, k in ((0, 11), (1, 9)):
        priv[:, j] = true['v2'].sample_given_pub(rng, k, REPS)
        pub[:, j] = k
        score[:, j] = belief['v2'].e_priv_given_pub[k]
    for name, flag in (('c32-7m', 0), ('c32', 1)):
        sel = (bundle == flag)
        pb, pv = true[name].sample(rng, (REPS, slots))
        pub[:, 2:] = np.where(sel, pb, pub[:, 2:])
        priv[:, 2:] = np.where(sel, pv, priv[:, 2:])
        e = belief[name].e_priv_given_pub[np.clip(pb, 0, c2.N_PUBLIC)]
        score[:, 2:] = np.where(sel & done, e, score[:, 2:])
    score = score + rng.random(score.shape) * 1e-6
    top2 = np.argpartition(-score, 1, axis=1)[:, :2]
    final = np.take_along_axis(priv, top2, axis=1).max(axis=1)
    return final, banked, done.sum(axis=1)


PRIZES = {1: 37000, 2: 18000, 3: 10000}   # main-board prizes (competition overview, read 29 Oct)
# Ties split evenly in 'p_first' / 'expected_prize_usd'; the '_ties_lost' fields are the rules' worst case for us.


def standing(ours, pack):
    """P(first), P(top 3) and expected main-board prize; ties share their ranks evenly."""
    above = (pack > ours[:, None]).sum(axis=1)
    eq = (pack == ours[:, None]).sum(axis=1)
    prize, top3 = np.zeros(len(ours)), np.zeros(len(ours))
    for r, usd in PRIZES.items():
        share = ((r >= above + 1) & (r <= above + eq + 1)) / (eq + 1)
        prize += usd * share
        top3 += share
    first = ((above == 0) / (eq + 1)).mean()
    # Rules 2.b (read 29 Oct): a tie goes to the submission entered first. Ours are mostly later than the leaders',
    # so the worst case is that we lose every tie: rank = above + eq + 1.
    lost = above + eq + 1
    prize_lost = sum(usd * (lost == r) for r, usd in PRIZES.items())
    return {'p_first': round(float(first), 4), 'p_top3': round(float(top3.mean()), 4),
            'expected_prize_usd': int(round(float(prize.mean()), -1)),
            'p_first_ties_lost': round(float((lost == 1).mean()), 4),
            'expected_prize_usd_ties_lost': int(round(float(prize_lost.mean()), -1))}


def main():
    out = {'reps': REPS, 'seed': RNG_SEED, 'future_uploads_after_57749966': FUTURE_UPLOADS,
           'belief_c32_bench_effect_for_picking': BELIEF_C32, 'wall': {}, 'tournament': []}
    p32, p7, summary = wall_posterior()
    out['wall']['main'] = summary
    out['wall']['c32 P(finish next upload) after k more timeouts'] = {
        k: wall_posterior(c32_outcomes=[False] * (1 + k))[2]['c32']['p_finish_one_upload'] for k in (1, 2, 3, 4)}
    for drop in (('v5l', 'bf-verifyskill4', 'v5c'), ('v2-author',)):
        out['wall'][f'without {"+".join(drop)}'] = wall_posterior(drop)[2]
    print(json.dumps(out['wall'], indent=1))

    wall_cases = {'posterior': p32, 'fixed 0.2': np.full(REPS, 0.2), 'fixed 0.5': np.full(REPS, 0.5)}
    for tau in (0.0, 0.25, 0.5):
        shift, _ = c2.fit_shift(BASE, tau, False)
        rng = np.random.default_rng(RNG_SEED + int(tau * 100))
        v2 = Tables(shift, tau, 0)
        c32_true = {e: Tables(shift, tau, e) for e in (0, 1, 2, 2.75)}
        belief = {'v2': v2, 'c32-7m': v2, 'c32': Tables(shift, tau, BELIEF_C32)}
        packs = {(n, m): pack_best(rng, v2, n, m) for n, m in ((20, 25), (50, 25), (20, 10), (20, 40))}
        for e, c32t in c32_true.items():
            true = {'v2': v2, 'c32-7m': v2, 'c32': c32t}
            for wall_name, pw in wall_cases.items():
                if wall_name != 'posterior' and (e not in (0, 2) or tau != 0.25):
                    continue
                for policy in ('A', 'B1', 'B2', 'D'):
                    final, banked, completed = our_finals(rng, policy, pw, p7, true, belief)
                    row = {'tau': tau, 'c32_bench_effect': e, 'c32_hosted_private_gain_of_62':
                           round(c32t.hosted_private_mean - v2.hosted_private_mean, 2),
                           'c32_wall': wall_name, 'policy': policy,
                           'mean_private_score': round(float(final.mean()) / 62, 4),
                           'mean_c32_runs_banked': round(float(banked.mean()), 2),
                           'mean_completed_runs': round(float(completed.mean()) + 2, 1),
                           'standing': {f'pack {n}x{m}': standing(final, pk) for (n, m), pk in packs.items()}}
                    out['tournament'].append(row)
                    print(tau, e, wall_name, policy, row['mean_private_score'], row['mean_c32_runs_banked'],
                          {k: tuple(v.values()) for k, v in row['standing'].items()})
        out.setdefault('pack_mean_private_score', {})[str(tau)] = {
            f'{n}x{m}': round(float(pk.mean()) / 62, 4) for (n, m), pk in packs.items()}
    # Weighted over c32's hosted effect (judgement, from the bench +11 over 4 runs shrunk toward the 16 level or
    # negative v2 variants: mean about +1.2 per 54)
    out['effect_weights'] = EFFECT_WEIGHTS
    out['weighted'] = {}
    for tau in (0.0, 0.25, 0.5):
        for policy in ('A', 'B1', 'B2', 'D'):
            rows = [r for r in out['tournament'] if r['tau'] == tau and r['policy'] == policy and r['c32_wall'] == 'posterior']
            out['weighted'][f'tau {tau} {policy}'] = {
                pack: {k: round(sum(EFFECT_WEIGHTS[r['c32_bench_effect']] * r['standing'][pack][k] for r in rows), 4)
                       for k in ('p_first', 'p_top3', 'expected_prize_usd', 'p_first_ties_lost',
                                 'expected_prize_usd_ties_lost')}
                for pack in ('pack 20x25', 'pack 50x25')}
            print(tau, policy, out['weighted'][f'tau {tau} {policy}'])
    (HERE / 'second_pick.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
