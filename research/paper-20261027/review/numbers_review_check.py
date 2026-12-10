"""Numbers review helper for PAPER_DRAFT.md at f992be9a (4 Nov 2026, Claude reviewer). CPU only, metadata only.

Recounts episode totals, exclusion handling, the budget-counter check and a few derived numbers using only the
loaders in research/paper-20261027/runs.py and research/r21-reset-20261026/extract_runs.py, plus the committed
c1/c2 JSON and functions. Prints counts only: no patch text, thoughts, tool output, test output or commands.
Writes nothing.

  python -I research/paper-20261027/review/numbers_review_check.py     (from the workspace root)
"""
import collections
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
sys.path.insert(0, str(PAPER))
import runs as R  # noqa: E402

ex = R.ex
ROOT = R.ROOT
LATER = {
    'F2 run 1 (c32 vs v2 full54)': 'eval/dev-loop/20261030-friday/confirm-full54-c32-vs-v2/out-v1/'
                                   'kaggle-l4-ext-budgetaware-v2-vs-v2-c32/working/full54',
    'c32-7m5 pair 1': 'eval/dev-loop/20261030-friday/info23-c32-7m5-vs-v2/out-v1/'
                      'kaggle-l4-ext-budgetaware-v2-vs-v2-c32-7m5/working/full54',
    'c32-7m5 pair 2': 'eval/dev-loop/20261030-friday/info23-c32-7m5-vs-v2/out-v2/'
                      'kaggle-l4-ext-budgetaware-v2-vs-v2-c32-7m5/working/full54',
    'shell-only pair 1': 'eval/dev-loop/20261030-friday/info23-v2-shell-vs-v2/out-v1/'
                         'kaggle-l4-ext-budgetaware-v2-vs-v2-shell/working/full54',
}
V5LRFT = 'eval/dev-loop/20261018/full54-v5lrft-vs-v5l-hostedcap-r2/evidence/evidence/working/full54'


def section(t):
    print('\n== ' + t)


def main():
    # ---- 1. main runs: totals, exclusion handling, hardware split
    raw = json.loads((ROOT / 'research/r21-reset-20261026/runs_extract.json').read_text())['runs']
    excl_rows_in_extract = sum(1 for r in raw.values() for e in r['rows'] if e['task'] in R.EXCLUDED)
    allruns = R.runs()
    section('main runs (runs.py)')
    tot = collections.Counter()
    hw = collections.Counter()
    for name, r in allruns.items():
        rows = r['rows']
        n, inf = len(rows), sum(1 for e in rows if e.get('infra'))
        tr = sum(1 for e in rows if e.get('steps'))
        tot['rows'] += n
        tot['infra'] += inf
        tot['traced'] += tr
        kind = 'L4' if 'L4' in r['hw'] else 'A100'
        hw[kind + ' runs'] += 1
        hw[kind + ' episodes'] += n - inf
        print(f"{name:14s} hw={r['hw']:22s} ts={r['time_scale']:<6} rows={n:4d} infra={inf} traced={tr:4d}")
    print('runs', len(allruns), dict(tot), dict(hw))
    print('excluded-task rows present in runs_extract.json before the filter:', excl_rows_in_extract)
    print('time scales seen:', sorted({r['time_scale'] for r in allruns.values()}))
    v2_runs = sorted(n for n, r in allruns.items() if any(e['bundle'] in (R.V2, R.V2 + '-rep') for e in r['rows']))
    print('runs with a v2 arm:', len(v2_runs))

    # ---- 2. later runs
    section('later runs (runs._load_new)')
    lt = collections.Counter()
    for label, root in LATER.items():
        r = R._load_new(root, 'Kaggle 4xL4 conc2')
        rows = r['rows']
        exc = sum(1 for e in rows if e['task'] in R.EXCLUDED)
        tr = sum(1 for e in rows if e.get('steps'))
        inf = sum(1 for e in rows if e.get('infra'))
        solved = {b: sum(R.solved(e) for e in rows if e['bundle'] == b) for b in r['bundles']}
        tasks = len({e['task'] for e in rows})
        lt['rows'] += len(rows)
        lt['traced'] += tr
        print(f"{label:28s} rows={len(rows)} tasks={tasks} traced={tr} infra={inf} excluded_rows={exc} "
              f"ts={r['time_scale']} solved={solved}")
    print('later total', dict(lt))

    # ---- 3. v5l-rft run (older 28-call base)
    section('v5l-rft vs v5l (summary.json via extract_runs.load_rows)')
    cfg, rows, _ = ex.load_rows(V5LRFT)
    by = collections.defaultdict(dict)
    for (b, t), (r, gdir) in rows.items():
        by[b][t] = bool(r.get('resolved'))
    bs = sorted(by)
    for b in bs:
        print(b, 'rows', len(by[b]), 'solved', sum(by[b].values()))
    if len(bs) == 2:
        a, c = bs
        common = sorted(set(by[a]) & set(by[c]))
        w = sum(by[c][t] and not by[a][t] for t in common)
        lo = sum(by[a][t] and not by[c][t] for t in common)
        print(f'{c} vs {a}: wins {w} losses {lo} over {len(common)} tasks')
    traced = sum(1 for (b, t), (r, gdir) in rows.items() if ex.find_trace(V5LRFT, gdir, r) is not None)
    print('v5l-rft run rows', len(rows), 'with a trace file', traced, 'time_scale', cfg.get('time_scale'))

    # ---- 4. budget counter check, recounted independently of c3's is_counted rule
    section('budget counter check')
    sys.path.insert(0, str(PAPER))
    import c3_activation as C3  # noqa: E402  (functions only; main() is not called)
    c = collections.Counter()
    for name, r in allruns.items():
        for e in r['rows']:
            if not e.get('steps'):
                continue
            n = 0
            for s in e['steps']:
                if not s.get('fn'):
                    continue
                cnt = C3.is_counted(s)
                if cnt:
                    n += 1
                u = s.get('used')
                if u is None:
                    continue
                c['warnings_total'] += 1
                if cnt:
                    c['warning_on_counted_step'] += 1
                    c['match' if u == n else 'mismatch'] += 1
                else:
                    c['warning_on_uncounted_step'] += 1
                    c['uncounted_used_eq_n'] += (u == n)
                if s.get('fn') == 'run_skill_script' and cnt and not s.get('cnt'):
                    c['skill_calls_added_by_c3_rule'] += 1
                if cnt and not s.get('cnt'):
                    c['counted_only_by_c3_rule'] += 1
    # the same check with extract_runs' plain `cnt` (no run_skill_script rule)
    c2_ = collections.Counter()
    for name, r in allruns.items():
        for e in r['rows']:
            n = 0
            for s in e.get('steps') or []:
                if not s.get('fn'):
                    continue
                if s.get('cnt'):
                    n += 1
                if s.get('cnt') and s.get('used') is not None:
                    c2_['match' if s['used'] == n else 'mismatch'] += 1
    print(dict(c))
    print('plain extract_runs cnt only:', dict(c2_))

    # ---- 5. stated budget: cproof32 (prompt says 32) episodes at <= 28 counted calls
    section('stated-budget control')
    for name, r in allruns.items():
        for b in sorted({e['bundle'] for e in r['rows']}):
            if b in ('v2-cproof32',):
                tr = [e for e in r['rows'] if e['bundle'] == b and e.get('steps')]
                print(name, b, 'traced', len(tr), 'counted<=28', sum(C3.counted(e) <= 28 for e in tr))

    # ---- 6. c32 traced wins that end after 7.5/8 of the cap (FRONTIER bottom line 2)
    section('c32 late wins (traced runs r3, r4)')
    for name in ('c32_r3', 'c32_r4'):
        r = allruns[name]
        cap = 8 * 60 * r['time_scale']
        rows = {(e['bundle'], e['task']): e for e in r['rows'] if not e.get('infra')}
        wins = [t for (b, t) in rows if b == 'v2-c32' and (R.V2, t) in rows
                and R.solved(rows[(b, t)]) and not R.solved(rows[(R.V2, t)])]
        late = 0
        for t in wins:
            e = rows[('v2-c32', t)]
            ends = [x for s in e.get('steps') or [] for x in (s.get('t'), s.get('to')) if x is not None]
            span = (max(ends) - float(e.get('t0') or 0)) if ends else None
            late += span is not None and span > 7.5 / 8 * cap
        print(name, 'wins', len(wins), 'ending after 7.5/8 of cap', late, 'cap_s', cap)

    # ---- 7. v2 full54 counts including F2 run 1
    section('v2 full54 counts')
    c1 = json.loads((PAPER / 'c1_power.json').read_text())
    vals = [x['solved'] for x in c1['v2_full54_counts']['runs']]
    f2 = R._load_new(LATER['F2 run 1 (c32 vs v2 full54)'], 'Kaggle 4xL4 conc2')
    v2f2 = sum(R.solved(e) for e in f2['rows'] if e['bundle'] == R.V2)
    allv = vals + [v2f2]
    mean = sum(allv) / len(allv)
    sd = math.sqrt(sum((x - mean) ** 2 for x in allv) / (len(allv) - 1))
    print('c1 nine:', vals, 'with F2 run 1:', allv, 'mean', round(mean, 2), 'sd', round(sd, 2))

    # ---- 8. what +2/54 on the bench does to the expected private score under c2's main model
    section('+2/54 -> private score (c2 main model)')
    import c1_power as C1  # noqa: E402
    import c2_maxofn as C2  # noqa: E402
    p = {k: v['p'] for k, v in c1['per_task'].items()}
    d = C1.solve_shift(p, 2)
    base = list(p.values())
    shift, _ = C2.fit_shift(base, 0.0, False)
    for label, bb in (('v2', base), ('v2 + bench +2/54', [C1.logistic(math.log(x / (1 - x)) + d) for x in base])):
        dp = C2.draw_dist(bb, shift, 0.0, C2.N_PRIVATE, False)
        b1 = sum(k * v for k, v in enumerate(dp)) / 62
        b2 = sum(C2.best_of(dp, 2)[1:]) / 62
        print(f'{label:18s} logit shift on bench {0 if bb is base else round(d, 3)}  hosted shift {shift}  '
              f'private single-draw mean {b1:.4f}  better-of-2 {b2:.4f}')
    print('naive 2/54 =', round(2 / 54, 4), ' 2/62 =', round(2 / 62, 4))

    # ---- 9. two-phase run: every arm against every v2 arm (open item 6a)
    section('twophase arms (swing20)')
    r = allruns['twophase']
    rows = {(e['bundle'], e['task']): e for e in r['rows'] if not e.get('infra')}
    arms = sorted({b for b, _ in rows})
    tasks = sorted({t for _, t in rows})
    tot2 = {b: sum(R.solved(rows[(b, t)]) for t in tasks if (b, t) in rows) for b in arms}
    print('solved per arm on', len(tasks), 'tasks:', tot2)
    for cand in ('v2-2phase', 'v2-2phase-rep'):
        for ctrl in (R.V2, R.V2 + '-rep'):
            common = [t for t in tasks if (cand, t) in rows and (ctrl, t) in rows]
            w = sum(R.solved(rows[(cand, t)]) and not R.solved(rows[(ctrl, t)]) for t in common)
            lo = sum(R.solved(rows[(ctrl, t)]) and not R.solved(rows[(cand, t)]) for t in common)
            print(f'{cand:14s} vs {ctrl:24s} net {w - lo:+d} ({w}W/{lo}L, {len(common)} tasks)')

    # ---- 10. excluded ids in the older runs that c3_activation.py part 1 reads (task ids only)
    section('excluded ids in c3 part-1 runs')
    for d in ('20261008-2259-ts25-h0213-bf-counter-dev24', '20261008-2157-ts25-h0213-budgetfit-dev24',
              '20261009-0004-ts25-h0213-budgetfit-fresh63-p1', '20261009-0058-ts25-h0213-budgetfit-fresh63-p2',
              '20261009-0157-ts25-h0213-budgetfit-fresh63-p3', '20261009-0306-ts25-h0213-bf-graphfirst-dev8',
              '20261009-0245-ts25-h0213-bf-tools22-dev8', '20261009-0334-ts25-h0213-bf-tools22-coinflip8'):
        n = e = 0
        for f in sorted((ROOT / 'eval/dev-loop' / d).glob('*/task_results.jsonl')):
            for line in f.read_text(encoding='utf-8').splitlines():
                if line.strip():
                    n += 1
                    e += json.loads(line).get('instance_id') in R.EXCLUDED
        print(f'{d:48s} rows {n:3d} excluded ids {e}')
    for d in ('20261008-2227-bench12-counter-vs-budgetfit', '20261008-2257-bench13-graph10-vs-budgetfit'):
        rs = json.loads((ROOT / 'eval/kaggle-bench' / d / 'bench/summary.json').read_text(encoding='utf-8'))['runs']
        print(f'{d:48s} rows {len(rs):3d} excluded ids {sum(r.get("task") in R.EXCLUDED for r in rs)}')
    panels = {'full54 (c1 FULL54)': C1.FULL54,
              'info23': json.loads((ROOT / 'eval/dev-loop/20261030-friday/info23-v2-shell-vs-v2/dataset/queue.json')
                                   .read_text())['configs']['full54']['tasks']}
    for k, v in panels.items():
        print(k, 'tasks', len(v), 'excluded ids in panel', len(set(v) & R.EXCLUDED),
              'repos', sorted({t.rsplit('_', 1)[0] for t in v}))
    print('excluded ids by repo', sorted(collections.Counter(t.rsplit('_', 1)[0] for t in R.EXCLUDED).items()))


if __name__ == '__main__':
    main()
