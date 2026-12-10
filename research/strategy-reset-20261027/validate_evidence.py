"""Tuesday 2026-10-27 CPU-only forensic validation script.

Validates:
1. Step-level structural metadata of the completed 20-task Kaggle 4xL4 screen:
   eval/dev-loop/20261026-c32-7m/kaggle-l4/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32-7m/working/full54
2. Pre-result reconciliation audit vs actual screen outcome on the 5 LATE_EDIT tasks and 5 STABLE tasks.
3. Episode-level and turn-position solve-risk audit of thinking_budget (3072, 2048, 1024, 512)
   across solved vs unsolved episodes (before vs after last source edit), plus notes_think (v2-think2048) forensics.
4. Expiring Kaggle GPU quota math (6.78h remaining before Fri 30 Oct 18:00 MDT reset vs 4.11h swing20 cost).

Strict metadata-only: never reads or prints patch text, test output, thoughts, or tool output.
"""
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'research/r21-reset-20261026'))
import extract_runs as ex  # noqa: E402
import analyze as A        # noqa: E402

SCREEN_ROOT = 'eval/dev-loop/20261026-c32-7m/kaggle-l4/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32-7m/working/full54'
STABLE = ['pvlib_1224', 'pvlib_1589', 'sqlfluff_2419', 'sqlfluff_2573', 'sqlfluff_4753']
LATE_EDIT = ['marshmallow_1810', 'pvlib_1154', 'pvlib_1193', 'pydicom_965', 'sqlfluff_4834']
PANEL = ['pydicom_1000', 'marshmallow_1702', 'pvlib_1154', 'marshmallow_1810', 'pydicom_1050', 'pvlib_1165', 'pvlib_1193',
         'sqlfluff_2998', 'pydicom_800', 'pvlib_1349', 'pvlib_1606', 'sqlfluff_4151', 'pvlib_1707', 'pydicom_965',
         'sqlfluff_4834'] + STABLE


def is_source_edit(s):
    fn = s.get('fn')
    if fn in ('edit_file', 'write_file'):
        return s.get('st') != 'error'
    if fn == 'run_command' and s.get('cc') in ('python_heredoc_edit', 'shell_edit'):
        return s.get('st') != 'error'
    return False


def summarize_episode(rec, cap_s):
    t0 = rec.get('t0') or 0.0
    steps = rec.get('steps') or []
    times = [x for s in steps for x in (s.get('t'), s.get('to')) if x is not None]
    span = (max(times) - t0) if times else 0.0
    tout = rec.get('err') == 'time_cap'
    agent_s = cap_s if tout else span

    counted_idx = 0
    adk_errors = 0
    edit_errors = 0
    edit_ok = 0
    write_ok = 0
    shell_edits = 0
    submit_count = 0
    last_edit_s = None
    last_edit_call_num = None
    first_edit_s = None
    first_edit_call_num = None
    calls_29_32 = []
    edits_29_32 = 0
    pytest_calls = 0

    for s in steps:
        fn = s.get('fn')
        st = s.get('st')
        cnt = s.get('cnt')
        to_rel = ((s.get('to') if s.get('to') is not None else (s.get('t') or t0)) - t0)
        t_rel = ((s.get('t') or t0) - t0)
        if st == 'adk_error':
            adk_errors += 1
        if fn == 'submit_patch':
            submit_count += 1
        if cnt or cnt is None:
            counted_idx += 1
            if fn == 'edit_file':
                if st == 'error':
                    edit_errors += 1
                else:
                    edit_ok += 1
            elif fn == 'write_file' and st != 'error':
                write_ok += 1
            elif fn == 'run_command':
                if (s.get('cc') or '').startswith('pytest'):
                    pytest_calls += 1
                if s.get('cc') in ('python_heredoc_edit', 'shell_edit') and st != 'error':
                    shell_edits += 1
            if is_source_edit(s):
                last_edit_s = round(min(to_rel, agent_s), 1)
                last_edit_call_num = counted_idx
                if first_edit_s is None:
                    first_edit_s = round(t_rel, 1)
                    first_edit_call_num = counted_idx
                if counted_idx >= 29:
                    edits_29_32 += 1
            if counted_idx >= 29:
                calls_29_32.append({
                    'k': counted_idx,
                    'fn': fn,
                    'cc': s.get('cc'),
                    'sk': s.get('sk'),
                    'st': st,
                    't_s': round(t_rel, 1),
                    'to_s': round(min(to_rel, agent_s), 1),
                    'is_edit': is_source_edit(s),
                })

    llm_calls = A.calls_of(rec)
    compactions = 0
    prev_pt = None
    for c in llm_calls:
        if prev_pt and c.get('pt') and c['pt'] < 0.8 * prev_pt:
            compactions += 1
        if c.get('pt'):
            prev_pt = c['pt']

    return {
        'resolved': rec['resolved'],
        'err': rec['err'],
        'dur_s': round(rec['dur'] or 0.0, 1),
        'agent_s': round(agent_s, 1),
        'span_s': round(span, 1),
        'counted_calls': counted_idx,
        'summary_tool_calls': rec.get('tool_calls'),
        'llm_turns': len(llm_calls),
        'adk_errors': adk_errors,
        'edit_ok': edit_ok,
        'edit_errors': edit_errors,
        'write_ok': write_ok,
        'shell_edits': shell_edits,
        'pytest_calls': pytest_calls,
        'submit_count': submit_count,
        'patch_chars': rec.get('patch_chars') or 0,
        'first_edit_s': first_edit_s,
        'first_edit_call': first_edit_call_num,
        'last_edit_s': last_edit_s,
        'last_edit_call': last_edit_call_num,
        'used_gt_28': counted_idx > 28,
        'edits_29_32': edits_29_32,
        'calls_29_32': calls_29_32,
        'compactions': compactions,
        'completion_tokens': sum(c['ct'] for c in llm_calls),
    }


def analyze_c32_7m_screen():
    cfg, raw, sources = ex.load_rows(SCREEN_ROOT)
    scale = float(cfg.get('time_scale') or 0.75)
    caps = {'ext-budgetaware-v2': 8 * 60 * scale, 'v2-c32-7m': 7 * 60 * scale}
    rows = {}
    for (bundle, task), (r, gdir) in raw.items():
        rec = {
            'bundle': bundle, 'task': task, 'resolved': bool(r.get('resolved')),
            'err': ex.err_cat(r.get('error_message')), 'dur': r.get('duration_seconds'),
            'tool_calls': r.get('tool_calls'), 'llm_calls': r.get('total_llm_calls'),
            'exit': r.get('test_exit_code'), 'patch_chars': r.get('patch_chars'),
        }
        tp = ex.find_trace(SCREEN_ROOT, gdir, r)
        if tp is not None:
            rec['t0'], rec['steps'] = ex.parse_trace(tp)
        rows[(bundle, task)] = rec

    per_task = {}
    wins, losses, ties_solved, ties_unsolved = [], [], [], []
    for t in PANEL:
        v2 = summarize_episode(rows[('ext-budgetaware-v2', t)], caps['ext-budgetaware-v2'])
        c7 = summarize_episode(rows[('v2-c32-7m', t)], caps['v2-c32-7m'])
        if c7['resolved'] and not v2['resolved']:
            outcome = 'c32-7m_WIN'
            wins.append(t)
        elif v2['resolved'] and not c7['resolved']:
            outcome = 'c32-7m_LOSS'
            losses.append(t)
        elif v2['resolved'] and c7['resolved']:
            outcome = 'BOTH_SOLVED'
            ties_solved.append(t)
        else:
            outcome = 'BOTH_UNSOLVED'
            ties_unsolved.append(t)
        per_task[t] = {
            'outcome': outcome,
            'is_stable': t in STABLE,
            'is_late_edit': t in LATE_EDIT,
            'v2': v2,
            'c32_7m': c7,
            'agent_s_diff': round(c7['agent_s'] - v2['agent_s'], 1),
        }

    # Aggregate statistics by arm
    arm_agg = {}
    for arm in ('ext-budgetaware-v2', 'v2-c32-7m'):
        key = 'v2' if arm == 'ext-budgetaware-v2' else 'c32_7m'
        eps = [per_task[t][key] for t in PANEL]
        solved_eps = [e for e in eps if e['resolved']]
        arm_agg[arm] = {
            'solved': len(solved_eps),
            'time_capped': sum(1 for e in eps if e['err'] == 'time_cap'),
            'call_capped': sum(1 for e in eps if e['err'] == 'call_cap'),
            'agent_s_sum': round(sum(e['agent_s'] for e in eps), 1),
            'dur_s_sum': round(sum(e['dur_s'] for e in eps), 1),
            'mean_counted_calls': round(sum(e['counted_calls'] for e in eps) / len(eps), 2),
            'mean_llm_turns': round(sum(e['llm_turns'] for e in eps) / len(eps), 2),
            'total_adk_errors': sum(e['adk_errors'] for e in eps),
            'episodes_with_adk_errors': sum(1 for e in eps if e['adk_errors'] > 0),
            'total_edit_errors': sum(e['edit_errors'] for e in eps),
            'episodes_gt_28_calls': sum(1 for e in eps if e['used_gt_28']),
            'solved_gt_28_calls': sum(1 for e in solved_eps if e['used_gt_28']),
            'solved_with_edits_29_32': sum(1 for e in solved_eps if e['edits_29_32'] > 0),
            'unsolved_no_patch': sum(1 for e in eps if not e['resolved'] and e['patch_chars'] == 0),
            'unsolved_wrong_patch': sum(1 for e in eps if not e['resolved'] and e['patch_chars'] > 0),
            'completion_tokens_sum': sum(e['completion_tokens'] for e in eps),
            'compactions_sum': sum(e['compactions'] for e in eps),
        }

    return {
        'caps_s': caps,
        'arm_summary': arm_agg,
        'wins': wins,
        'losses': losses,
        'ties_solved': ties_solved,
        'ties_unsolved': ties_unsolved,
        'per_task': per_task,
    }


def calls_with_timing(r):
    """Like A.calls_of(r), but also records call index (1-based), step elapsed_s, and whether it is <= last_edit_s."""
    t0 = r.get('t0') or 0.0
    steps = r.get('steps') or []
    last_edit_t = None
    for s in steps:
        if is_source_edit(s):
            to = s.get('to') if s.get('to') is not None else s.get('t')
            if to is not None:
                last_edit_t = to - t0

    calls, prev_t = [], t0
    cur = None
    idx = 0
    for s in steps:
        if s['src'] == 'system':
            prev_t = s['t'] if s['t'] is not None else prev_t
            cur = None
            continue
        if s['ct'] is not None:
            idx += 1
            t_rel = (s['t'] - t0) if s['t'] is not None else None
            cur = {
                'idx': idx,
                't_s': round(t_rel, 1) if t_rel is not None else None,
                'ct': s['ct'],
                'pt': s['pt'],
                'th': s['mc'] if s['et'] == 'thinking' else 0,
                'vis': s['mc'] if s['et'] in ('final', 'text') else 0,
                'ac': s['ac'],
                'ntc': s['ntc'],
                'fn': s.get('fn'),
                'gap': (s['t'] - prev_t) if s['t'] is not None else None,
                'before_or_at_last_edit': (
                    True if (last_edit_t is not None and t_rel is not None and t_rel <= last_edit_t + 1e-6)
                    else False
                ),
            }
            calls.append(cur)
        elif cur is not None:
            if s['et'] in ('final', 'text'):
                cur['vis'] += s['mc']
            cur['ac'] += s['ac']
            cur['ntc'] += s['ntc']
            if cur.get('fn') is None and s.get('fn') is not None:
                cur['fn'] = s.get('fn')
        prev_t = max(x for x in (s['t'], s['to'], prev_t) if x is not None)
    return calls, last_edit_t


def analyze_thinking_budget():
    """Episode-level and phase-level solve-risk analysis for thinking_budget 3072, 2048, 1024, 512."""
    groups = {
        'v2': lambda nm, b: b in (A.V2, A.V2REP),
        'c32': lambda nm, b: b == 'v2-c32',
    }
    out = {}
    for g, flt in groups.items():
        all_calls = []
        ep_records = []
        for nm, run, r in A.arm_rows(flt):
            cs, last_edit_t = calls_with_timing(r)
            ep_records.append((nm, run, r, cs, last_edit_t))
            for c in cs:
                c['run'] = nm
                c['row'] = r
                all_calls.append(c)

        _, bA, v, ctc, _ = A.lstsq(
            [[c['th'], c['ac'], c['vis'], c['ntc'], 1.0] for c in all_calls],
            [c['ct'] for c in all_calls]
        )
        for c in all_calls:
            c['ub'] = max(0.0, c['ct'] - bA * c['ac'] - ctc * c['ntc'] - v * c['vis'])

        solved_eps = [x for x in ep_records if x[2]['resolved']]
        unsolved_eps = [x for x in ep_records if not x[2]['resolved']]
        solved_calls = [c for c in all_calls if c['row']['resolved']]
        unsolved_calls = [c for c in all_calls if not c['row']['resolved']]

        budgets_summary = {}
        for B in (3072, 2048, 1536, 1024, 512):
            sol_any = sum(1 for _, _, r, cs, _ in solved_eps if any(c['ub'] > B for c in cs))
            sol_pre_edit = sum(
                1 for _, _, r, cs, _ in solved_eps
                if any(c['ub'] > B and c['before_or_at_last_edit'] for c in cs)
            )
            sol_post_edit_only = sol_any - sol_pre_edit
            unsol_any = sum(1 for _, _, r, cs, _ in unsolved_eps if any(c['ub'] > B for c in cs))

            sol_calls_over = [c for c in solved_calls if c['ub'] > B]
            unsol_calls_over = [c for c in unsolved_calls if c['ub'] > B]

            # Turn position breakdown for solved calls over budget
            turn_buckets = Counter()
            for c in sol_calls_over:
                idx = c['idx']
                if idx == 1:
                    turn_buckets['turn_1_initial_plan'] += 1
                elif idx <= 5:
                    turn_buckets['turns_2_to_5_localization'] += 1
                elif idx <= 15:
                    turn_buckets['turns_6_to_15_synthesis_or_edit'] += 1
                else:
                    turn_buckets['turns_16_plus_late_recovery'] += 1

            # Swing20 tasks with solved pre-edit thought_ub > B
            swing20_tasks_hit = sorted({
                r['task'] for _, _, r, cs, _ in solved_eps
                if r['task'] in PANEL and any(c['ub'] > B and c['before_or_at_last_edit'] for c in cs)
            })

            budgets_summary[f'budget_{B}'] = {
                'solved_episodes_total': len(solved_eps),
                'solved_episodes_any_call_over': sol_any,
                'solved_episodes_any_call_over_pct': round(100 * sol_any / len(solved_eps), 1),
                'solved_episodes_pre_edit_call_over': sol_pre_edit,
                'solved_episodes_pre_edit_call_over_pct': round(100 * sol_pre_edit / len(solved_eps), 1),
                'solved_episodes_post_edit_only_over': sol_post_edit_only,
                'unsolved_episodes_total': len(unsolved_eps),
                'unsolved_episodes_any_call_over': unsol_any,
                'unsolved_episodes_any_call_over_pct': round(100 * unsol_any / len(unsolved_eps), 1),
                'solved_calls_over': len(sol_calls_over),
                'solved_calls_over_pct': round(100 * len(sol_calls_over) / len(solved_calls), 2),
                'unsolved_calls_over': len(unsol_calls_over),
                'unsolved_calls_over_pct': round(100 * len(unsol_calls_over) / len(unsolved_calls), 2),
                'solved_over_turn_buckets': dict(turn_buckets),
                'swing20_solved_tasks_with_pre_edit_over': swing20_tasks_hit,
            }
        out[g] = {
            'episodes': len(ep_records),
            'solved_episodes': len(solved_eps),
            'unsolved_episodes': len(unsolved_eps),
            'total_calls': len(all_calls),
            'solved_calls': len(solved_calls),
            'unsolved_calls': len(unsolved_calls),
            'budgets': budgets_summary,
        }

    # Also inspect notes_think (v2 vs v2-rep vs v2-think2048) task by task
    nt_run = A.RUNS['notes_think']
    nt_cap = A.cap_of(nt_run, A.V2)
    nt_by_task = defaultdict(dict)
    nt_calls_all = []
    for r in nt_run['rows']:
        if 'steps' in r and r['bundle'] in (A.V2, A.V2REP, 'v2-think2048'):
            cs = A.calls_of(r)
            r['_nt_cs'] = cs
            for c in cs:
                nt_calls_all.append(c)
    _, nbA, nv, nctc, _ = A.lstsq(
        [[c['th'], c['ac'], c['vis'], c['ntc'], 1.0] for c in nt_calls_all],
        [c['ct'] for c in nt_calls_all]
    )
    for r in nt_run['rows']:
        if 'steps' in r and r['bundle'] in (A.V2, A.V2REP, 'v2-think2048'):
            ep = A.episode(r, nt_cap)
            cs = r['_nt_cs']
            for c in cs:
                c['ub'] = max(0.0, c['ct'] - nbA * c['ac'] - nctc * c['ntc'] - nv * c['vis'])
            nt_by_task[r['task']][r['bundle']] = {
                'resolved': r['resolved'],
                'err': r['err'],
                'agent_s': round(ep['agent'], 1),
                'counted_calls': ep['n'],
                'llm_turns': len(cs),
                'ct_sum': sum(c['ct'] for c in cs),
                'th_chars_sum': sum(c['th'] for c in cs),
                'vis_chars_sum': sum(c['vis'] for c in cs),
                'max_ub': round(max((c['ub'] for c in cs), default=0)),
                'calls_ub_gt_2048': sum(1 for c in cs if c['ub'] > 2048),
            }
    v2_t2048_wins = [t for t, d in nt_by_task.items() if d['v2-think2048']['resolved'] and not d[A.V2]['resolved']]
    v2_t2048_losses = [t for t, d in nt_by_task.items() if d[A.V2]['resolved'] and not d['v2-think2048']['resolved']]
    tasks_v2_gt_2048 = [t for t, d in sorted(nt_by_task.items()) if d[A.V2]['calls_ub_gt_2048'] > 0]
    out['notes_think_forensics'] = {
        'n_tasks': len(nt_by_task),
        'v2_think2048_vs_v2_wins': v2_t2048_wins,
        'v2_think2048_vs_v2_losses': v2_t2048_losses,
        'tasks_where_v2_exceeded_2048': {
            t: {
                'v2_sol': nt_by_task[t][A.V2]['resolved'],
                'v2_rep_sol': nt_by_task[t][A.V2REP]['resolved'],
                't2048_sol': nt_by_task[t]['v2-think2048']['resolved'],
                'v2_max_ub': nt_by_task[t][A.V2]['max_ub'],
                't2048_max_ub': nt_by_task[t]['v2-think2048']['max_ub'],
                'v2_agent_s': nt_by_task[t][A.V2]['agent_s'],
                't2048_agent_s': nt_by_task[t]['v2-think2048']['agent_s'],
            }
            for t in tasks_v2_gt_2048
        },
        'loss_tasks_detail': {
            t: {
                'v2_sol': nt_by_task[t][A.V2]['resolved'],
                'v2_rep_sol': nt_by_task[t][A.V2REP]['resolved'],
                't2048_sol': nt_by_task[t]['v2-think2048']['resolved'],
                'v2_max_ub': nt_by_task[t][A.V2]['max_ub'],
                't2048_max_ub': nt_by_task[t]['v2-think2048']['max_ub'],
            }
            for t in v2_t2048_losses
        },
        'th_chars_sum': {
            b: sum(d[b]['th_chars_sum'] for d in nt_by_task.values())
            for b in (A.V2, A.V2REP, 'v2-think2048')
        },
        'vis_chars_sum': {
            b: sum(d[b]['vis_chars_sum'] for d in nt_by_task.values())
            for b in (A.V2, A.V2REP, 'v2-think2048')
        },
        'llm_turns_sum': {
            b: sum(d[b]['llm_turns'] for d in nt_by_task.values())
            for b in (A.V2, A.V2REP, 'v2-think2048')
        },
    }
    return out


def analyze_c32_7m_thinking_and_timeouts():
    """Inspect thought tokens and turn latencies on the 20261026-c32-7m screen traces."""
    cfg, raw, _ = ex.load_rows(SCREEN_ROOT)
    scale = float(cfg.get('time_scale') or 0.75)
    caps = {'ext-budgetaware-v2': 8 * 60 * scale, 'v2-c32-7m': 7 * 60 * scale}
    rows = []
    for (bundle, task), (r, gdir) in sorted(raw.items()):
        rec = {
            'bundle': bundle, 'task': task, 'resolved': bool(r.get('resolved')),
            'err': ex.err_cat(r.get('error_message')), 'dur': r.get('duration_seconds'),
            'tool_calls': r.get('tool_calls'), 'llm_calls': r.get('total_llm_calls'),
            'exit': r.get('test_exit_code'), 'patch_chars': r.get('patch_chars'),
            'vllm_gen_tokens': (r.get('vllm_delta') or {}).get('vllm:generation_tokens_total'),
            'vllm_reqs': (r.get('vllm_delta') or {}).get('vllm:request_success_total'),
        }
        tp = ex.find_trace(SCREEN_ROOT, gdir, r)
        if tp is not None:
            rec['t0'], rec['steps'] = ex.parse_trace(tp)
        rows.append(rec)

    # Fit sec_per_token and thought_ub on the 40 episodes of this screen
    X_gap, y_gap = [], []
    all_calls = []
    for r in rows:
        cs, last_edit_t = calls_with_timing(r)
        r['_calls'] = cs
        prev = None
        for c in cs:
            c['row'] = r
            all_calls.append(c)
            if c['gap'] is not None and c['gap'] > 0:
                drop = prev is not None and prev['pt'] and c['pt'] and c['pt'] < 0.8 * prev['pt']
                if not drop:
                    X_gap.append([1.0, c['ct'], c['pt'] or 0])
                    y_gap.append(c['gap'])
            prev = c
    a_gap, b_spt, c_pt = A.lstsq(X_gap, y_gap)
    _, bA, v, ctc, _ = A.lstsq(
        [[c['th'], c['ac'], c['vis'], c['ntc'], 1.0] for c in all_calls],
        [c['ct'] for c in all_calls]
    )
    for c in all_calls:
        c['ub'] = max(0.0, c['ct'] - bA * c['ac'] - ctc * c['ntc'] - v * c['vis'])

    by_arm = {}
    for arm in ('ext-budgetaware-v2', 'v2-c32-7m'):
        arm_rows = [r for r in rows if r['bundle'] == arm]
        arm_calls = [c for r in arm_rows for c in r['_calls']]
        agent_total = sum(
            (caps[arm] if r['err'] == 'time_cap' else A.episode(r, caps[arm])['agent'])
            for r in arm_rows
        )
        budgets = {}
        for B in (3072, 2048, 1024, 512):
            ex_all = sum(max(0.0, c['ub'] - B) * b_spt for c in arm_calls)
            ex_unc = sum(max(0.0, c['ub'] - B) * b_spt for c in arm_calls if c['row']['err'] != 'time_cap')
            ex_tcap = sum(max(0.0, c['ub'] - B) * b_spt for c in arm_calls if c['row']['err'] == 'time_cap')
            sol_eps = [r for r in arm_rows if r['resolved']]
            tcap_eps = [r for r in arm_rows if r['err'] == 'time_cap']
            budgets[f'budget_{B}'] = {
                'calls_over': sum(1 for c in arm_calls if c['ub'] > B),
                'share_calls_over': round(sum(1 for c in arm_calls if c['ub'] > B) / len(arm_calls), 3),
                'ub_saved_pct_all': round(ex_all / agent_total, 4),
                'ub_saved_pct_uncapped': round(ex_unc / agent_total, 4),
                'ub_saved_s_on_timecapped_eps': round(ex_tcap, 1),
                'solved_eps_pre_edit_over': sum(
                    1 for r in sol_eps if any(c['ub'] > B and c['before_or_at_last_edit'] for c in r['_calls'])
                ),
                'timecapped_eps_with_over': sum(
                    1 for r in tcap_eps if any(c['ub'] > B for c in r['_calls'])
                ),
            }
        # Inspect the 5 time-capped episodes in each arm
        tcap_details = {}
        for r in arm_rows:
            if r['err'] == 'time_cap':
                cs = r['_calls']
                t0 = r.get('t0') or 0.0
                steps = r.get('steps') or []
                last_s = steps[-1] if steps else {}
                last_ev_s = max([x - t0 for s in steps for x in (s.get('t'), s.get('to')) if x is not None], default=0.0)
                unrecorded_tail_s = round(caps[arm] - last_ev_s, 1)
                tcap_details[r['task']] = {
                    'llm_turns': len(cs),
                    'counted_calls': r['tool_calls'],
                    'patch_chars': r['patch_chars'] or 0,
                    'last_event_s': round(last_ev_s, 1),
                    'killed_in_flight_tail_s': unrecorded_tail_s,
                    'last_step_fn': last_s.get('fn'),
                    'last_step_has_obs': last_s.get('to') is not None,
                    'vllm_window_gen_tokens': r.get('vllm_gen_tokens'),
                    'vllm_window_reqs': r.get('vllm_reqs'),
                    'ct_sum': sum(c['ct'] for c in cs),
                    'thought_ub_sum': round(sum(c['ub'] for c in cs)),
                    'calls_ub_gt_1024': sum(1 for c in cs if c['ub'] > 1024),
                    'calls_ub_gt_2048': sum(1 for c in cs if c['ub'] > 2048),
                    'calls_ub_gt_3072': sum(1 for c in cs if c['ub'] > 3072),
                    'max_call_ub': round(max((c['ub'] for c in cs), default=0)),
                    'max_call_ct': max((c['ct'] for c in cs), default=0),
                    'est_seconds_saved_at_k1024': round(sum(max(0.0, c['ub'] - 1024) * b_spt for c in cs), 1),
                    'est_seconds_saved_at_k2048': round(sum(max(0.0, c['ub'] - 2048) * b_spt for c in cs), 1),
                }
        by_arm[arm] = {
            'sec_per_token': round(b_spt, 4),
            'per_call_overhead_s': round(a_gap, 2),
            'total_calls': len(arm_calls),
            'budgets': budgets,
            'time_capped_episodes_detail': tcap_details,
        }
    return by_arm


def analyze_killed_inflight_turns_all_runs():
    """Check across all traced v2 and c32 time-capped episodes in runs_extract.json how much time was spent
    in the final killed in-flight LLM turn (cap_s - span_s) after the last completed tool observation."""
    groups = {
        'v2': lambda nm, b: b in (A.V2, A.V2REP),
        'c32': lambda nm, b: b == 'v2-c32',
        'think2048': lambda nm, b: b == 'v2-think2048',
    }
    out = {}
    for g, flt in groups.items():
        tcap_eps = []
        tails = []
        obs_complete = 0
        for nm, run, r in A.arm_rows(flt):
            if r.get('err') != 'time_cap':
                continue
            cap_s = A.cap_of(run, r['bundle'])
            t0 = r.get('t0') or 0.0
            steps = r.get('steps') or []
            last_s = steps[-1] if steps else {}
            has_obs = last_s.get('to') is not None
            if has_obs:
                obs_complete += 1
            last_ev_s = max([x - t0 for s in steps for x in (s.get('t'), s.get('to')) if x is not None], default=0.0)
            tail_s = max(0.0, cap_s - last_ev_s)
            tails.append(tail_s)
            tcap_eps.append({
                'run': nm, 'task': r['task'], 'cap_s': cap_s,
                'last_event_s': round(last_ev_s, 1), 'tail_s': round(tail_s, 1),
                'has_obs': has_obs, 'patch_chars': r.get('patch_chars') or 0,
            })
        out[g] = {
            'time_capped_episodes': len(tcap_eps),
            'waiting_on_llm_not_tool': obs_complete,
            'waiting_on_llm_pct': round(100 * obs_complete / len(tcap_eps), 1) if tcap_eps else 0.0,
            'mean_killed_inflight_tail_s': round(sum(tails) / len(tails), 1) if tails else 0.0,
            'median_killed_inflight_tail_s': round(A.q(tails, 0.5), 1) if tails else 0.0,
            'p75_killed_inflight_tail_s': round(A.q(tails, 0.75), 1) if tails else 0.0,
            'tails_ge_40s': sum(1 for x in tails if x >= 40.0),
            'tails_ge_60s': sum(1 for x in tails if x >= 60.0),
            'tails_ge_90s': sum(1 for x in tails if x >= 90.0),
            'empty_patch_among_tcap': sum(1 for e in tcap_eps if e['patch_chars'] == 0),
        }
    return out


def main():
    screen = analyze_c32_7m_screen()
    thinking = analyze_thinking_budget()
    screen_thinking = analyze_c32_7m_thinking_and_timeouts()
    inflight = analyze_killed_inflight_turns_all_runs()

    report = {
        'generated_at': '2026-10-27',
        'c32_7m_screen_forensics': screen,
        'c32_7m_screen_thinking_sizing': screen_thinking,
        'thinking_budget_forensics': thinking,
        'killed_inflight_llm_turns_at_time_cap': inflight,
    }
    out_path = HERE / 'google-validation-20261027.json'
    out_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('Wrote', out_path)
    print('\n=== NOTES_THINK FORENSICS ===')
    print(json.dumps(thinking['notes_think_forensics'], indent=2))
    print('\n=== BUDGET 1536 vs 2048 vs 1024 ===')
    for g in ('v2', 'c32'):
        print(g, {k: thinking[g]['budgets'][k]['solved_episodes_pre_edit_call_over_pct'] for k in thinking[g]['budgets']})


if __name__ == '__main__':
    main()
