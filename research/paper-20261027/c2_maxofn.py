"""C2: is the public top (0.22-0.24) what max-of-N draws of v2-class bundles produce? (27 Oct, Claude)

Inputs (no task content):
- Public score = k/58 truncated to 2 decimals (research/r21-reset-20261026/EXTERNAL_2026-10-26.md §1).
- Single hosted draws of the exact v2 artifact: ours 0.18 (57671612, 27 Oct) = 11/58; icfoer 0.15 = 9/58; cosmorin
  <= 0.13 twice = <= 8/58 (EXTERNAL §0 item 2, §2.3).
- Leaderboard 26 Oct: 4 teams at 14/58, 44 at 13/58, 198 at 12/58, none above 14 (EXTERNAL §1). Entry counts:
  0.24 teams 17, 7, 17, 19; 0.22 teams "typically 9 to 26"; Igor Zharov 0.22 from 23.
- Task heterogeneity shape: our 54 per-task v2 rates (c1_power.json), shifted on the logit scale to the hosted mean;
  4 extra tasks at the shifted mean make 58. Sensitivity: homogeneous tasks (binomial), and a run-level logit shift
  with SD tau (hosted day-to-day conditions; shared by the public and private halves of one run).
- Added 4 Nov: the 29 Oct leader (Yurnero, 0.29 = 17/58 after 18 entries; research/leaderboard-20261030/FINDINGS_2026-10-30.md
  section 1): P(best of 18 v2-class draws >= 17/58) per model. First computed 31 Oct from these functions; now in the JSON.

Run: python -I research/paper-20261027/c2_maxofn.py   (from the workspace root) -> c2_maxofn.json
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
N_PUBLIC, N_PRIVATE = 58, 62
DRAWS = {'ours 57671612': ('eq', 11), 'icfoer': ('eq', 9), 'cosmorin 10-21': ('le', 8), 'cosmorin 10-22': ('le', 8)}
BOARD = {14: 4, 13: 44, 12: 198}  # teams whose best public score is exactly k/58
TAU_GRID = (0.0, 0.25, 0.5)


def logistic(x):
    return 1 / (1 + math.exp(-x))


def logit(p):
    return math.log(p / (1 - p))


def poisson_binomial(ps):
    dist = [1.0]
    for p in ps:
        new = [0.0] * (len(dist) + 1)
        for k, v in enumerate(dist):
            new[k] += v * (1 - p)
            new[k + 1] += v * p
        dist = new
    return dist


def task_ps(base, shift, n_tasks, homogeneous):
    ps = [logistic(logit(p) + shift) for p in base]
    mean = sum(ps) / len(ps)
    if homogeneous:
        return [mean] * n_tasks
    return ps + [mean] * (n_tasks - len(ps))


def draw_dist(base, shift, tau, n_tasks, homogeneous):
    """Distribution of k for one hosted run, mixing over a run-level logit shift ~ N(0, tau^2)."""
    if tau == 0:
        return poisson_binomial(task_ps(base, shift, n_tasks, homogeneous))
    nodes = [i / 4 for i in range(-12, 13)]  # z from -3 to 3
    w = [math.exp(-z * z / 2) for z in nodes]
    total = sum(w)
    out = [0.0] * (n_tasks + 1)
    for z, wz in zip(nodes, w):
        for k, v in enumerate(poisson_binomial(task_ps(base, shift + tau * z, n_tasks, homogeneous))):
            out[k] += v * wz / total
    return out


def loglik(dist):
    ll = 0.0
    for kind, k in DRAWS.values():
        ll += math.log(dist[k] if kind == 'eq' else sum(dist[:k + 1]))
    return ll


def fit_shift(base, tau, homogeneous):
    best = None
    for i in range(-300, 101):
        s = i / 100
        ll = loglik(draw_dist(base, s, tau, N_PUBLIC, homogeneous))
        if best is None or ll > best[1]:
            best = (s, ll)
    return best


def cdf(dist):
    out, acc = [], 0.0
    for v in dist:
        acc += v
        out.append(acc)
    return out


def best_of(dist, n):
    """P(best of n independent draws >= k) for every k."""
    c = cdf(dist)
    return [1 - (c[k - 1] if k else 0.0) ** n for k in range(len(dist))]


def main():
    base = [v['p'] for v in json.loads((HERE / 'c1_power.json').read_text())['per_task'].values()]
    out = {'draws_of_exact_v2': {k: f"{'' if kind == 'eq' else '<='}{v}/58" for k, (kind, v) in DRAWS.items()},
           'board_26_oct': {f'{k}/58': n for k, n in BOARD.items()}, 'models': []}
    for homogeneous in (False, True):
        for tau in TAU_GRID:
            shift, ll = fit_shift(base, tau, homogeneous)
            d = draw_dist(base, shift, tau, N_PUBLIC, homogeneous)
            mean = sum(k * v for k, v in enumerate(d))
            sdv = math.sqrt(sum((k - mean) ** 2 * v for k, v in enumerate(d)))
            # 95% profile-likelihood interval for the mean (shifts whose log-likelihood is within 1.92 of the best)
            inside = [sum(task_ps(base, i / 100, N_PUBLIC, homogeneous)) for i in range(-300, 101)
                      if loglik(draw_dist(base, i / 100, tau, N_PUBLIC, homogeneous)) >= ll - 1.92]
            m = {'tasks': 'homogeneous' if homogeneous else 'our heterogeneity', 'tau': tau, 'logit_shift': shift,
                 'loglik': round(ll, 3), 'mean_solves_of_58': round(mean, 2), 'mean_score': round(mean / 58, 3),
                 'mean_95pct_interval': [round(min(inside), 2), round(max(inside), 2)],
                 'sd_solves': round(sdv, 2), 'p_single_draw_ge': {f'{k}/58': round(1 - sum(d[:k]), 4) for k in (11, 12, 13, 14, 15)},
                 'best_of_n': {}}
            for n in (1, 2, 7, 12, 17, 19, 23, 30):
                b = best_of(d, n)
                m['best_of_n'][n] = {'expected_best': round(sum(b[1:]), 2),
                                     **{f'P(best>={k})': round(b[k], 3) for k in (12, 13, 14, 15)}}
            # Board check: if every team at >= 12/58 made n entries of a v2-class bundle, how many of the 246 teams
            # at >= 12 would be expected at >= 13, >= 14 and >= 15?
            at12 = sum(BOARD.values())
            m['board_check'] = {}
            for n in (7, 12, 17, 23):
                b = best_of(d, n)
                m['board_check'][n] = {f'expected teams >= {k}': round(at12 * b[k] / b[12], 1) for k in (13, 14, 15)}
            m['leader_029_p_best_of_18_ge_17'] = round(best_of(d, 18)[17], 5)
            # Private: a team picks 2 runs of the same bundle; private = better of 2 fresh draws on 62 tasks.
            dp = draw_dist(base, shift, tau, N_PRIVATE, homogeneous)
            b2 = best_of(dp, 2)
            m['private_better_of_2'] = {'expected_solves_of_62': round(sum(b2[1:]), 2),
                                        'expected_score': round(sum(b2[1:]) / 62, 3)}
            out['models'].append(m)
            print(m['tasks'], tau, 'mean', m['mean_solves_of_58'], 'sd', m['sd_solves'], 'll', m['loglik'],
                  'best23', m['best_of_n'][23]['expected_best'], 'P(b17>=14)', m['best_of_n'][17]['P(best>=14)'],
                  'board n=17', m['board_check'][17], 'private', m['private_better_of_2'])
    (HERE / 'c2_maxofn.json').write_text(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
