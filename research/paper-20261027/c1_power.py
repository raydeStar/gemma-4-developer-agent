"""C1: noise floor and detection power for paired v2-vs-candidate runs (27 Oct, Claude). Metadata only.

Model: each task i has a v2 success probability p_i, estimated from every v2 episode in our traces (all hardware,
pooled; empirical-Bayes beta shrinkage). Arms and tasks are independent given p_i. A candidate with true effect E
tasks per 54 has q_i = logistic(logit(p_i) + d), d chosen so sum(q_i - p_i) over full54 = E. The pooled net over m
paired runs is computed exactly by convolution (no simulation).

Checks the model against what we observed: identical-arm pairs (v2 vs a byte-identical v2 copy, run concurrently) and
the spread of v2's own full54 counts across runs.

Run: python -I research/paper-20261027/c1_power.py   (from the workspace root) -> c1_power.json
"""
import json
import math
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import runs as R  # noqa: E402

FULL54 = sorted(json.loads((R.ROOT / 'eval/dev-loop/20261030-friday/confirm-full54-c327m-vs-v2/dataset/queue.json')
                           .read_text())['configs']['full54']['tasks'])
sys.path.insert(0, str(R.ROOT / 'eval/dev-loop/20261026-c32-7m'))
import readout  # noqa: E402

SWING20, STABLE = list(readout.PANEL), list(readout.STABLE)  # the 26-27 Oct screen panel
V2_ARMS = (R.V2, R.V2 + '-rep')


def tallies(all_runs):
    t = {k: [0, 0] for k in FULL54}
    for r in all_runs.values():
        for e in r['rows']:
            if e['bundle'] in V2_ARMS and not e.get('infra') and e['task'] in t:
                t[e['task']][0] += R.solved(e)
                t[e['task']][1] += 1
    return t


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


def shifted(p, d):
    return {k: logistic(math.log(v / (1 - v)) + d) for k, v in p.items()}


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


def main():
    all_runs = R.runs()
    t = tallies(all_runs)
    p, prior = eb_rates(t)
    out = {'episodes': sum(n for _, n in t.values()), 'tasks': len(t), 'prior': prior,
           'per_task': {k: {'solved': s, 'n': n, 'p': round(p[k], 3)} for k, (s, n) in sorted(t.items())},
           'expected_v2_solves_full54': round(sum(p.values()), 2),
           'expected_v2_solves_swing20': round(sum(p[k] for k in SWING20), 2)}

    # Model check 1: identical-arm pairs observed on the same tasks in the same run.
    pairs = []
    for name, r in all_runs.items():
        rows = {(e['bundle'], e['task']): e for e in r['rows'] if not e.get('infra')}
        for b in r['bundles']:
            if b.endswith('-rep') and b[:-4] in r['bundles']:
                tasks = sorted(k for (bb, k) in rows if bb == b and (b[:-4], k) in rows)
                net = sum(R.solved(rows[(b, k)]) - R.solved(rows[(b[:-4], k)]) for k in tasks)
                entry = {'run': name, 'arm': b[:-4], 'tasks': len(tasks), 'net_rep_minus_orig': net}
                if b[:-4] == R.V2:
                    d = net_dist(p, p, tasks, 1)
                    entry.update(model_sd=round(sd(d), 2), model_p_abs_ge_obs=round(
                        sum(v for x, v in d.items() if abs(x) >= abs(net)), 3))
                pairs.append(entry)
    out['identical_arm_pairs'] = pairs

    # Model check 2: spread of v2's own full54 counts across runs vs the model's single-arm SD.
    counts = []
    for name, r in all_runs.items():
        rows = [e for e in r['rows'] if e['bundle'] == R.V2 and not e.get('infra') and e['task'] in FULL54]
        if len(rows) == 54:
            counts.append({'run': name, 'hw': r['hw'], 'time_scale': r['time_scale'], 'solved': sum(map(R.solved, rows))})
    vals = [c['solved'] for c in counts]
    out['v2_full54_counts'] = {'runs': counts, 'mean': round(statistics.mean(vals), 2),
                               'sd': round(statistics.stdev(vals), 2),
                               'model_single_arm_sd': round(math.sqrt(sum(v * (1 - v) for v in p.values())), 2)}

    # Power: panels x pairs x effects. Effects are per 54 tasks; swing20 sees only its share of the shift.
    effects = [1, 2, 3, 4]
    shifts = {e: solve_shift(p, e) for e in effects}
    table = []
    for panel_name, tasks in (('swing20', SWING20), ('full54', FULL54)):
        for m in (1, 2, 3, 4, 6, 8, 12, 16):
            null = net_dist(p, p, tasks, m)
            t05 = min(x for x in range(0, 60) if tail(null, x) <= 0.05)
            t10 = min(x for x in range(0, 60) if tail(null, x) <= 0.10)
            row = {'panel': panel_name, 'pairs': m, 'null_sd': round(sd(null), 2),
                   'threshold_fpr05': t05, 'threshold_fpr10': t10}
            for e in effects:
                q = shifted(p, shifts[e])
                alt = net_dist(p, q, tasks, m)
                row[f'E+{e}'] = {'mean_net': round(sum(x * v for x, v in alt.items()), 2),
                                 'power_fpr05': round(tail(alt, t05), 3), 'power_fpr10': round(tail(alt, t10), 3)}
            table.append(row)
            print(panel_name, m, row['null_sd'], t05, t10, {e: row[f'E+{e}']['power_fpr05'] for e in effects})
    out['power'] = table

    # The rules we actually use, read under the model.
    q2 = shifted(p, shifts[2])
    conf_null, conf_alt = net_dist(p, p, FULL54, 2), net_dist(p, q2, FULL54, 2)
    v24_null, v24_alt = net_dist(p, p, SWING20, 1), net_dist(p, q2, SWING20, 1)
    out['our_rules'] = {
        'confirm (full54 x2): CONFIRMED at pooled >= +3': {
            'false_positive_if_no_effect': round(tail(conf_null, 3), 3), 'power_if_E+2': round(tail(conf_alt, 3), 3),
            'parked_if_E+2 (pooled <= -3)': round(sum(v for x, v in conf_alt.items() if x <= -3), 3)},
        'v24 screen (swing20 x1): ADVANCE needs net >= +2': {
            'false_positive_if_no_effect': round(tail(v24_null, 2), 3), 'power_if_E+2': round(tail(v24_alt, 2), 3)},
    }
    # Every variant arm vs the v2 arm of the same run, pooled per bundle across runs; null = both arms at v2's p_i.
    variants = {}
    for name, r in all_runs.items():
        rows = {(e['bundle'], e['task']): e for e in r['rows'] if not e.get('infra')}
        if R.V2 not in r['bundles']:
            continue
        for b in r['bundles']:
            if b in V2_ARMS or b.endswith('-rep'):
                continue
            tasks = sorted(k for (bb, k) in rows if bb == b and (R.V2, k) in rows and k in p)
            v = variants.setdefault(b, {'runs': [], 'net': 0, 'null': {0: 1.0}})
            net = sum(R.solved(rows[(b, k)]) - R.solved(rows[(R.V2, k)]) for k in tasks)
            v['runs'].append({'run': name, 'tasks': len(tasks), 'net': net})
            v['net'] += net
            v['null'] = conv(v['null'], net_dist(p, p, tasks, 1))
    out['variants_vs_v2'] = {b: {'runs': v['runs'], 'pooled_net': v['net'], 'null_sd': round(sd(v['null']), 2),
                                 'p_null_net_ge_obs': round(tail(v['null'], v['net']), 3),
                                 'p_null_net_le_obs': round(sum(x for k, x in v['null'].items() if k <= v['net']), 3)}
                             for b, v in sorted(variants.items())}
    for b, v in out['variants_vs_v2'].items():
        print(f"{b:18s} pooled {v['pooled_net']:+3d} over {len(v['runs'])} run(s), null sd {v['null_sd']}, "
              f"P(>=obs) {v['p_null_net_ge_obs']}, P(<=obs) {v['p_null_net_le_obs']}")

    need = {}
    one_null = net_dist(p, p, FULL54, 1)
    for e in effects:
        one_alt = net_dist(p, shifted(p, shifts[e]), FULL54, 1)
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
    print(json.dumps({k: out[k] for k in ('expected_v2_solves_full54', 'identical_arm_pairs', 'v2_full54_counts',
                                          'our_rules', 'full54_pairs_for_80pct_power_at_5pct_fpr')}, indent=1))
    (HERE / 'c1_power.json').write_text(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
