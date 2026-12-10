"""Reproduce the paper's statistical models from summary data (Gemma 4 Developer Agent paper track, 2026).

Paper: "Small effects under a hard wall: what controlled ablations of a Gemma 4 coding agent can and cannot detect".
Standard library only. Reads data.json next to this file and writes paper_models_out.json:

  python paper_models.py

data.json holds metadata only: for each of the 54 development tasks, how often the baseline agent (v2) solved it, and
for each paired run the task set and the net (variant solves minus v2 solves on the same tasks). Task ids are masked as
T01..T54, numbered by v2's success rate (T01 highest), as in Figure 1. No task content, patches, prompts or traces.

1. Noise and power (paper section 4).
   Each task i has a v2 success probability p_i: its solve rate shrunk toward the mean by a beta prior fitted by the
   method of moments. The two arms of a paired run are independent given p_i. A variant with true effect E tasks per
   54 has q_i = logistic(logit(p_i) + d), with d chosen so that sum(q_i - p_i) = E over the 54 tasks. The net of m
   paired runs is computed exactly by convolution. Outputs: the null SD and the 5% / 10% thresholds by panel and
   number of pairs, power at E = 1..4, the pairs needed for 80% power at a 5% false-positive rate, the confirmation
   rule's error rates, and checks against identical-arm pairs and v2's own run-to-run spread.
2. Variants pooled against v2 (section 7): for each variant, the pooled net over its paired runs and P(net >= observed)
   under the null (both arms at v2's p_i, each run convolved over its own task set). The 32-call variant's six runs are
   pooled the same way.
3. The leaderboard as max-of-N (section 5).
   Hosted public score = k/58. The p_i are shifted on the logit scale to fit four hosted draws of the exact v2 bundle,
   with 4 extra tasks at the shifted mean to make 58. Sensitivity runs use homogeneous tasks and a run-level logit shift
   with SD tau. Outputs: the expected best of n draws, a board check against the 26 Oct leaderboard, the chance that
   the best of 18 v2-class draws reaches the 0.29 leader's 17/58, and the private score of the better of 2 picks.
"""
import json
import math
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent if '__file__' in globals() else Path.cwd()
N_PUBLIC, N_PRIVATE = 58, 62
# Hosted single draws of the exact v2 bundle (public score k/58): ours 0.18 = 11/58; another account's 0.15 = 9/58;
# a third account's two runs at <= 0.13 = <= 8/58.
DRAWS = {'ours': ('eq', 11), 'account B': ('eq', 9), 'account C run 1': ('le', 8), 'account C run 2': ('le', 8)}
BOARD = {14: 4, 13: 44, 12: 198}  # 26 Oct leaderboard: teams whose best public score is exactly k/58
TAU_GRID = (0.0, 0.25, 0.5)


# ---------- 1. Noise and power ----------

def eb_rates(t):
    """Posterior means under a beta prior fitted to the raw rates by the method of moments."""
    raw = [s / n for s, n in t.values() if n]
    m, v = statistics.mean(raw), statistics.pvariance(raw)
    mean_n = statistics.mean(n for _, n in t.values() if n)
    v_true = max(v - m * (1 - m) / mean_n, 1e-4)  # remove binomial sampling variance
    k = max(m * (1 - m) / v_true - 1, 0.5)  # prior strength a + b
    return {task: (s + k * m) / (n + k) for task, (s, n) in t.items()}, {'prior_mean': m, 'prior_strength': k}


def logistic(x):
    return 1 / (1 + math.exp(-x))


def logit(p):
    return math.log(p / (1 - p))


def shifted(p, d):
    return {k: logistic(logit(v) + d) for k, v in p.items()}


def solve_shift(p, effect):
    lo, hi = -5.0, 5.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if sum(shifted(p, mid).values()) - sum(p.values()) < effect:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def conv(a, b):
    out = {}
    for x, px in a.items():
        for y, py in b.items():
            out[x + y] = out.get(x + y, 0.0) + px * py
    return {k: v for k, v in out.items() if v > 1e-15}


def net_dist(p, q, tasks, pairs):
    one = {0: 1.0}
    for k in tasks:
        up, down = q[k] * (1 - p[k]), p[k] * (1 - q[k])
        one = conv(one, {1: up, -1: down, 0: 1 - up - down})
    dist = one
    for _ in range(pairs - 1):
        dist = conv(dist, one)
    return dist


def tail(dist, threshold):
    return sum(v for x, v in dist.items() if x >= threshold)


def sd(dist):
    mu = sum(x * v for x, v in dist.items())
    return math.sqrt(sum((x - mu) ** 2 * v for x, v in dist.items()))


def pooled(p, runs):
    net, null = 0, {0: 1.0}
    for r in runs:
        tasks = [k for k in r['tasks'] if k in p]
        net += r['net']
        null = conv(null, net_dist(p, p, tasks, 1))
    return {'runs': [{'run': r['run'], 'tasks': len(r['tasks']), 'net': r['net']} for r in runs], 'pooled_net': net,
            'null_sd': round(sd(null), 2), 'p_null_net_ge_obs': round(tail(null, net), 3),
            'p_null_net_le_obs': round(sum(x for k, x in null.items() if k <= net), 3)}


def power_model(data):
    t = {e['id']: (e['solved'], e['n']) for e in data['tasks']}
    full54 = sorted(t)
    swing20 = sorted(e['id'] for e in data['tasks'] if e['swing20'])
    p, prior = eb_rates(t)
    out = {'episodes': sum(n for _, n in t.values()), 'tasks': len(t), 'prior': prior,
           'per_task': {k: {'solved': s, 'n': n, 'p': round(p[k], 3)} for k, (s, n) in sorted(t.items())},
           'expected_v2_solves_full54': round(sum(p.values()), 2),
           'expected_v2_solves_swing20': round(sum(p[k] for k in swing20), 2)}

    pairs = []
    for e in data['identical_arm_pairs']:
        entry = {'run': e['run'], 'arm': e['arm'], 'tasks': len(e['tasks']), 'net_rep_minus_orig': e['net_rep_minus_orig']}
        if e['arm_is_v2']:
            d = net_dist(p, p, e['tasks'], 1)
            entry.update(model_sd=round(sd(d), 2), model_p_abs_ge_obs=round(
                sum(v for x, v in d.items() if abs(x) >= abs(e['net_rep_minus_orig'])), 3))
        pairs.append(entry)
    out['identical_arm_pairs'] = pairs

    counts = data['v2_full54_counts']
    vals = [c['solved'] for c in counts]
    out['v2_full54_counts'] = {'runs': counts, 'mean': round(statistics.mean(vals), 2), 'sd': round(statistics.stdev(vals), 2),
                               'model_single_arm_sd': round(math.sqrt(sum(v * (1 - v) for v in p.values())), 2)}

    effects = [1, 2, 3, 4]
    shifts = {e: solve_shift(p, e) for e in effects}
    table = []
    for panel_name, tasks in (('swing20', swing20), ('full54', full54)):
        for m in (1, 2, 3, 4, 6, 8, 12, 16):
            null = net_dist(p, p, tasks, m)
            t05 = min(x for x in range(0, 60) if tail(null, x) <= 0.05)
            t10 = min(x for x in range(0, 60) if tail(null, x) <= 0.10)
            row = {'panel': panel_name, 'pairs': m, 'null_sd': round(sd(null), 2),
                   'threshold_fpr05': t05, 'threshold_fpr10': t10}
            for e in effects:
                alt = net_dist(p, shifted(p, shifts[e]), tasks, m)
                row[f'E+{e}'] = {'mean_net': round(sum(x * v for x, v in alt.items()), 2),
                                 'power_fpr05': round(tail(alt, t05), 3), 'power_fpr10': round(tail(alt, t10), 3)}
            table.append(row)
    out['power'] = table

    q2 = shifted(p, shifts[2])
    conf_null, conf_alt = net_dist(p, p, full54, 2), net_dist(p, q2, full54, 2)
    s_null, s_alt = net_dist(p, p, swing20, 1), net_dist(p, q2, swing20, 1)
    out['our_rules'] = {
        'confirm (full54 x2): CONFIRMED at pooled >= +3': {
            'false_positive_if_no_effect': round(tail(conf_null, 3), 3), 'power_if_E+2': round(tail(conf_alt, 3), 3),
            'parked_if_E+2 (pooled <= -3)': round(sum(v for x, v in conf_alt.items() if x <= -3), 3)},
        'swing20 screen x1: ADVANCE needs net >= +2': {
            'false_positive_if_no_effect': round(tail(s_null, 2), 3), 'power_if_E+2': round(tail(s_alt, 2), 3)},
    }
    out['variants_vs_v2'] = {b: pooled(p, runs) for b, runs in sorted(data['variants_vs_v2'].items())}
    # The 32-call pooling was run later from the published per-task rates, which are rounded to 3 decimals.
    out['c32_all_paired_runs'] = pooled({k: round(v, 3) for k, v in p.items()}, data['c32_all_paired_runs'])

    need = {}
    one_null = net_dist(p, p, full54, 1)
    for e in effects:
        one_alt = net_dist(p, shifted(p, shifts[e]), full54, 1)
        null, alt = one_null, one_alt
        for m in range(1, 81):
            t05 = min(x for x in range(0, 400) if tail(null, x) <= 0.05)
            if tail(alt, t05) >= 0.8:
                need[f'E+{e}'] = m
                break
            null, alt = conv(null, one_null), conv(alt, one_alt)
        else:
            need[f'E+{e}'] = '>80'
    out['full54_pairs_for_80pct_power_at_5pct_fpr'] = need
    return out, [round(p[k], 3) for k in sorted(p)]


# ---------- 3. The leaderboard as max-of-N ----------

def poisson_binomial(ps):
    dist = [1.0]
    for q in ps:
        new = [0.0] * (len(dist) + 1)
        for k, v in enumerate(dist):
            new[k] += v * (1 - q)
            new[k + 1] += v * q
        dist = new
    return dist


def task_ps(base, shift, n_tasks, homogeneous):
    ps = [logistic(logit(q) + shift) for q in base]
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


def maxofn_model(base):
    out = {'draws_of_exact_v2': {k: f"{'' if kind == 'eq' else '<='}{v}/58" for k, (kind, v) in DRAWS.items()},
           'board_26_oct': {f'{k}/58': n for k, n in BOARD.items()}, 'models': []}
    for homogeneous in (False, True):
        for tau in TAU_GRID:
            shift, ll = fit_shift(base, tau, homogeneous)
            d = draw_dist(base, shift, tau, N_PUBLIC, homogeneous)
            mean = sum(k * v for k, v in enumerate(d))
            sdv = math.sqrt(sum((k - mean) ** 2 * v for k, v in enumerate(d)))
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
            at12 = sum(BOARD.values())
            m['board_check'] = {}
            for n in (7, 12, 17, 23):
                b = best_of(d, n)
                m['board_check'][n] = {f'expected teams >= {k}': round(at12 * b[k] / b[12], 1) for k in (13, 14, 15)}
            m['leader_029_p_best_of_18_ge_17'] = round(best_of(d, 18)[17], 5)
            dp = draw_dist(base, shift, tau, N_PRIVATE, homogeneous)
            b2 = best_of(dp, 2)
            m['private_better_of_2'] = {'expected_solves_of_62': round(sum(b2[1:]), 2),
                                        'expected_score': round(sum(b2[1:]) / 62, 3)}
            out['models'].append(m)
    return out


def main(data=None, out_dir=HERE):
    if data is None:
        data = json.loads((HERE / 'data.json').read_text(encoding='utf-8'))
    power, base = power_model(data)
    out = {'power_model': power, 'maxofn_model': maxofn_model(base)}
    (Path(out_dir) / 'paper_models_out.json').write_text(json.dumps(out, indent=2), encoding='utf-8')
    print('expected v2 solves per 54:', power['expected_v2_solves_full54'])
    print('full54 pairs for 80% power at 5% FPR:', power['full54_pairs_for_80pct_power_at_5pct_fpr'])
    print('confirmation rule:', json.dumps(power['our_rules']))
    c = power['c32_all_paired_runs']
    print(f"32 calls vs v2: pooled {c['pooled_net']:+d} over {len(c['runs'])} runs, null SD {c['null_sd']}, "
          f"P(>= observed | no effect) {c['p_null_net_ge_obs']}")
    for m in out['maxofn_model']['models']:
        print(f"max-of-N, {m['tasks']}, tau {m['tau']}: mean {m['mean_solves_of_58']}/58, best of 23 "
              f"{m['best_of_n'][23]['expected_best']}, P(best of 18 >= 17/58) {m['leader_029_p_best_of_18_ge_17']}")


# data.json, inline so the notebook needs no attached dataset.
DATA_JSON = r'''{
 "note": "Metadata only, from the paper \"Small effects under a hard wall\". Task ids are masked as T01..T54 in order of v2's shrunk success rate (T01 highest). solved/n: v2 solves and episodes per task over all our runs. swing20: the 20-task screening panel. Paired runs list their task sets and the net (variant solves minus v2 solves on those tasks).",
 "tasks": [
  {
   "id": "T01",
   "solved": 17,
   "n": 17,
   "swing20": true
  },
  {
   "id": "T02",
   "solved": 11,
   "n": 11,
   "swing20": true
  },
  {
   "id": "T03",
   "solved": 11,
   "n": 11,
   "swing20": true
  },
  {
   "id": "T04",
   "solved": 11,
   "n": 11,
   "swing20": true
  },
  {
   "id": "T05",
   "solved": 16,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T06",
   "solved": 15,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T07",
   "solved": 13,
   "n": 17,
   "swing20": true
  },
  {
   "id": "T08",
   "solved": 13,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T09",
   "solved": 12,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T10",
   "solved": 10,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T11",
   "solved": 10,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T12",
   "solved": 9,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T13",
   "solved": 8,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T14",
   "solved": 8,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T15",
   "solved": 4,
   "n": 10,
   "swing20": false
  },
  {
   "id": "T16",
   "solved": 7,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T17",
   "solved": 6,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T18",
   "solved": 5,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T19",
   "solved": 4,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T20",
   "solved": 2,
   "n": 19,
   "swing20": true
  },
  {
   "id": "T21",
   "solved": 1,
   "n": 15,
   "swing20": false
  },
  {
   "id": "T22",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T23",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T24",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T25",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T26",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T27",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T28",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T29",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T30",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T31",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T32",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T33",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T34",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T35",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T36",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T37",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T38",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T39",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T40",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T41",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T42",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T43",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T44",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T45",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T46",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T47",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T48",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T49",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T50",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T51",
   "solved": 0,
   "n": 9,
   "swing20": false
  },
  {
   "id": "T52",
   "solved": 0,
   "n": 15,
   "swing20": false
  },
  {
   "id": "T53",
   "solved": 0,
   "n": 15,
   "swing20": false
  },
  {
   "id": "T54",
   "solved": 0,
   "n": 19,
   "swing20": true
  }
 ],
 "identical_arm_pairs": [
  {
   "run": "notes_think",
   "arm": "ext-budgetaware-v2",
   "arm_is_v2": true,
   "tasks": [
    "T01",
    "T05",
    "T06",
    "T07",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T21",
    "T52",
    "T53",
    "T54"
   ],
   "net_rep_minus_orig": -3
  },
  {
   "run": "twophase",
   "arm": "v2-2phase",
   "arm_is_v2": false,
   "tasks": [
    "T01",
    "T05",
    "T06",
    "T07",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T21",
    "T52",
    "T53",
    "T54"
   ],
   "net_rep_minus_orig": 0
  },
  {
   "run": "twophase",
   "arm": "ext-budgetaware-v2",
   "arm_is_v2": true,
   "tasks": [
    "T01",
    "T05",
    "T06",
    "T07",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T21",
    "T52",
    "T53",
    "T54"
   ],
   "net_rep_minus_orig": -1
  },
  {
   "run": "v2act_screen",
   "arm": "v2-act",
   "arm_is_v2": false,
   "tasks": [
    "T01",
    "T05",
    "T06",
    "T07",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T21",
    "T52",
    "T53",
    "T54"
   ],
   "net_rep_minus_orig": 1
  },
  {
   "run": "v2act_screen",
   "arm": "ext-budgetaware-v2",
   "arm_is_v2": true,
   "tasks": [
    "T01",
    "T05",
    "T06",
    "T07",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T21",
    "T52",
    "T53",
    "T54"
   ],
   "net_rep_minus_orig": -2
  }
 ],
 "v2_full54_counts": [
  {
   "run": "c32_r1",
   "hw": "Vertex A100-40 conc2",
   "time_scale": 0.61,
   "solved": 13
  },
  {
   "run": "c32_r2",
   "hw": "Vertex A100-40 conc2",
   "time_scale": 0.61,
   "solved": 10
  },
  {
   "run": "c32_r3",
   "hw": "Kaggle 4xL4 conc2",
   "time_scale": 0.85,
   "solved": 10
  },
  {
   "run": "v2fast6",
   "hw": "Colab A100-40 conc2",
   "time_scale": 0.61,
   "solved": 12
  },
  {
   "run": "v2act_r1",
   "hw": "Colab A100-80 conc2",
   "time_scale": 0.549,
   "solved": 11
  },
  {
   "run": "v2act_r2",
   "hw": "Vertex A100-40 conc2",
   "time_scale": 0.61,
   "solved": 14
  },
  {
   "run": "cproof",
   "hw": "Vertex A100-40 conc3",
   "time_scale": 0.702,
   "solved": 14
  },
  {
   "run": "locator",
   "hw": "Vertex A100-40 conc3",
   "time_scale": 0.702,
   "solved": 14
  },
  {
   "run": "temp_r1",
   "hw": "Vertex A100-40 conc3",
   "time_scale": 0.702,
   "solved": 12
  }
 ],
 "variants_vs_v2": {
  "v2-c32": [
   {
    "run": "c32_r1",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": -3
   },
   {
    "run": "c32_r2",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": 8
   },
   {
    "run": "c32_r3",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": 3
   },
   {
    "run": "c32_r4",
    "tasks": [
     "T05",
     "T06",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T54"
    ],
    "net": 3
   }
  ],
  "v2-c32-lean": [
   {
    "run": "lean_r1",
    "tasks": [
     "T05",
     "T06",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T54"
    ],
    "net": 1
   }
  ],
  "v2-fast6": [
   {
    "run": "v2fast6",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": -5
   }
  ],
  "v2-notes": [
   {
    "run": "notes_think",
    "tasks": [
     "T01",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T52",
     "T53",
     "T54"
    ],
    "net": -4
   }
  ],
  "v2-think2048": [
   {
    "run": "notes_think",
    "tasks": [
     "T01",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T52",
     "T53",
     "T54"
    ],
    "net": -2
   }
  ],
  "v2-act": [
   {
    "run": "v2act_r1",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": -2
   },
   {
    "run": "v2act_r2",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": -3
   },
   {
    "run": "v2act_screen",
    "tasks": [
     "T01",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T52",
     "T53",
     "T54"
    ],
    "net": -1
   }
  ],
  "v2-2phase": [
   {
    "run": "twophase",
    "tasks": [
     "T01",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T52",
     "T53",
     "T54"
    ],
    "net": -6
   }
  ],
  "v2-cproof": [
   {
    "run": "cproof",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": -1
   }
  ],
  "v2-cproof32": [
   {
    "run": "cproof",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": -5
   }
  ],
  "v2-locator": [
   {
    "run": "locator",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": -2
   }
  ],
  "v2-skillprobe": [
   {
    "run": "locator",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": -6
   }
  ],
  "v2-t10": [
   {
    "run": "temp_r1",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": 0
   }
  ],
  "v2-t04": [
   {
    "run": "temp_r1",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T15",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T21",
     "T22",
     "T23",
     "T24",
     "T25",
     "T26",
     "T27",
     "T28",
     "T29",
     "T30",
     "T31",
     "T32",
     "T33",
     "T34",
     "T35",
     "T36",
     "T37",
     "T38",
     "T39",
     "T40",
     "T41",
     "T42",
     "T43",
     "T44",
     "T45",
     "T46",
     "T47",
     "T48",
     "T49",
     "T50",
     "T51",
     "T52",
     "T53",
     "T54"
    ],
    "net": -3
   }
  ],
  "v2-c32-7m": [
   {
    "run": "c32_7m_screen",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T54"
    ],
    "net": 0
   }
  ],
  "v2-k1024": [
   {
    "run": "optA",
    "tasks": [
     "T01",
     "T02",
     "T03",
     "T04",
     "T05",
     "T06",
     "T07",
     "T08",
     "T09",
     "T10",
     "T11",
     "T12",
     "T13",
     "T14",
     "T16",
     "T17",
     "T18",
     "T19",
     "T20",
     "T54"
    ],
    "net": -1
   }
  ]
 },
 "c32_all_paired_runs": [
  {
   "run": "c32_r1",
   "tasks": [
    "T01",
    "T02",
    "T03",
    "T04",
    "T05",
    "T06",
    "T07",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T15",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T21",
    "T22",
    "T23",
    "T24",
    "T25",
    "T26",
    "T27",
    "T28",
    "T29",
    "T30",
    "T31",
    "T32",
    "T33",
    "T34",
    "T35",
    "T36",
    "T37",
    "T38",
    "T39",
    "T40",
    "T41",
    "T42",
    "T43",
    "T44",
    "T45",
    "T46",
    "T47",
    "T48",
    "T49",
    "T50",
    "T51",
    "T52",
    "T53",
    "T54"
   ],
   "net": -3
  },
  {
   "run": "c32_r2",
   "tasks": [
    "T01",
    "T02",
    "T03",
    "T04",
    "T05",
    "T06",
    "T07",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T15",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T21",
    "T22",
    "T23",
    "T24",
    "T25",
    "T26",
    "T27",
    "T28",
    "T29",
    "T30",
    "T31",
    "T32",
    "T33",
    "T34",
    "T35",
    "T36",
    "T37",
    "T38",
    "T39",
    "T40",
    "T41",
    "T42",
    "T43",
    "T44",
    "T45",
    "T46",
    "T47",
    "T48",
    "T49",
    "T50",
    "T51",
    "T52",
    "T53",
    "T54"
   ],
   "net": 8
  },
  {
   "run": "c32_r3",
   "tasks": [
    "T01",
    "T02",
    "T03",
    "T04",
    "T05",
    "T06",
    "T07",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T15",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T21",
    "T22",
    "T23",
    "T24",
    "T25",
    "T26",
    "T27",
    "T28",
    "T29",
    "T30",
    "T31",
    "T32",
    "T33",
    "T34",
    "T35",
    "T36",
    "T37",
    "T38",
    "T39",
    "T40",
    "T41",
    "T42",
    "T43",
    "T44",
    "T45",
    "T46",
    "T47",
    "T48",
    "T49",
    "T50",
    "T51",
    "T52",
    "T53",
    "T54"
   ],
   "net": 3
  },
  {
   "run": "c32_r4",
   "tasks": [
    "T05",
    "T06",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T15",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T54"
   ],
   "net": 3
  },
  {
   "run": "F2 out-v1",
   "tasks": [
    "T01",
    "T02",
    "T03",
    "T04",
    "T05",
    "T06",
    "T07",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T15",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T21",
    "T22",
    "T23",
    "T24",
    "T25",
    "T26",
    "T27",
    "T28",
    "T29",
    "T30",
    "T31",
    "T32",
    "T33",
    "T34",
    "T35",
    "T36",
    "T37",
    "T38",
    "T39",
    "T40",
    "T41",
    "T42",
    "T43",
    "T44",
    "T45",
    "T46",
    "T47",
    "T48",
    "T49",
    "T50",
    "T51",
    "T52",
    "T53",
    "T54"
   ],
   "net": 1
  },
  {
   "run": "F2 out-v2",
   "tasks": [
    "T01",
    "T02",
    "T03",
    "T04",
    "T05",
    "T06",
    "T07",
    "T08",
    "T09",
    "T10",
    "T11",
    "T12",
    "T13",
    "T14",
    "T15",
    "T16",
    "T17",
    "T18",
    "T19",
    "T20",
    "T21",
    "T22",
    "T23",
    "T24",
    "T25",
    "T26",
    "T27",
    "T28",
    "T29",
    "T30",
    "T31",
    "T32",
    "T33",
    "T34",
    "T35",
    "T36",
    "T37",
    "T38",
    "T39",
    "T40",
    "T41",
    "T42",
    "T43",
    "T44",
    "T45",
    "T46",
    "T47",
    "T48",
    "T49",
    "T50",
    "T51",
    "T52",
    "T53",
    "T54"
   ],
   "net": 4
  }
 ]
}'''

if __name__ == '__main__':
    main(json.loads(DATA_JSON), Path.cwd())
