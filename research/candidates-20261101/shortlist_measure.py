"""Measurements behind SHORTLIST_2026-11-01.md (1 Nov 2026, Claude). Metadata only: token counts, call shapes,
argument keys and output lengths. Never prints patch text, thoughts, tool output or test output.

Traced v2 and c32 episodes in research/r21-reset-20261026/runs_extract.json, excluded task ids dropped. Measures:
  growth   what fills the context between compactions (fit of prompt-token growth per step)
  multi    steps carrying more than one tool call
  reads    read_file argument shapes and output sizes, re-reads of a file
  compact  compactions per episode under read-size rules, replayed on the uncompacted growth path
  precheck python -c / python script calls before the first source edit, and their within-task link to solving

  python -I research/candidates-20261101/shortlist_measure.py   -> shortlist_measure.json beside this script
"""
import json
from collections import Counter, defaultdict
from pathlib import Path
import statistics as st
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'research/r21-reset-20261026'))
import extract_runs as ex  # noqa: E402

RUNS = json.loads((ROOT / 'research/r21-reset-20261026/runs_extract.json').read_text())['runs']
EXCL = set(json.loads((ROOT / 'experiments/process-v1/policy.json').read_text())['excluded_task_ids'])
ARMS = ('ext-budgetaware-v2', 'v2-c32')
THRESH = 14336  # scoring path's compaction token_threshold (bench_main_gemma.py, HARNESS_README 7.2)
RETAINED = 6000  # rough context left after a compaction, for counting later ones
TPC = 0.31  # prompt tokens per tool-output char, from the growth fit below
RULES = {
    'as run': lambda a, oc: oc,
    'reads without end_line cut to 1,700 chars (the ranged-read mean)': lambda a, oc: min(oc, 1700) if a.get('end_line') is None else oc,
    'every read <= 60 lines (~3,300 chars)': lambda a, oc: min(oc, 3300),
    'every read <= 40 lines (~2,200 chars)': lambda a, oc: min(oc, 2200),
}


def obs_len(s):
    ob = s.get('observation') or {}
    return len(ob.get('content') or '') if isinstance(ob, dict) else 0


def pctl(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * (len(v) - 1) + 0.5))] if v else None


def lstsq(X, Y):
    n = len(X[0])
    A = [[sum(x[i] * x[j] for x in X) for j in range(n)] + [sum(x[i] * y for x, y in zip(X, Y))] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(A[r][c]))
        A[c], A[p] = A[p], A[c]
        for r in range(n):
            if r != c:
                f = A[r][c] / A[c][c]
                A[r] = [a - f * b for a, b in zip(A[r], A[c])]
    return [A[i][n] / A[i][i] for i in range(n)]


def episodes():
    for name, run in RUNS.items():
        if not run['n_traced']:
            continue
        _, rows, _ = ex.load_rows(run['root'])
        for (b, t), (r, g) in rows.items():
            if b not in ARMS or t in EXCL:
                continue
            p = ex.find_trace(run['root'], g, r)
            if p is None:
                continue
            raw = [s for s in json.loads(Path(p).read_text(encoding='utf-8')).get('steps', []) if s.get('metrics')]
            _, parsed = ex.parse_trace(p)
            yield name, b, t, r, raw, parsed


def main():
    X, Y = [], []
    multi = Counter()
    obs_tool = defaultdict(lambda: [0, 0])
    shapes = defaultdict(list)
    spans = []
    per_ep = []
    comp = {k: {'compactions': [], 'never': 0, 'first_at': []} for k in RULES}
    pre_by_task = defaultdict(list)
    read_by_task = defaultdict(list)
    n = 0
    for run, b, t, r, raw, parsed in episodes():
        n += 1
        res = bool(r.get('resolved'))
        pts = [s['metrics'].get('prompt_tokens') or 0 for s in raw]
        reads, read_chars, rereads, seen = 0, 0, 0, Counter()
        for i, s in enumerate(raw):
            tcs = s.get('tool_calls') or []
            multi[len(tcs)] += 1
            oc = obs_len(s)
            fn = tcs[0].get('function_name') if tcs else None
            if fn:
                key = fn
                if fn == 'run_command':
                    key = 'run_command:' + ex.cmd_meta((tcs[0].get('arguments') or {}).get('command'))[0]
                obs_tool[key][0] += oc
                obs_tool[key][1] += 1
            if fn == 'read_file':
                a = tcs[0].get('arguments') or {}
                hs, he = a.get('start_line') is not None, a.get('end_line') is not None
                shapes['start and end' if hs and he else 'start only' if hs else 'end only' if he else 'neither'].append(oc)
                if hs and he:
                    try:
                        spans.append(int(a['end_line']) - int(a['start_line']) + 1)
                    except (TypeError, ValueError):
                        pass
                fp = str(a.get('filepath') or '')
                reads += 1
                read_chars += oc
                rereads += seen[fp] > 0
                seen[fp] += 1
            if i + 1 < len(raw) and pts[i + 1] >= pts[i]:
                X.append((len(s.get('message') or ''), sum(ex.args_chars(tc.get('arguments')) for tc in tcs), oc, 1.0))
                Y.append(pts[i + 1] - pts[i])
        read_by_task[(b, t)].append((read_chars, res))
        per_ep.append({'arm': b, 'resolved': res, 'reads': reads, 'read_chars': read_chars, 'rereads': rereads,
                       'compactions': sum(pts[i] < pts[i - 1] for i in range(1, len(pts)))})
        if len(pts) >= 2:
            U = [pts[0]]
            for i in range(1, len(pts)):
                d = pts[i] - pts[i - 1]
                U.append(U[-1] + (d if d >= 0 else 0))
            for k, f in RULES.items():
                cut, path = 0.0, []
                for i, s in enumerate(raw):
                    path.append(U[i] - cut)
                    tcs = s.get('tool_calls') or []
                    if tcs and tcs[0].get('function_name') == 'read_file':
                        oc = obs_len(s)
                        cut += (oc - f(tcs[0].get('arguments') or {}, oc)) * TPC
                peak = max(path)
                comp[k]['compactions'].append(0 if peak < THRESH else 1 + int((peak - THRESH) // (THRESH - RETAINED)))
                first = next((i for i, v in enumerate(path) if v >= THRESH), None)
                comp[k]['never'] += first is None
                comp[k]['first_at'].append((first if first is not None else len(path)) / len(path))
        if b == 'ext-budgetaware-v2':
            pre, edited = 0, False
            for s in parsed:
                if s['fn'] in ('edit_file', 'write_file') and s['st'] not in ('error', 'adk_error'):
                    edited = True
                if s['fn'] == 'run_command' and s.get('cc') in ('shell_edit', 'python_heredoc_edit') and s.get('ec') == 0:
                    edited = True
                if not edited and s['fn'] == 'run_command' and s.get('cc') in ('python_inline', 'python_script'):
                    pre += 1
            pre_by_task[t].append((pre, res, r.get('tool_calls') or 0))

    coef = lstsq(X, Y)
    parts = [sum(x[j] for x in X) * coef[j] for j in range(3)] + [coef[3] * len(X)]
    tot_obs = sum(v[0] for v in obs_tool.values())
    tot_read = sum(sum(v) for v in shapes.values())
    pre_all = [p for g in pre_by_task.values() for p, _, _ in g]
    within = []
    for g in pre_by_task.values():
        if 0 < sum(r for _, r, _ in g) < len(g):
            a = [r for p, r, _ in g if p > 0]
            c = [r for p, r, _ in g if p == 0]
            if a and c:
                within.append(st.mean(a) - st.mean(c))

    read_within = []
    for (arm, _), g in read_by_task.items():
        if arm == 'ext-budgetaware-v2' and len(g) >= 4 and 0 < sum(r for _, r in g) < len(g):
            med = st.median(c for c, _ in g)
            lo = [r for c, r in g if c <= med]
            hi = [r for c, r in g if c > med]
            if lo and hi:
                read_within.append(st.mean(lo) - st.mean(hi))

    def ep_summary(arm, res):
        g = [e for e in per_ep if e['arm'] == arm and e['resolved'] == res]
        return {'episodes': len(g), **{k: round(st.mean(e[k] for e in g), 2) for k in
                                         ('reads', 'read_chars', 'rereads', 'compactions')}}

    out = {
        'episodes': n, 'arms': list(ARMS), 'excluded_task_ids_dropped': len(EXCL),
        'growth': {'steps_fitted': len(Y),
                   'tokens_per_char': {'thought': round(coef[0], 4), 'arguments': round(coef[1], 4),
                                       'tool_output': round(coef[2], 4)}, 'per_step_constant': round(coef[3], 1),
                   'share': {k: round(v / sum(parts), 3) for k, v in
                             zip(('thought', 'arguments', 'tool_output', 'constant'), parts)}},
        'multi_call_steps': {str(k): v for k, v in sorted(multi.items())},
        'tool_output_share': {k: round(v[0] / tot_obs, 3) for k, v in
                              sorted(obs_tool.items(), key=lambda kv: -kv[1][0]) if v[0] / tot_obs >= 0.01},
        'reads': {'by_shape': {k: {'calls': len(v), 'mean_chars': round(st.mean(v)), 'share_of_read_chars':
                                   round(sum(v) / tot_read, 3)} for k, v in shapes.items()},
                  'requested_span_lines': {'p50': pctl(spans, 0.5), 'p90': pctl(spans, 0.9),
                                           'share_over_60': round(sum(s > 60 for s in spans) / len(spans), 3)},
                  'v2_within_task_solve_rate_low_minus_high_read_chars': {
                      'difference': round(st.mean(read_within), 3), 'tasks': len(read_within),
                      'rule': 'tasks with >= 4 v2 episodes, solved sometimes; split at the task median'},
                  'per_episode': {f'{a} {"resolved" if r else "unresolved"}': ep_summary(a, r)
                                  for a in ARMS for r in (True, False)}},
        'compaction_replay': {'method': f'uncompacted growth path; threshold {THRESH}; later compactions every '
                                        f'{THRESH - RETAINED} tokens; tool output at {TPC} tokens per char; assumes '
                                        'full compliance and no extra calls',
                              **{k: {'compactions_per_episode': round(st.mean(v['compactions']), 2),
                                     'episodes_never_compacting': v['never'],
                                     'first_compaction_at_share_of_steps': round(st.mean(v['first_at']), 2)}
                                 for k, v in comp.items()}},
        'precheck_v2': {'episodes': len(pre_all), 'mean_calls_before_first_edit': round(st.mean(pre_all), 2),
                        'share_with_1_or_more': round(sum(p > 0 for p in pre_all) / len(pre_all), 2),
                        'share_with_2_or_more': round(sum(p > 1 for p in pre_all) / len(pre_all), 2),
                        'within_task_solve_rate_with_minus_without': round(st.mean(within), 3),
                        'tasks_in_within_task_comparison': len(within)},
    }
    (HERE / 'shortlist_measure.json').write_text(json.dumps(out, indent=2), encoding='utf-8')
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
