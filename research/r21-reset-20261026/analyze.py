"""R21 analysis: hosted-cliff calibration (A), budget frontier by truncation (B), token/compaction (C),
tool execution time (D). CPU only. Input: runs_extract.json (structural metadata only, see extract_runs.py).

Run: python -I research/r21-reset-20261026/analyze.py  -> analysis.json + console tables
"""
import json
import math
import random
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D = json.loads((HERE / 'runs_extract.json').read_text(encoding='utf-8'))
RUNS = D['runs']
V2 = 'ext-budgetaware-v2'
V2REP = 'ext-budgetaware-v2-rep'
EXPOSURE = {'marshmallow_1524'}
KS = [28, 29, 30, 31, 32]
TPS = [6.5, 7.0, 7.25, 7.5, 7.75, 8.0]
NB = 2000
OUT = {}


def q(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    f, c = math.floor(k), math.ceil(k)
    return xs[f] if f == c else xs[f] + (xs[c] - xs[f]) * (k - f)


def ci(xs):
    return (round(q(xs, 0.025), 4), round(q(xs, 0.975), 4))


def flagged(r):
    return r.get('exit') in (2, 4)


def cap_of(run, bundle):
    lim = (run.get('limits') or {}).get(bundle) or {}
    m = float(lim.get('max_time_minutes') or 8)
    return m * 60 * run['time_scale']


# ---------------------------------------------------------------- episode model
def episode(r, cap):
    t0 = r.get('t0') or 0.0
    steps = r['steps']
    times = [x for s in steps for x in (s['t'], s['to']) if x is not None]
    span = (max(times) - t0) if times else 0.0
    tout = r['err'] == 'time_cap'
    agent = cap if tout else span
    counted, muts = [], []
    for s in steps:
        if s['cnt'] or s['cnt'] is None:
            to = s['to'] if s['to'] is not None else t0 + agent
            counted.append(((s['t'] or t0) - t0, to - t0))
            muts.append(mutating(s))
    freeze = counted[-1][1] if counted else 0.0
    mut_idx = [i for i, m in enumerate(muts) if m]
    return {'agent': agent, 'span': span, 'tout': tout, 'n': len(counted), 'counted': counted,
            'freeze': min(freeze, agent), 'end': cap if tout else span, 'muts': muts,
            'last_mut': min(counted[mut_idx[-1]][1], agent) if mut_idx else 0.0}


NONMUT_CMD = {'search', 'read', 'pytest_selected', 'pytest_file', 'pytest_broad'}


def mutating(s):
    """Could this counted call change the working tree? Conservative: unknown -> True."""
    fn = s['fn']
    if fn in ('read_file', 'get_code_neighbors', 'search_similar_code', 'get_code_subgraph'):
        return False
    if fn in ('edit_file', 'write_file'):
        return s['st'] != 'error'
    if fn == 'run_command':
        if s.get('cc') in NONMUT_CMD:
            return False
        if s.get('cc') == 'git' and not any(w in (s.get('sk') or '') for w in ('checkout', 'stash', 'apply')):
            return False
        return True
    return True


def natural_tails(run, bundles):
    """Post-budget tail: last event minus last counted call, for episodes that exhausted their call cap."""
    tails = []
    for r in run['rows']:
        if r.get('infra') or 'steps' not in r or r['bundle'] not in bundles:
            continue
        k0 = int((run['limits'].get(r['bundle']) or {}).get('max_tool_calls') or 28)
        ep = episode(r, cap_of(run, r['bundle']))
        if ep['n'] >= k0 and not ep['tout']:
            tails.append(ep['span'] - ep['freeze'])
    return tails


def sim(ep, resolved, K, tp_s, tail, rule):
    """A: completion (submit/final/last event) <= T' and calls <= K.
    B: last counted call (tree frozen) <= T' and calls <= K.
    C: last tree-MUTATING call <= T' and no mutating call after call K (read-only tails may be cut)."""
    if ep['n'] > K:
        tk = ep['counted'][K - 1][1]
        t = min(tk + tail, tp_s, ep['agent'] if not ep['tout'] else tp_s)
        if rule == 'C' and not any(ep['muts'][K:]):
            return bool(resolved and ep['last_mut'] <= tp_s + 1e-9), t
        return False, t
    crit = {'A': ep['end'], 'B': ep['freeze'], 'C': ep['last_mut']}[rule]
    return bool(resolved and crit <= tp_s + 1e-9), min(ep['agent'], tp_s)


def pairs(run, arm, base=V2, traced=True, exclude=False):
    rows = defaultdict(dict)
    for r in run['rows']:
        if r.get('infra'):
            continue
        if traced and 'steps' not in r:
            continue
        rows[r['task']][r['bundle']] = r
    out = []
    for t, d in sorted(rows.items()):
        if arm in d and base in d:
            if exclude and (t in EXPOSURE or flagged(d[arm]) or flagged(d[base])):
                continue
            out.append((t, d[base], d[arm]))
    return out


# ---------------------------------------------------------------- summary-only approximation (r1/r2)
def overhead_table():
    """Per-task (duration - agent span) on Vertex A100-40 traced runs, any bundle, non-timeout rows."""
    per = defaultdict(list)
    for name in ('v2act_r2', 'cproof', 'locator'):
        run = RUNS[name]
        for r in run['rows']:
            if r.get('infra') or 'steps' not in r or r['dur'] is None:
                continue
            ep = episode(r, cap_of(run, r['bundle']))
            per[r['task']].append(r['dur'] - ep['agent'])
    allv = [v for vs in per.values() for v in vs]
    return {t: st.median(v) for t, v in per.items()}, st.median(allv)


OVH, OVH_ALL = overhead_table()


def approx_episode(r, cap):
    tout = r['err'] == 'time_cap'
    agent = cap if tout else max(0.0, min(cap, (r['dur'] or 0) - OVH.get(r['task'], OVH_ALL)))
    return {'agent': agent, 'tout': tout, 'n': int(r['tool_calls'] or 0), 'end': cap if tout else agent}


def calib_k():
    """Mean of (time at K-th counted call + tail) / agent time, over traced c32 episodes with n > K."""
    out = {}
    for K in KS[:-1]:
        rat = []
        for name in ('c32_r3', 'c32_r4'):
            run = RUNS[name]
            tail = st.mean(natural_tails(run, {V2, 'v2-c32'}))
            for _, _, c in pairs(run, 'v2-c32'):
                ep = episode(c, cap_of(run, 'v2-c32'))
                if ep['n'] > K and ep['agent'] > 0:
                    rat.append((min(ep['counted'][K - 1][1] + tail, ep['agent'])) / ep['agent'])
        out[K] = st.mean(rat) if rat else K / 32
    return out


CALK = calib_k()


def sim_approx(ep, resolved, K, tp_s):
    if ep['n'] > K:
        return False, min(ep['agent'] * CALK[K], tp_s)
    return bool(resolved and ep['end'] <= tp_s + 1e-9), min(ep['agent'], tp_s)


# ---------------------------------------------------------------- B: frontier
def run_vectors(name, arm, approx=False, exclude=False):
    run = RUNS[name]
    cap = cap_of(run, V2)
    pr = pairs(run, arm, traced=not approx, exclude=exclude)
    tails = natural_tails(run, {V2, arm}) if not approx else []
    tail = st.mean(tails) if tails else 0.0
    base, cfg, lost = [], {}, {}
    for t, b, c in pr:
        eb = approx_episode(b, cap) if approx else episode(b, cap)
        ec = approx_episode(c, cap) if approx else episode(c, cap)
        base.append((int(b['resolved']), eb['agent'] / cap))
        for K in KS:
            for tp in TPS:
                for rule in ('A', 'B', 'C'):
                    if approx and rule != 'A':
                        continue
                    s, tt = (sim_approx(ec, c['resolved'], K, tp / 8 * cap) if approx
                             else sim(ec, c['resolved'], K, tp / 8 * cap, tail, rule))
                    cfg.setdefault(('c', K, tp, rule), []).append((int(s), tt / cap))
                    if not approx and c['resolved'] and not s:
                        lost.setdefault(('c', K, tp, rule), []).append(t)
        for tp in TPS:
            for rule in ('A', 'B', 'C'):
                if approx and rule != 'A':
                    continue
                s, tt = (sim_approx(eb, b['resolved'], 28, tp / 8 * cap) if approx
                         else sim(eb, b['resolved'], 28, tp / 8 * cap, tail, rule))
                cfg.setdefault(('v', 28, tp, rule), []).append((int(s), tt / cap))
                if not approx and b['resolved'] and not s:
                    lost.setdefault(('v', 28, tp, rule), []).append(t)
    arm_tails = {} if approx else {a: natural_tails(run, {a}) for a in (V2, arm)}
    return {'tasks': [p[0] for p in pr], 'base': base, 'cfg': cfg, 'tail_s': tail, 'n_tails': len(tails), 'cap': cap,
            'lost': lost, 'arm_tails': {a: (round(st.mean(v), 1) if v else None, len(v)) for a, v in arm_tails.items()},
            'wins_losses': [(t, int(b['resolved']), int(c['resolved'])) for t, b, c in pr if b['resolved'] != c['resolved']]}


def summarize(vecs, keys, seed):
    """vecs: list of run vectors (pooled = stratified). Returns point + bootstrap per key."""
    rng = random.Random(seed)
    idxs = [list(range(len(v['base']))) for v in vecs]
    boots = {k: ([], []) for k in keys}
    for _ in range(NB):
        samp = [[rng.choice(ix) for _ in ix] for ix in idxs]
        bs = sum(vecs[j]['base'][i][0] for j, s in enumerate(samp) for i in s)
        bt = sum(vecs[j]['base'][i][1] for j, s in enumerate(samp) for i in s)
        for k in keys:
            cs = sum(vecs[j]['cfg'][k][i][0] for j, s in enumerate(samp) for i in s)
            ct = sum(vecs[j]['cfg'][k][i][1] for j, s in enumerate(samp) for i in s)
            boots[k][0].append(cs - bs)
            boots[k][1].append(ct / bt - 1 if bt else 0)
    res = {}
    bs = sum(b[0] for v in vecs for b in v['base'])
    bt = sum(b[1] for v in vecs for b in v['base'])
    for k in keys:
        cs = sum(c[0] for v in vecs for c in v['cfg'][k])
        ct = sum(c[1] for v in vecs for c in v['cfg'][k])
        d, tr = boots[k]
        res[k] = {'solves': cs, 'v2_solves': bs, 'delta': cs - bs, 'delta_ci': ci(d),
                  'p_delta_pos': round(sum(x > 0 for x in d) / NB, 3),
                  'time_change': round(ct / bt - 1, 4), 'time_ci': ci(tr),
                  'p_time_le_-3': round(sum(x <= -0.03 for x in tr) / NB, 3),
                  'p_time_le_-5': round(sum(x <= -0.05 for x in tr) / NB, 3)}
    return res


def frontier():
    traced = {'c32_r3': run_vectors('c32_r3', 'v2-c32'), 'c32_r4': run_vectors('c32_r4', 'v2-c32')}
    approx = {'c32_r1': run_vectors('c32_r1', 'v2-c32', approx=True),
              'c32_r2': run_vectors('c32_r2', 'v2-c32', approx=True)}
    approx_check = {'c32_r3': run_vectors('c32_r3', 'v2-c32', approx=True),
                    'c32_r4': run_vectors('c32_r4', 'v2-c32', approx=True)}
    lean = run_vectors('lean_r1', 'v2-c32-lean')
    traced_x = {k: run_vectors(k, 'v2-c32', exclude=True) for k in ('c32_r3', 'c32_r4')}
    keysA = [('c', K, tp, 'A') for K in KS for tp in TPS] + [('v', 28, tp, 'A') for tp in TPS]
    keysB = [('c', K, tp, R) for K in KS for tp in TPS for R in 'BC'] + [('v', 28, tp, R) for tp in TPS for R in 'BC']
    res = {}
    for nm, v in traced.items():
        res[nm] = summarize([v], keysA + keysB, 11)
    for nm, v in approx.items():
        res[nm + '_approx'] = summarize([v], keysA, 12)
    for nm, v in approx_check.items():
        res[nm + '_approxcheck'] = summarize([v], keysA, 13)
    res['pooled_traced'] = summarize(list(traced.values()), keysA + keysB, 14)
    res['pooled_traced_excl'] = summarize(list(traced_x.values()), keysA + keysB, 15)
    res['pooled_all4'] = summarize(list(traced.values()) + list(approx.values()), keysA, 16)
    leanv = {'base': lean['base'], 'cfg': lean['cfg']}
    res['lean_r1'] = summarize([leanv], keysA + keysB, 17)
    meta = {nm: {'n_tasks': len(v['base']), 'cap_s': v['cap'], 'tail_s': round(v['tail_s'], 1), 'n_tails': v['n_tails'],
                 'arm_tails_mean_s_n': v['arm_tails'], 'wins_losses_v2_c32': v['wins_losses'],
                 'lost_solves': {f'{k[0]}|K{k[1]}|T{k[2]}|{k[3]}': ts for k, ts in v['lost'].items()
                                 if k[3] in 'AC' and (k[1], k[2]) in ((32, 8.0), (32, 7.75), (32, 7.5), (32, 7.25), (32, 7.0),
                                                                     (30, 8.0), (28, 8.0), (28, 7.5), (30, 7.5))}}
            for nm, v in {**traced, **approx, 'lean_r1': lean}.items()}
    meta['calib_K'] = {k: round(v, 3) for k, v in CALK.items()}
    meta['overhead_median_s'] = round(OVH_ALL, 1)
    return res, meta


# ---------------------------------------------------------------- A: cliff calibration
def time_change(run_name, arm, agent=True, exclude=False, boot=True, base=V2):
    run = RUNS[run_name]
    cap = cap_of(run, base)
    pr = pairs(run, arm, base=base, traced=agent, exclude=exclude)
    if agent:
        xs = [(episode(b, cap)['agent'], episode(c, cap)['agent']) for _, b, c in pr]
    else:
        xs = [(b['dur'], c['dur']) for _, b, c in pr]
    sb, sc = sum(x[0] for x in xs), sum(x[1] for x in xs)
    out = {'n': len(xs), 'base_s': round(sb), 'arm_s': round(sc), 'change': round(sc / sb - 1, 4),
           'solves': (sum(b['resolved'] for _, b, _ in pr), sum(c['resolved'] for _, _, c in pr))}
    if boot:
        rng = random.Random(7)
        bs = []
        for _ in range(NB):
            s = [rng.choice(xs) for _ in xs]
            bs.append(sum(x[1] for x in s) / sum(x[0] for x in s) - 1)
        out['ci'] = ci(bs)
        out['se'] = round(st.pstdev(bs), 4)
    return out


def cliff():
    res = {}
    for nm in ('c32_r1', 'c32_r2', 'c32_r3', 'c32_r4'):
        res[nm] = {'dur': time_change(nm, 'v2-c32', agent=False),
                   'dur_excl': time_change(nm, 'v2-c32', agent=False, exclude=True)}
        if RUNS[nm]['n_traced']:
            res[nm]['agent'] = time_change(nm, 'v2-c32')
            res[nm]['agent_excl'] = time_change(nm, 'v2-c32', exclude=True)
    res['lean_r1'] = {'dur': time_change('lean_r1', 'v2-c32-lean', agent=False),
                      'dur_excl': time_change('lean_r1', 'v2-c32-lean', agent=False, exclude=True),
                      'agent': time_change('lean_r1', 'v2-c32-lean'),
                      'agent_excl': time_change('lean_r1', 'v2-c32-lean', exclude=True)}
    durs = [res[n]['dur']['change'] for n in ('c32_r1', 'c32_r2', 'c32_r3', 'c32_r4')]
    res['c32_dur_change_mean_sd'] = (round(st.mean(durs), 4), round(st.stdev(durs), 4))
    # null: byte-identical v2 repeats in the same run
    res['null_repeats'] = {nm: {'agent': time_change(nm, V2REP), 'dur': time_change(nm, V2REP, agent=False)}
                           for nm in ('notes_think', 'twophase', 'v2act_screen')}
    # single-arm run-to-run SD of a total, from per-task variance across v2 arms (cap-fraction units)
    per = defaultdict(list)
    arms = []
    for nm, run in RUNS.items():
        if not run['n_traced']:
            continue
        for b in (V2, V2REP):
            rows = [r for r in run['rows'] if r['bundle'] == b and 'steps' in r]
            if not rows:
                continue
            arms.append((nm, b, len(rows)))
            for r in rows:
                per[r['task']].append(episode(r, cap_of(run, b))['agent'] / cap_of(run, b))
    full = [t for t in per if len(per[t]) >= 6]
    var = [st.variance(per[t]) for t in full]
    mean = [st.mean(per[t]) for t in full]
    rel54 = math.sqrt(sum(var)) / sum(mean)
    res['v2_trajectory_noise'] = {'arms': arms, 'tasks_used': len(full), 'mean_cap_fraction': round(st.mean(mean), 3),
                                  'rel_sd_total_54': round(rel54, 4),
                                  'rel_sd_total_120_scaled': round(rel54 * math.sqrt(len(full) / 120), 4),
                                  'rel_sd_diff_two_arms_54': round(rel54 * math.sqrt(2), 4)}
    # budget-fit vs v2 chain on Kaggle 4xL4 (same hardware, same 54 tasks, different runs)
    bf = RUNS['bf_l4']
    bfr = {r['task']: r for r in bf['rows'] if r['bundle'] == 'ext-budgetfit-v5' and 'steps' in r}
    v5l = {r['task']: r for r in bf['rows'] if r['bundle'] == 'v5l-bflimits' and 'steps' in r}
    chain = {}
    for nm in ('c32_r3', 'c32_r4', 'lean_r1'):
        run = RUNS[nm]
        cap = cap_of(run, V2)
        v2r = {r['task']: r for r in run['rows'] if r['bundle'] == V2 and 'steps' in r}
        common = sorted(set(v2r) & set(bfr))
        itl_ratio = itl(run) / itl(bf)
        for adj in (False, True):
            f = itl_ratio if adj else 1.0
            sb = sum(min(episode(bfr[t], 480)['agent'] * f, cap) for t in common)
            sv = sum(episode(v2r[t], cap)['agent'] for t in common)
            chain[f'{nm}_{"itladj" if adj else "raw"}'] = {'n': len(common), 'bf_capped_s': round(sb), 'v2_s': round(sv),
                                                          'bf_vs_v2': round(sb / sv - 1, 4), 'itl_ratio': round(itl_ratio, 3)}
            if not adj:
                xs = [(min(episode(bfr[t], 480)['agent'], cap), episode(v2r[t], cap)['agent']) for t in common]
                rng = random.Random(9)
                bs = []
                for _ in range(NB):
                    smp = [rng.choice(xs) for _ in xs]
                    bs.append(sum(x[0] for x in smp) / sum(x[1] for x in smp) - 1)
                chain[f'{nm}_raw']['ci'] = ci(bs)
                chain[f'{nm}_raw']['bf_time_caps_at_cap'] = sum(min(episode(bfr[t], 480)['agent'], cap) >= cap - 1e-6
                                                                for t in common)
                chain[f'{nm}_raw']['v2_time_caps'] = sum(episode(v2r[t], cap)['tout'] for t in common)
                chain[f'{nm}_raw']['solves_bf_v2'] = (sum(bfr[t]['resolved'] for t in common),
                                                      sum(v2r[t]['resolved'] for t in common))
    common = sorted(set(bfr) & set(v5l))
    for capx in (480, 408, 360):
        sb = sum(min(episode(bfr[t], 480)['agent'], capx) for t in common)
        s5 = sum(min(episode(v5l[t], 480)['agent'], capx) for t in common)
        chain[f'v5l_vs_bf_L4_cap{capx}'] = round(s5 / sb - 1, 4)
    chain['v5l_vs_bf_L4_dur'] = round(sum(v5l[t]['dur'] for t in common) / sum(bfr[t]['dur'] for t in common) - 1, 4)
    bc = RUNS['bf_colab']
    bcd = defaultdict(list)
    for r in bc['rows']:
        if not r.get('infra'):
            bcd[r['bundle']].append(r['dur'])
    chain['v5l_vs_bf_colab_dur'] = round(st.mean(bcd['v5l-bflimits']) / st.mean(bcd['ext-budgetfit-v5']) - 1, 4)
    v5c = []
    for p in ('eval/dev-loop/20261014-morning/full54b-return-v25/working/full54/summary.json',
              'eval/dev-loop/20261014-morning/full54-v5d-return-v27/working/full54/summary.json'):
        d = json.loads((ROOT / p).read_text(encoding='utf-8'))
        v5c.append(st.mean(r['duration_seconds'] for r in d['runs'] if r.get('bundle') == 'v5c-heredit'
                           and r.get('duration_seconds')))
    chain['v5c_vs_bf_colab_dur'] = [round(x / st.mean(bcd['ext-budgetfit-v5']) - 1, 4) for x in v5c]
    chain['bf_l4_itl_ms'] = round(itl(bf) * 1000, 2)
    chain['r3_itl_ms'] = round(itl(RUNS['c32_r3']) * 1000, 2)
    chain['r4_itl_ms'] = round(itl(RUNS['c32_r4']) * 1000, 2)
    chain['lean_itl_ms'] = round(itl(RUNS['lean_r1']) * 1000, 2)
    res['chain'] = chain
    # cap-timeout resolved check
    ct = Counter()
    for nm, run in RUNS.items():
        for r in run['rows']:
            if r.get('infra'):
                continue
            fam = 'v2' if r['bundle'] in (V2, V2REP) else ('c32' if r['bundle'].startswith('v2-c32') else 'other')
            if r['err'] == 'time_cap':
                ct[(fam, 'timecap')] += 1
                ct[(fam, 'timecap_resolved')] += int(r['resolved'])
            ct[(fam, 'rows')] += 1
            ct[(fam, 'resolved')] += int(r['resolved'])
    res['timecap_check'] = {f'{a}|{b}': v for (a, b), v in sorted(ct.items())}
    return res


def itl(run):
    seen, s, c = set(), 0.0, 0.0
    for r in run['rows']:
        v = r.get('vllm') or {}
        if r.get('infra') or r['task'] in seen or not v.get('vllm:inter_token_latency_seconds_count'):
            continue
        seen.add(r['task'])
        s += v['vllm:inter_token_latency_seconds_sum']
        c += v['vllm:inter_token_latency_seconds_count']
    return s / c if c else float('nan')


# ---------------------------------------------------------------- C: tokens, thinking, compaction
def calls_of(r):
    """Group trace steps into LLM calls: usage sits on the first entry of each response."""
    calls, prev_t = [], r.get('t0') or 0.0
    cur = None
    for s in r['steps']:
        if s['src'] == 'system':
            prev_t = s['t'] if s['t'] is not None else prev_t
            cur = None
            continue
        if s['ct'] is not None:
            cur = {'ct': s['ct'], 'pt': s['pt'], 'th': s['mc'] if s['et'] == 'thinking' else 0,
                   'vis': s['mc'] if s['et'] in ('final', 'text') else 0, 'ac': s['ac'], 'ntc': s['ntc'],
                   'gap': (s['t'] - prev_t) if s['t'] is not None else None}
            calls.append(cur)
        elif cur is not None:
            if s['et'] in ('final', 'text'):
                cur['vis'] += s['mc']
            cur['ac'] += s['ac']
            cur['ntc'] += s['ntc']
        prev_t = max(x for x in (s['t'], s['to'], prev_t) if x is not None)
    return calls


def lstsq(X, y):
    k = len(X[0])
    A = [[sum(x[i] * x[j] for x in X) for j in range(k)] for i in range(k)]
    b = [sum(x[i] * yy for x, yy in zip(X, y)) for i in range(k)]
    for i in range(k):
        p = max(range(i, k), key=lambda r: abs(A[r][i]))
        A[i], A[p], b[i], b[p] = A[p], A[i], b[p], b[i]
        for r in range(k):
            if r != i and A[i][i]:
                f = A[r][i] / A[i][i]
                A[r] = [a - f * c for a, c in zip(A[r], A[i])]
                b[r] -= f * b[i]
    return [b[i] / A[i][i] for i in range(k)]


def arm_rows(arm_filter):
    for nm, run in RUNS.items():
        for r in run['rows']:
            if 'steps' in r and arm_filter(nm, r['bundle']):
                yield nm, run, r


def tokens():
    res = {}
    groups = {'v2': lambda nm, b: b in (V2, V2REP), 'c32': lambda nm, b: b == 'v2-c32',
              'think2048': lambda nm, b: b == 'v2-think2048'}
    for g, flt in groups.items():
        X, y, calls_all = [], [], []
        for nm, run, r in arm_rows(flt):
            for c in calls_of(r):
                c['run'], c['row'] = nm, r
                calls_all.append(c)
                X.append([c['th'], c['ac'], c['vis'], c['ntc'], 1.0])
                y.append(c['ct'])
        coef = lstsq(X, y)
        a, bA, v, ctc, d = coef
        tot = sum(y)
        th_tok = a * sum(c['th'] for c in calls_all)
        arg_tok = bA * sum(c['ac'] for c in calls_all) + ctc * sum(c['ntc'] for c in calls_all)
        vis_tok = v * sum(c['vis'] for c in calls_all)
        ub = [max(0.0, c['ct'] - bA * c['ac'] - ctc * c['ntc'] - v * c['vis']) for c in calls_all]
        fit = [a * c['th'] for c in calls_all]
        e = {'calls': len(calls_all), 'completion_tokens': tot,
             'coef_tokens_per_char': {'thought': round(a, 4), 'args': round(bA, 4), 'visible': round(v, 4),
                                      'per_tool_call': round(ctc, 1), 'intercept': round(d, 1)},
             'share_thought_fit': round(th_tok / tot, 3), 'share_toolcall_fit': round(arg_tok / tot, 3),
             'share_visible_fit': round(vis_tok / tot, 3), 'share_intercept': round(d * len(calls_all) / tot, 3),
             'thought_ub_share': round(sum(ub) / tot, 3),
             'calls_with_thought_ub_ge_4000': sum(x >= 4000 for x in ub),
             'calls_with_thought_ub_ge_3072': sum(x >= 3072 for x in ub),
             'calls_with_thought_ub_ge_2048': sum(x >= 2048 for x in ub)}
        # excess over budgets -> time, using each run's fitted seconds/token
        spt = {nm: sec_per_token(RUNS[nm]) for nm in {c['run'] for c in calls_all}}
        agent_total, agent_unc = 0.0, 0.0
        rowsseen = {}
        for c in calls_all:
            rowsseen[id(c['row'])] = c
        for c in rowsseen.values():
            ep = episode(c['row'], cap_of(RUNS[c['run']], c['row']['bundle']))
            agent_total += ep['agent']
            if not ep['tout']:
                agent_unc += ep['agent']
        for B in (3072, 2048):
            ex_all = ex_unc = 0.0
            for c, u in zip(calls_all, ub):
                ep_tout = c['row']['err'] == 'time_cap'
                sec = max(0.0, u - B) * spt[c['run']][0]
                ex_all += sec
                if not ep_tout:
                    ex_unc += sec
            e[f'budget{B}_ub_saved_pct_all'] = round(ex_all / agent_total, 4)
            e[f'budget{B}_ub_saved_pct_uncapped_rows'] = round(ex_unc / agent_total, 4)
        e['sec_per_token_by_run'] = {k: round(v[0], 4) for k, v in spt.items()}
        res[g] = e
    res['compaction'] = compaction()
    res['think2048_measured'] = think2048()
    return res


def sec_per_token(run):
    """Fit gap = a + b*ct + c*pt on non-compaction LLM calls of a run (all arms)."""
    X, y = [], []
    for r in run['rows']:
        if 'steps' not in r:
            continue
        prev = None
        for c in calls_of(r):
            if c['gap'] is None or c['gap'] <= 0:
                prev = c
                continue
            drop = prev is not None and prev['pt'] and c['pt'] and c['pt'] < 0.8 * prev['pt']
            if not drop:
                X.append([1.0, c['ct'], c['pt'] or 0])
                y.append(c['gap'])
            prev = c
    a, b, cc = lstsq(X, y)
    return b, a, cc


def compaction():
    out = {}
    for nm in ('c32_r3', 'c32_r4', 'lean_r1', 'v2fast6', 'v2act_r2', 'cproof', 'locator', 'notes_think'):
        run = RUNS[nm]
        b, a, c = sec_per_token(run)
        per_arm = defaultdict(lambda: {'comp_s': 0.0, 'n_comp': 0, 'agent_s': 0.0, 'rows': 0})
        hidden = {'req': 0.0, 'gen': 0.0, 'win': 0}
        by_task = defaultdict(list)
        for r in run['rows']:
            if 'steps' not in r:
                continue
            by_task[r['task']].append(r)
            arm = 'v2' if r['bundle'] in (V2, V2REP) else r['bundle']
            ep = episode(r, cap_of(run, r['bundle']))
            pa = per_arm[arm]
            pa['agent_s'] += ep['agent']
            pa['rows'] += 1
            prev = None
            for cl in calls_of(r):
                if prev is not None and prev['pt'] and cl['pt'] and cl['pt'] < 0.8 * prev['pt'] and cl['gap']:
                    pa['comp_s'] += max(0.0, cl['gap'] - (a + b * cl['ct'] + c * cl['pt']))
                    pa['n_comp'] += 1
                prev = cl
        for t, rows in by_task.items():
            v = rows[0].get('vllm') or {}
            if not v.get('vllm:request_success_total') or len(rows) != len(RUNS[nm]['bundles'] or []):
                continue
            hidden['win'] += 1
            hidden['req'] += v['vllm:request_success_total'] - sum(len(calls_of(r)) for r in rows)
            hidden['gen'] += v['vllm:generation_tokens_total'] - sum(cl['ct'] for r in rows for cl in calls_of(r))
        tot_agent = sum(p['agent_s'] for p in per_arm.values())
        out[nm] = {'sec_per_token': round(b, 4), 'per_call_s': round(a, 2),
                   'arms': {k: {'comp_per_task': round(p['n_comp'] / p['rows'], 2),
                                'comp_s_per_event': round(p['comp_s'] / p['n_comp'], 1) if p['n_comp'] else None,
                                'comp_share': round(p['comp_s'] / p['agent_s'], 4)} for k, p in per_arm.items()},
                   'vllm_hidden_req_per_task_window': round(hidden['req'] / hidden['win'], 2) if hidden['win'] else None,
                   'vllm_hidden_gen_tokens_per_window': round(hidden['gen'] / hidden['win']) if hidden['win'] else None,
                   'vllm_hidden_decode_share_est': round(hidden['gen'] * b / tot_agent, 4) if hidden['win'] else None}
    return out


def think2048():
    run = RUNS['notes_think']
    cap = cap_of(run, V2)
    out = {}
    tasks = None
    for b in (V2, V2REP, 'v2-think2048', 'v2-notes'):
        rows = {r['task']: r for r in run['rows'] if r['bundle'] == b and 'steps' in r}
        tasks = set(rows) if tasks is None else tasks & set(rows)
        cl = [c for r in rows.values() for c in calls_of(r)]
        eps = [episode(r, cap) for r in rows.values()]
        out[b] = {'n': len(rows), 'solved': sum(r['resolved'] for r in rows.values()),
                  'agent_s_sum': round(sum(e['agent'] for e in eps)), 'time_caps': sum(e['tout'] for e in eps),
                  'completion_tokens_per_task': round(sum(c['ct'] for c in cl) / len(rows)),
                  'calls_per_task': round(len(cl) / len(rows), 1),
                  'tokens_per_call': round(sum(c['ct'] for c in cl) / len(cl)),
                  'calls_ct_ge_2000': sum(c['ct'] >= 2000 for c in cl), 'calls_ct_ge_4000': sum(c['ct'] >= 4000 for c in cl),
                  'max_ct': max(c['ct'] for c in cl)}
    base = out[V2]['agent_s_sum']
    for b in out:
        out[b]['time_vs_v2'] = round(out[b]['agent_s_sum'] / base - 1, 4)
    f6 = RUNS['v2fast6']
    for b in (V2, 'v2-fast6'):
        rows = [r for r in f6['rows'] if r['bundle'] == b and 'steps' in r]
        cl = [c for r in rows for c in calls_of(r)]
        out['fast6run_' + b] = {'n': len(rows), 'solved': sum(r['resolved'] for r in rows),
                                'completion_tokens_per_task': round(sum(c['ct'] for c in cl) / len(rows)),
                                'tokens_per_call': round(sum(c['ct'] for c in cl) / len(cl)),
                                'calls_per_task': round(len(cl) / len(rows), 1),
                                'agent_s_sum': round(sum(episode(r, cap_of(f6, b))['agent'] for r in rows))}
    return out


# ---------------------------------------------------------------- D: tool execution time
def tooltime():
    res = {}
    for g, flt in {'v2': lambda nm, b: b in (V2, V2REP), 'c32': lambda nm, b: b.startswith('v2-c32'),
                   'all_bundles': lambda nm, b: True}.items():
        dts, agent_total, longs = [], 0.0, []
        for nm, run, r in arm_rows(flt):
            ep = episode(r, cap_of(run, r['bundle']))
            agent_total += ep['agent']
            for s in r['steps']:
                if s['fn'] and s['t'] is not None and s['to'] is not None:
                    dt = s['to'] - s['t']
                    dts.append(dt)
                    if dt >= 60:
                        longs.append({'run': nm, 'task': r['task'], 'fn': s['fn'], 'dt': round(dt, 1),
                                      'cat': s.get('cc'), 'skel': s.get('sk'), 'agent_tmo': s.get('tmo'),
                                      'exit': s.get('ec'), 'harness_timeout': s.get('th'), 'resolved': r['resolved'],
                                      'row_timecap': r['err'] == 'time_cap'})
        cats = Counter()
        cat_time = Counter()
        for nm, run, r in arm_rows(flt):
            for s in r['steps']:
                if s['fn'] == 'run_command' and s['t'] is not None and s['to'] is not None:
                    cats[s.get('cc')] += 1
                    cat_time[s.get('cc')] += s['to'] - s['t']
        pyt = [s for nm, run, r in arm_rows(flt) for s in r['steps']
               if s['fn'] == 'run_command' and (s.get('cc') or '').startswith('pytest')]
        res[g + '_pytest_calls'] = {'n': len(pyt), 'with_timeout_prefix': sum(1 for s in pyt if s.get('tmo')),
                                    'timeout_prefix_values': dict(Counter(s.get('tmo') for s in pyt if s.get('tmo'))),
                                    'calls_ge_235s_harness_timeout': sum(
                                        1 for nm, run, r in arm_rows(flt) for s in r['steps']
                                        if s['fn'] and s['t'] is not None and s['to'] is not None and s['to'] - s['t'] >= 235)}
        res[g] = {'calls': len(dts), 'p50': round(q(dts, .5), 3), 'p90': round(q(dts, .9), 3), 'p99': round(q(dts, .99), 2),
                  'max': round(max(dts), 1), 'ge60': sum(x >= 60 for x in dts), 'ge120': sum(x >= 120 for x in dts),
                  'ge90': sum(x >= 90 for x in dts), 'ge200': sum(x >= 200 for x in dts), 'ge230': sum(x >= 230 for x in dts),
                  'episodes': sum(1 for _ in arm_rows(flt)),
                  'tool_share_of_agent_time': round(sum(dts) / agent_total, 4),
                  'ge60_share_of_agent_time': round(sum(x for x in dts if x >= 60) / agent_total, 4),
                  'ge30_share_of_agent_time': round(sum(x for x in dts if x >= 30) / agent_total, 4),
                  'ge30': sum(x >= 30 for x in dts),
                  'run_command_by_category': {k: [cats[k], round(cat_time[k])] for k in cats},
                  'long_calls': sorted(longs, key=lambda x: -x['dt'])}
    return res


def main():
    OUT['A'] = cliff()
    OUT['B'], OUT['B_meta'] = frontier()
    OUT['C'] = tokens()
    OUT['D'] = tooltime()
    OUT['B'] = {k: {f'{kk[0]}|K{kk[1]}|T{kk[2]}|{kk[3]}': vv for kk, vv in v.items()} for k, v in OUT['B'].items()}
    ser = json.loads(json.dumps(OUT, default=str))
    (HERE / 'analysis.json').write_text(json.dumps(ser, indent=1), encoding='utf-8')
    print('wrote analysis.json')


if __name__ == '__main__':
    main()


def approx_validation():
    """Leave-one-out check of the summary-only method on a Vertex run (v2act_r2): overhead from cproof+locator only."""
    global OVH, OVH_ALL
    keep = (OVH, OVH_ALL)
    per = defaultdict(list)
    for name in ('cproof', 'locator'):
        run = RUNS[name]
        for r in run['rows']:
            if r.get('infra') or 'steps' not in r or r['dur'] is None:
                continue
            per[r['task']].append(r['dur'] - episode(r, cap_of(run, r['bundle']))['agent'])
    OVH = {t: st.median(v) for t, v in per.items()}
    OVH_ALL = st.median([v for vs in per.values() for v in vs])
    out = {}
    for nm in ('v2act_r2',):
        run = RUNS[nm]
        cap = cap_of(run, V2)
        for arm in (V2, 'v2-act'):
            rows = [r for r in run['rows'] if r['bundle'] == arm and 'steps' in r]
            for tp in TPS:
                tr = [sim(episode(r, cap), r['resolved'], 28, tp / 8 * cap, 0, 'A') for r in rows]
                ap = [sim_approx(approx_episode(r, cap), r['resolved'], 28, tp / 8 * cap) for r in rows]
                out[f'{nm}|{arm}|T{tp}'] = {'traced_solves': sum(x[0] for x in tr), 'approx_solves': sum(x[0] for x in ap),
                                            'traced_time': round(sum(x[1] for x in tr)), 'approx_time': round(sum(x[1] for x in ap)),
                                            'disagree': sum(a[0] != b[0] for a, b in zip(tr, ap))}
    ovh_l4 = [r['dur'] - episode(r, cap_of(RUNS['c32_r3'], r['bundle']))['agent'] for r in RUNS['c32_r3']['rows'] if 'steps' in r]
    out['overhead_median_s'] = {'vertex_cproof_locator': round(OVH_ALL, 1), 'L4_r3': round(st.median(ovh_l4), 1)}
    OVH, OVH_ALL = keep
    return out


if __name__ == '__main__':
    d = json.loads((HERE / 'analysis.json').read_text(encoding='utf-8'))
    d['B_approx_validation'] = approx_validation()
    (HERE / 'analysis.json').write_text(json.dumps(d, indent=1), encoding='utf-8')
    print(json.dumps(d['B_approx_validation'], indent=0))


def postbudget():
    """Time spent after the call cap was exhausted (tree frozen; cannot change the score), per arm."""
    out = {}
    for nm in ('c32_r3', 'c32_r4', 'lean_r1', 'v2fast6', 'v2act_r1', 'v2act_r2', 'cproof', 'locator', 'notes_think',
               'twophase', 'v2act_screen'):
        run = RUNS[nm]
        for arm in sorted({r['bundle'] for r in run['rows']}):
            if not (arm in (V2, V2REP) or arm.startswith('v2-c32')):
                continue
            k0 = int((run['limits'].get(arm) or {}).get('max_tool_calls') or 28)
            tot = post = 0.0
            n_ex = n_ex_cap = 0
            for r in run['rows']:
                if r['bundle'] != arm or 'steps' not in r:
                    continue
                ep = episode(r, cap_of(run, arm))
                tot += ep['agent']
                if ep['n'] >= k0:
                    n_ex += 1
                    post += ep['agent'] - ep['freeze']
                    n_ex_cap += ep['tout']
            out[f'{nm}|{arm}'] = {'share_after_call_cap': round(post / tot, 4), 'episodes_exhausting_calls': n_ex,
                                  'of_which_then_hit_time_cap': n_ex_cap}
    return out


if __name__ == '__main__':
    d = json.loads((HERE / 'analysis.json').read_text(encoding='utf-8'))
    d['C_postbudget'] = postbudget()
    (HERE / 'analysis.json').write_text(json.dumps(d, indent=1), encoding='utf-8')
    for k, v in d['C_postbudget'].items():
        print(k, v)


# ---------------------------------------------------------------- B2: max_turns as a hard stop (exact call index)
MS = [30, 32, 34, 36, 38, 40, 44, 48, 80]


def llm_seq(r):
    """Per LLM call (harness turn): response time, end-of-tool time, counted?, mutating? (relative to t0)."""
    t0 = r.get('t0') or 0.0
    seq = []
    for s in r['steps']:
        if s['src'] == 'system':
            continue
        if s['ct'] is not None:
            seq.append({'t': (s['t'] or t0) - t0, 'to': ((s['to'] if s['to'] is not None else s['t']) or t0) - t0,
                        'cnt': bool(s['cnt'] or s['cnt'] is None), 'mut': bool((s['cnt'] or s['cnt'] is None) and mutating(s))})
        elif seq and s['fn']:
            c = seq[-1]
            c['to'] = max(c['to'], ((s['to'] if s['to'] is not None else s['t']) or t0) - t0)
            c['cnt'] = c['cnt'] or bool(s['cnt'] or s['cnt'] is None)
            c['mut'] = c['mut'] or bool((s['cnt'] or s['cnt'] is None) and mutating(s))
    return seq


def sim_m(r, cap, M, tp_s, rule):
    ep = episode(r, cap)
    seq = llm_seq(r)
    if len(seq) <= M:
        return sim(ep, r['resolved'], 10 ** 6, tp_s, 0, rule)
    end = min(seq[M - 1]['to'], ep['agent'])
    key = 'cnt' if rule == 'B' else 'mut'
    idx = [i for i, c in enumerate(seq) if c[key]]
    last = idx[-1] if idx else -1                  # 0-based index of the call holding the last (mutating) counted tool
    crit = min(seq[last]['to'], ep['agent']) if idx else 0.0
    ok = bool(r['resolved'] and last <= M - 2 and crit <= tp_s + 1e-9)   # tools of call M are refused
    return ok, min(end, tp_s)


def maxturns():
    res = {}
    # (1) v2 alone, all traced v2 arms: solves lost and time saved vs its own (28, 8, 80)
    rows = [(nm, run, r) for nm, run, r in arm_rows(lambda nm, b: b in (V2, V2REP))]
    tot = sum(episode(r, cap_of(run, r['bundle']))['agent'] / cap_of(run, r['bundle']) for _, run, r in rows)
    base_s = sum(r['resolved'] for _, _, r in rows)
    calls = [len(llm_seq(r)) for _, _, r in rows]
    solved_calls = [len(llm_seq(r)) for _, _, r in rows if r['resolved']]
    res['v2_all_arms'] = {'episodes': len(rows), 'solved': base_s,
                          'llm_calls_p50_p90_max': (q(calls, .5), q(calls, .9), max(calls)),
                          'solved_llm_calls_p50_p90_max': (q(solved_calls, .5), q(solved_calls, .9), max(solved_calls))}
    for M in MS:
        for tp in (8.0, 7.75, 7.5):
            for rule in ('B', 'C'):
                out = [sim_m(r, cap_of(run, r['bundle']), M, tp / 8 * cap_of(run, r['bundle']), rule) for _, run, r in rows]
                t = sum(o[1] / cap_of(run, r['bundle']) for o, (_, run, r) in zip(out, rows))
                res['v2_all_arms'][f'M{M}|T{tp}|{rule}'] = {'solves_lost': base_s - sum(o[0] for o in out),
                                                           'time_change': round(t / tot - 1, 4)}
    # (2) paired c32 (K=32, M, T') vs v2 (28, 8, 80), pooled r3+r4, and lean
    for setname, runs, arm in (('pooled_traced', ('c32_r3', 'c32_r4'), 'v2-c32'), ('lean_r1', ('lean_r1',), 'v2-c32-lean')):
        vecs = []
        for nm in runs:
            run = RUNS[nm]
            cap = cap_of(run, V2)
            pr = pairs(run, arm)
            v = {'base': [(int(b['resolved']), episode(b, cap)['agent'] / cap) for _, b, _ in pr], 'cfg': {}}
            for M in MS:
                for tp in TPS:
                    for rule in ('B', 'C'):
                        v['cfg'][('c', M, tp, rule)] = [(int(o[0]), o[1] / cap) for o in
                                                        (sim_m(c, cap, M, tp / 8 * cap, rule) for _, _, c in pr)]
                        v['cfg'][('v', M, tp, rule)] = [(int(o[0]), o[1] / cap) for o in
                                                        (sim_m(b, cap, M, tp / 8 * cap, rule) for _, b, _ in pr)]
            vecs.append(v)
        keys = list(vecs[0]['cfg'])
        s = summarize(vecs, keys, 21)
        res[setname] = {f'{k[0]}|M{k[1]}|T{k[2]}|{k[3]}': vv for k, vv in s.items()}
    return res


if __name__ == '__main__':
    d = json.loads((HERE / 'analysis.json').read_text(encoding='utf-8'))
    d['B_maxturns'] = maxturns()
    (HERE / 'analysis.json').write_text(json.dumps(d, indent=1), encoding='utf-8')
    v = d['B_maxturns']['v2_all_arms']
    print({k: v[k] for k in ('episodes', 'solved', 'llm_calls_p50_p90_max', 'solved_llm_calls_p50_p90_max')})
    for M in MS:
        print('v2 M', M, ' | '.join(f"T{tp}{r}: -{v[f'M{M}|T{tp}|{r}']['solves_lost']} {100*v[f'M{M}|T{tp}|{r}']['time_change']:+.1f}%"
                                     for tp in (8.0, 7.75, 7.5) for r in 'BC'))
    for sn in ('pooled_traced', 'lean_r1'):
        S = d['B_maxturns'][sn]
        print('==', sn)
        for a in 'cv':
            for M in MS:
                print(a, M, ' | '.join(f"T{tp}: B {S[f'{a}|M{M}|T{tp}|B']['delta']:+d} C {S[f'{a}|M{M}|T{tp}|C']['delta']:+d}"
                                       f" [{S[f'{a}|M{M}|T{tp}|C']['delta_ci'][0]:+.0f},{S[f'{a}|M{M}|T{tp}|C']['delta_ci'][1]:+.0f}]"
                                       f" {100*S[f'{a}|M{M}|T{tp}|C']['time_change']:+.1f}%"
                                       f" [{100*S[f'{a}|M{M}|T{tp}|C']['time_ci'][0]:+.1f},{100*S[f'{a}|M{M}|T{tp}|C']['time_ci'][1]:+.1f}]"
                                       for tp in (8.0, 7.75, 7.5, 7.25)))
