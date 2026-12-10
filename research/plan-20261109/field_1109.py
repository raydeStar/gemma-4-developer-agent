"""Where can we finish on the private board, against the real field? (9 Nov 2026, Claude Fable 5.2)

CPU only. The 29 Oct / 8 Nov odds models (second_pick.py, slots_1108.py) ranked us against a "pack" of 20 or 50
v2-class teams. The board has 5,127 teams, and best public score rises with submission count the way max-of-N of one
v2-class population predicts. This script ranks us against that field instead.

Field: every team on the 8 Nov board, from board_20261108.json (best public k/58 and submission count per team; no
names). A team is v2-class if its best score is plausible for v2 with that many runs (P(max of m <= k) >= 2%); the
rest are weaker and left out. Each v2-class team's final is the better private score of its two best public runs,
drawn conditional on its best public score (matters only when tau > 0). The 0.29 leader is modelled separately as an
agent whose true public mean is 14/58 (research/leaderboard-20261030), conditional on its 17/58 best of 18.
Submission counts are taken as completed runs (cap 60); a second pass halves them.

Us: slots_1108.finals with today's hosted record (c32 1 finish in 10; 22 c32 slots or 19 c32-7m slots left), weights
'after F2 (+5)'. Rank = 1 + teams above + half the teams tied (also: all ties lost, Rules 2.b).

What it would take: a hypothetical bundle with true bench effect E per 54 over v2 and 10 completed runs.

  python research/plan-20261109/field_1109.py [leaderboard.zip]   (from the workspace root) -> field_1109.json
"""
import csv
import io
import json
import math
from pathlib import Path
import sys
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'plan-20261108'))
import slots_1108 as s  # noqa: E402

sp, c2, ld = s.sp, s.c2, s.ld
sp.WALL['c32'] = (1.02, 0.025, [False] * 9 + [True], 'plain')   # 58144774 timed out 9 Nov: 1 finish in 10
s.UPLOADS = {'A': 19, 'D': 22}
RANKS = {'first': 1, 'top 3': 3, 'top 10': 10, 'top 50': 50, 'top 5% (256)': 256, 'top 10% (513)': 513}
M_BUCKETS = (1, 2, 3, 4, 5, 6, 8, 10, 13, 16, 20, 25, 32, 40, 50, 60)
NP = c2.N_PRIVATE


def board(zip_path=None):
    target = HERE / 'board_20261108.json'
    if zip_path:
        with zipfile.ZipFile(zip_path) as z:
            rows = list(csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding='utf-8-sig')))
        pairs = sorted((round(float(r['Score']) * 58 + 0.49), int(r['SubmissionCount'])) for r in rows)
        target.write_text(json.dumps({'source': 'Kaggle leaderboard download, 8 Nov 2026 (no team names)',
                                      'k58_and_submissions': pairs}))
    return [tuple(p) for p in json.loads(target.read_text())['k58_and_submissions']]


def bucket(m):
    return max(b for b in M_BUCKETS if b <= max(1, m))


def class_pmf(T, best, m, rng, n=6000):
    """pmf of a team's final private score, given its best public score and m completed runs of bundle T."""
    post = T.w * T.pub[:, best]
    node_b = rng.choice(len(T.w), size=n, p=post / post.sum())
    priv_b = T._inv(T.priv_cdf, node_b, rng.random(n))
    if m == 1:
        final, wt = priv_b, np.ones(n)
    else:
        cb = T.pub_cdf[:, best]                                   # P(pub <= best | node)
        pn = T.w * cb
        node_o = rng.choice(len(T.w), size=(n, m - 1), p=pn / pn.sum())
        pub_o = T._inv(T.pub_cdf, node_o, rng.random((n, m - 1)) * cb[node_o])
        priv_o = T._inv(T.priv_cdf, node_o, rng.random((n, m - 1)))
        wt = 1.0 / (1 + (pub_o == best).sum(axis=1))              # one run fixed at the best: undo the tie over-count
        j = (pub_o + rng.random(pub_o.shape) * 0.5).argmax(axis=1)
        final = np.maximum(priv_b, priv_o[np.arange(n), j])
    pmf = np.bincount(final, weights=wt, minlength=NP + 1)[:NP + 1]
    return pmf / pmf.sum()


def field_counts(T, lead, pairs, rng, halve):
    """Mean and variance of the number of teams at >= x and > x on private, for x = 0..62."""
    q = T.w @ T.pub_cdf                                           # P(one run's public <= k)
    classes, weaker = {}, 0
    leader_k = max(k for k, _ in pairs)
    for k, n in pairs:
        if k == leader_k:
            continue
        m = bucket(min(60, max(1, n // 2 if halve else n)))
        if q[k] ** m < 0.02:
            weaker += 1
            continue
        classes[(k, m)] = classes.get((k, m), 0) + 1
    ge_mean, ge_var = np.zeros(NP + 2), np.zeros(NP + 2)
    for (k, m), cnt in classes.items():
        tail = np.append(class_pmf(T, k, m, rng)[::-1].cumsum()[::-1], 0.0)   # P(final >= x), x = 0..63
        ge_mean += cnt * tail
        ge_var += cnt * tail * (1 - tail)
    lead_tail = np.append(class_pmf(lead, leader_k, 16, rng)[::-1].cumsum()[::-1], 0.0)
    ge_mean += lead_tail
    ge_var += lead_tail * (1 - lead_tail)
    return ge_mean, ge_var, sum(classes.values()), weaker


def p_count_le(mean, var, r):
    """P(count <= r) for a sum of independent Bernoullis: Poisson when small, normal otherwise."""
    if r < 0:
        return 0.0
    if mean < 60:
        term, acc = math.exp(-mean), 0.0
        for i in range(r + 1):
            acc += term
            term *= mean / (i + 1)
        return min(1.0, acc)
    return 0.5 * (1 + math.erf((r + 0.5 - mean) / math.sqrt(2 * max(var, 1e-9))))


def rank_table(ge_mean, ge_var):
    """P(rank <= R | our private = x): ties half ahead of us ('mid') and all ahead ('lost')."""
    out = {}
    for name, r in RANKS.items():
        mid, lost = np.zeros(NP + 1), np.zeros(NP + 1)
        for x in range(NP + 1):
            gt, eq = ge_mean[x + 1], ge_mean[x] - ge_mean[x + 1]
            mid[x] = p_count_le(gt + 0.5 * eq, ge_var[x + 1] + 0.25 * (ge_var[x] - ge_var[x + 1]), r - 1)
            lost[x] = p_count_le(ge_mean[x], ge_var[x], r - 1)
        out[name] = (mid, lost)
    return out


def summarise(final, table):
    return {name: {'mid': round(float(mid[final].mean()), 4), 'ties_lost': round(float(lost[final].mean()), 4)}
            for name, (mid, lost) in table.items()}


def main():
    pairs = board(sys.argv[1] if len(sys.argv) > 1 else None)
    weights = s.WEIGHTS['after F2 (+5)']
    out = {'teams': len(pairs), 'cases': {}}
    for tau in (0.0, 0.25):
        s.TAU = tau
        rng = np.random.default_rng(sp.RNG_SEED + 1109 + int(tau * 100))
        p32, p7, wall = sp.wall_posterior()
        shift, _ = c2.fit_shift(sp.BASE, tau, False)
        v2 = sp.Tables(shift, tau, 0)
        lead_effect = ld.effect_for(shift, 14.0)
        lead = sp.Tables(shift, tau, lead_effect)
        belief = {'v2': v2, 'c32-7m': v2, 'c32': sp.Tables(shift, tau, sp.BELIEF_C32)}
        ours = {}
        for policy in ('D', 'A'):
            for e in weights:
                true = {'v2': v2, 'c32-7m': v2, 'c32': sp.Tables(shift, tau, e)}
                ours[(policy, e)] = s.finals(rng, policy, p32, p7, true, belief)[0]
        hypo = {}
        for e in (0, 2, 4, 6, 8, 10):
            t = v2 if e == 0 else sp.Tables(shift, tau, e)
            pub, priv = t.sample(rng, (sp.REPS, 10))
            top2 = np.argpartition(-(pub + rng.random(pub.shape) * 0.5), 1, axis=1)[:, :2]
            hypo[e] = (np.take_along_axis(priv, top2, axis=1).max(axis=1),
                       round(float(t.w @ (t.pub @ np.arange(c2.N_PUBLIC + 1))), 2))
        for halve in (False, True):
            ge_mean, ge_var, n_v2, weaker = field_counts(v2, lead, pairs, rng, halve)
            table = rank_table(ge_mean, ge_var)
            case = {'tau': tau, 'submission_counts': 'halved' if halve else 'as completed runs',
                    'v2_class_teams': n_v2, 'weaker_teams_left_out': weaker,
                    'p_finish_one_upload': {k: wall[k]['p_finish_one_upload'] for k in ('c32', 'c32-7m')},
                    'leader_bench_effect_per_54': round(lead_effect, 2),
                    'v2_private_mean_of_62': round(v2.hosted_private_mean, 2),
                    'expected_teams_at_or_above_private_k': {str(k): round(float(ge_mean[k]), 1) for k in range(10, 23)},
                    'ours': {}, 'what_it_takes': {}}
            for policy, label in (('D', 'c32 every slot'), ('A', 'c32-7m every slot')):
                rows = [(w, summarise(ours[(policy, e)], table)) for e, w in weights.items()]
                case['ours'][label] = {name: {k: round(sum(w * r[name][k] for w, r in rows), 4) for k in ('mid', 'ties_lost')}
                                       for name in RANKS}
            for e, (final, pub_mean) in hypo.items():
                case['what_it_takes'][f'E+{e} per 54 (hosted public mean {pub_mean}/58)'] = {
                    name: v['mid'] for name, v in summarise(final, table).items()}
            key = f"tau {tau} | counts {case['submission_counts']}"
            out['cases'][key] = case
            print(key, '| v2-class teams', n_v2, '| weaker left out', weaker, '| leader effect', case['leader_bench_effect_per_54'])
            print('  teams expected at >= k private:', case['expected_teams_at_or_above_private_k'])
            for label, r in case['ours'].items():
                print(f'  us, {label}:', {n: v['mid'] for n, v in r.items()})
            for label, r in case['what_it_takes'].items():
                print(f'  {label}:', r)
    (HERE / 'field_1109.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
