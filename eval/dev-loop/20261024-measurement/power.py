"""Measurement power: how many paired runs to detect a true gain of E tasks per full54 run?
Per-task v2 solve probabilities from 8 scorer-pressure runs; noise model checked against observed run totals; designs
simulated with common seeds. Swing panel = tasks v2 solved in some but not all runs (+ tasks c32 solved that v2 never did).
Writes power.json. No model calls."""
import json, math, random, statistics
from pathlib import Path
O = json.loads(Path('outcomes.json').read_text())
V2 = {k: v for k, v in O.items() if k.endswith('ext-budgetaware-v2')}
C32 = {k: v for k, v in O.items() if k.endswith('v2-c32')}
tasks = sorted(next(iter(V2.values())))
s = {t: sum(r[t]['resolved'] for r in V2.values()) for t in tasks}
n = len(V2)
never = [t for t in tasks if s[t] == 0]
always = [t for t in tasks if s[t] == n]
swing = [t for t in tasks if 0 < s[t] < n]
c32_only = [t for t in never if any(r[t]['resolved'] for r in C32.values())]
# pooled estimates for the extremes (a 0/8 task is not literally impossible), Jeffreys for swing tasks
p_never = 0.5 / (len(never) * n + 1)
p_always = 1 - 0.5 / (len(always) * n + 1)
p = {t: p_never if t in never else p_always if t in always else (s[t] + 0.5) / (n + 1) for t in tasks}
totals = [sum(r[t]['resolved'] for t in tasks) for r in V2.values()]
model_sd = math.sqrt(sum(p[t] * (1 - p[t]) for t in tasks))
obs_sd = statistics.stdev(totals)
# run-level effect needed to reconcile (delivered time scale etc.), as extra variance on the total
extra_var = max(0.0, obs_sd ** 2 - model_sd ** 2)
print(f'tasks: swing {len(swing)}, always {len(always)}, never {len(never)} (c32 solved {len(c32_only)} of the never: {c32_only})')
print(f'v2 totals {totals} mean {statistics.mean(totals):.2f}; observed SD {obs_sd:.2f}; per-task Bernoulli model SD {model_sd:.2f}')

logit = lambda x: math.log(x / (1 - x))
expit = lambda z: 1 / (1 + math.exp(-z))

def shifted(delta, pool):
    return {t: expit(logit(p[t]) + delta) if t in pool else p[t] for t in tasks}

def delta_for(gain, pool):
    lo, hi = 0.0, 5.0
    for _ in range(60):
        mid = (lo + hi) / 2
        g = sum(shifted(mid, pool)[t] - p[t] for t in tasks)
        lo, hi = (mid, hi) if g < gain else (lo, mid)
    return lo

def power(gain, panel, runs, alpha_z, sims=4000, seed=7):
    """One-sided z test on the summed paired net, with the null SD known from the model (+ run-level term)."""
    rng = random.Random(seed)
    q = shifted(delta_for(gain, swing + c32_only), swing + c32_only)
    null_var = runs * (2 * sum(p[t] * (1 - p[t]) for t in panel) + 2 * extra_var * len(panel) / len(tasks))
    sd = math.sqrt(null_var)
    hits = 0
    for _ in range(sims):
        net = 0
        for _ in range(runs):
            # run-level shock shared by both arms of a paired run cancels; independent shocks per arm do not
            for t in panel:
                net += (rng.random() < q[t]) - (rng.random() < p[t])
        hits += net / sd > alpha_z
    return hits / sims

def runs_needed(gain, panel, alpha_z, target=0.8, max_runs=40):
    for r in range(1, max_runs + 1):
        if power(gain, panel, r, alpha_z, sims=1500) >= target:
            return r
    return None

# cost per paired run: Vertex full54 pair = 4.38 h measured (incl. ~0.4 h setup); scale task time by panel share
dur = {t: statistics.mean(max(r[t]['seconds'] or 0, 1) for r in V2.values()) for t in tasks}
share = lambda panel: sum(dur[t] for t in panel) / sum(dur[t] for t in tasks)
cost_h = lambda panel: 0.4 + (4.38 - 0.4) * share(panel)
panels = {'full54': tasks, f'swing{len(swing)}': swing, f'swing+c32only ({len(swing) + len(c32_only)})': swing + c32_only}
result = {'counts': {'swing': len(swing), 'always': len(always), 'never': len(never), 'c32_only': c32_only},
          'v2_totals': totals, 'observed_sd': obs_sd, 'model_sd': model_sd, 'paired_net_sd_full54': math.sqrt(2 * obs_sd ** 2),
          'designs': {}}
print(f'paired net SD per full54 run (two independent arms): {math.sqrt(2 * obs_sd ** 2):.2f}')
for name, panel in panels.items():
    row = {'tasks': len(panel), 'hours_per_paired_run': round(cost_h(panel), 2), 'runs_80pct': {}}
    for gain in (1.0, 1.5, 2.0, 2.5, 3.0):
        row['runs_80pct'][gain] = {'alpha_0.10': runs_needed(gain, panel, 1.2816), 'alpha_0.05': runs_needed(gain, panel, 1.6449)}
    result['designs'][name] = row
    print(name, json.dumps(row))
# what today's 2 c32 runs say: per-run nets and a normal CI using the model SD
nets = []
for run in ('20261024-c32/evidence-r1', '20261024-c32/evidence-r2'):
    a, b = O[f'{run}|ext-budgetaware-v2'], O[f'{run}|v2-c32']
    nets.append(sum(b[t]['resolved'] for t in tasks) - sum(a[t]['resolved'] for t in tasks))
se = math.sqrt(2 * obs_sd ** 2 / len(nets))
m = statistics.mean(nets)
result['c32_now'] = {'nets': nets, 'mean_per_run': m, 'se': se, 'ci90': [m - 1.645 * se, m + 1.645 * se]}
print(f'c32 so far: nets {nets}, mean {m:+.1f}/run, SE {se:.2f}, 90% CI [{m - 1.645 * se:+.1f}, {m + 1.645 * se:+.1f}]')
Path('power.json').write_text(json.dumps(result, indent=1))
