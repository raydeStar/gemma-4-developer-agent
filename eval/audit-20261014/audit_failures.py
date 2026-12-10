"""Offline failure audit of exact-engine editguard traces (CPU only, no model calls).

Reads agent traces and result summaries only. Reuses read_arm()/trace_counts() from
eval/day-20261013/d-12b/read_results.py for outcome and repeat/schema counters.
Never reads reference patches, hidden tests or holdout answers. From the evaluator's
test_output_tail it extracts ONE boolean label (pytest conftest import failure) and
emits no test text.

Usage:
  python audit_failures.py --out metrics.json [--review-dump <scratch file>]
  python audit_failures.py --table metrics.json localization_judgments.json > table.md
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import re
import statistics

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent
DAY = EVAL / 'day-20261013'
EVE = EVAL / 'evening-20261013'
SPEC = importlib.util.spec_from_file_location('day_reader', DAY / 'd-12b/read_results.py')
BASE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BASE)

COMPACTION_THRESHOLD = 14336          # official HARNESS_README 7.2
COMPACTION_DROP = 1500                # prompt-token drop between consecutive LLM calls read as a compaction
ARMS = {
    '31b_editguard': ([DAY / 'colab-attempt2-return-v12', DAY / 'colab-completion-evidence-v13'], 'v4-editguard'),
    '12b_editguard': ([EVE / 'initial-return-v14/evidence', EVE / 'completion-return-v15/evidence'],
                      'v4-editguard-12b-day20261013'),
    'repeat_screen_31b_editguard': ([EVE / 'repeat-return-v16/evidence'], 'v4-editguard'),
    'repeat_screen_31b_repeatguard': ([EVE / 'repeat-return-v16/evidence'], 'v4-repeatguard'),
}
PKG = {'marshmallow': 'marshmallow', 'sqlfluff': 'sqlfluff', 'pvlib': 'pvlib', 'pydicom': 'pydicom'}
TEST_RE = re.compile(r'\bpytest\b|\bunittest\b|\btox\b|nosetests|runtests')
PY_RUN_RE = re.compile(r'\bpython3?\b(?!\s+-m\s+pytest)')
EDIT_TOOLS = ('edit_file', 'write_file')


def summary_rows(roots, bundle):
    rows = {}
    for root in roots:
        for path in ([root / 'summary.json'] if (root / 'summary.json').exists() else []) + sorted(root.glob('groups/*/summary.json')):
            for row in json.loads(path.read_text())['runs']:
                if row['bundle'] == bundle:
                    rows[row['task']] = row
    return rows


def patch_files(patch):
    return sorted(set(re.findall(r'^diff --git a/(\S+) b/', patch or '', re.M)))


def is_scratch(path):
    path = path.replace('\\', '/').lstrip('./')
    name = Path(path).name
    if '/' not in path and not name.lower().startswith(('readme', 'setup', 'changelog', 'pyproject', 'tox')):
        return True   # root-level scratch: check_issue.py, repro.sql, scratch.dcm, test.sql ...
    return (name in ('check_issue.py',) or name.startswith(('repro', 'reproduce', 'check_', 'test_issue', 'debug', 'verify_'))
            or '/' not in path.strip('./') and name.startswith('test_'))


def obs_json(content):
    try:
        return json.loads(content)
    except Exception:
        return None


def analyse(trace, task, row, tools):
    steps = trace.get('steps', [])
    prompt = next((s.get('message') or '' for s in steps if (s.get('extra') or {}).get('event_type') == 'task_prompt'), '')
    m = re.search(r'Tool calls allowance:\s*(\d+)', prompt)
    allowance = int(m.group(1)) if m else None
    m = re.search(r'Time allowance:\s*([\d.]+) minutes', prompt)
    time_allow = float(m.group(1)) if m else None
    pkg = PKG[task.split('_')[0]]

    calls, llm_prompt, llm_completion, model_secs, tool_secs = [], [], [], [], []
    last_ts = None
    nudges = 0
    for s in steps:
        ex = s.get('extra') or {}
        if ex.get('event_type') == 'continuation_nudge':
            nudges += 1
        met = s.get('metrics') or {}
        if 'prompt_tokens' in met:
            llm_prompt.append(met['prompt_tokens']); llm_completion.append(met.get('completion_tokens') or 0)
        tcs = s.get('tool_calls') or []
        ts = ex.get('elapsed_s')
        if tcs:
            tc = tcs[0]
            call_t = tc.get('extra', {}).get('elapsed_s', ts)
            o = s.get('observation') or {}
            obs_t = (o.get('extra') or {}).get('elapsed_s', call_t)
            content = o.get('content') or ''
            if last_ts is not None and call_t is not None:
                model_secs.append((call_t - last_ts, met.get('completion_tokens') or 0, s['step_id']))
            if call_t is not None and obs_t is not None:
                tool_secs.append((obs_t - call_t, tc.get('function_name'), s['step_id']))
            calls.append({'step': s['step_id'], 'name': tc.get('function_name'), 'args': tc.get('arguments'),
                          'obs': content, 'obs_json': obs_json(content), 'prompt_tokens': met.get('prompt_tokens')})
            last_ts = obs_t
        elif ts is not None and last_ts is not None and s.get('source') == 'agent':
            model_secs.append((ts - last_ts, met.get('completion_tokens') or 0, s['step_id']))
            last_ts = ts

    # compaction (inferred from prompt-token drops between consecutive LLM calls)
    drops = sum(1 for a, b in zip(llm_prompt, llm_prompt[1:]) if a - b >= COMPACTION_DROP)
    above = sum(1 for p in llm_prompt if p > COMPACTION_THRESHOLD)
    compaction_steps = []
    prev = None
    for c in calls:
        p = c['prompt_tokens']
        if prev is not None and p is not None and prev - p >= COMPACTION_DROP:
            compaction_steps.append(c['step'])
        if p is not None:
            prev = p

    # per-call classification
    seen, repeats, repeats_post_compaction = set(), 0, 0
    failed_edits = edit_attempts = 0
    edited, scratch_written = [], []
    first_src_edit = None
    verify_verdicts, test_runs, skill_test_runs, python_runs = [], [], [], []
    agent_import_fail = False
    submitted = False
    used_max = 0
    obs_sizes = []
    for i, c in enumerate(calls):
        name, args, oj = c['name'], c['args'] if isinstance(c['args'], dict) else {}, c['obs_json']
        key = (name, json.dumps(c['args'], sort_keys=True, separators=(',', ':')))
        if key in seen:
            repeats += 1
            if compaction_steps and c['step'] > compaction_steps[0]:
                repeats_post_compaction += 1
        seen.add(key)
        obs_sizes.append((len(c['obs']), name, c['step']))
        m = re.findall(r'\((\d+)/(\d+) used\)', c['obs'])
        if m:
            used_max = max(used_max, *(int(a) for a, _ in m))
        if re.search(r"No module named '%s'" % pkg, c['obs']):
            agent_import_fail = True
        ok = isinstance(oj, dict) and oj.get('status') == 'ok' and 'error' not in oj
        if name in EDIT_TOOLS:
            edit_attempts += 1
            fp = str(args.get('filepath') or args.get('file_path') or '')
            if not ok:
                failed_edits += 1
            elif fp:
                fpn = fp.replace('/workspace/', '').lstrip('./')
                if is_scratch(fpn) or fpn.startswith('tests/') or '/tests/' in fpn:
                    scratch_written.append((fpn, i))
                else:
                    edited.append(fpn)
                    if first_src_edit is None:
                        first_src_edit = i
        elif name == 'run_skill_script':
            v = None
            if isinstance(oj, dict):
                inner = obs_json(oj.get('stdout') or '')
                v = inner.get('verdict') if isinstance(inner, dict) else None
                ex = inner.get('existing_tests') if isinstance(inner, dict) else None
                if isinstance(ex, dict) and ex.get('tests_run') and ex.get('original_summary'):
                    skill_test_runs.append(i)
            verify_verdicts.append((v or 'UNPARSED', i))
        elif name == 'run_command':
            cmd = str(args.get('command') or '')
            if TEST_RE.search(cmd):
                test_runs.append(i)
            elif PY_RUN_RE.search(cmd):
                python_runs.append(i)
        elif name == 'submit_patch' and ok:
            submitted = True

    after = lambda idxs: first_src_edit is not None and any(j > first_src_edit for j in idxs)
    vv = [v for v, _ in verify_verdicts]
    wall = row.get('wall_seconds')
    error = row.get('error_message') or ''
    n_calls = len(calls)
    if 'timeout' in error.lower():
        ending = 'timeout'
    elif submitted and allowance and used_max >= allowance:
        ending = 'submitted_after_call_budget_exhausted'
    elif submitted:
        ending = 'submitted'
    elif allowance and (used_max >= allowance or n_calls >= allowance):
        ending = 'call_budget_exhausted'
    else:
        ending = 'stopped_without_submit'
    step_times = [(a, b) for a, b, _ in model_secs]
    model_secs.sort(reverse=True); tool_secs.sort(reverse=True, key=lambda x: x[0]); obs_sizes.sort(reverse=True)
    total_model = sum(x[0] for x in model_secs); total_tool = sum(x[0] for x in tool_secs)
    tail_gap = (wall - last_ts) if (isinstance(wall, (int, float)) and last_ts is not None) else None
    cnt = BASE.trace_counts(trace, tools)
    return {
        'task': task, 'repo': task.split('_')[0],
        'evaluator_conftest_import_failure': 'ConftestImportFailure' in (row.get('test_output_tail') or ''),
        'test_exit_code': row.get('test_exit_code'),
        'ending': ending, 'submitted': submitted, 'patch_chars': row.get('patch_chars') or 0,
        'patch_files': patch_files(row.get('patch')),
        'allowance_calls': allowance, 'allowance_minutes': time_allow, 'calls': n_calls, 'budget_used_max': used_max,
        'wall_min': round(wall / 60, 2) if isinstance(wall, (int, float)) else None,
        'identical_repeats': cnt['identical_repeated_calls'], 'repeats_after_first_compaction': repeats_post_compaction,
        'schema_invalid': cnt['schema_invalid_calls'], 'edit_attempts': edit_attempts, 'failed_edit_write': failed_edits,
        'edited_source_files': sorted(set(edited)), 'first_src_edit_call': first_src_edit,
        'patch_source_files': [p for p in patch_files(row.get('patch')) if not is_scratch(p) and not p.startswith(('tests/', 'test/')) and '/tests/' not in p],
        'token_cap_steps': sum(1 for x in llm_completion if x >= 8000),
        'thinking_heavy_steps': sum(1 for x in llm_completion if x >= 2000),
        'secs_in_thinking_heavy_steps': round(sum(a for a, b, _ in model_secs if b >= 2000)),
        'scratch_files_written': sorted({p for p, _ in scratch_written}),
        'repro_written': bool(scratch_written), 'repro_or_python_run': bool(python_runs) or bool(verify_verdicts),
        'tests_run': bool(test_runs), 'tests_run_after_edit': after(test_runs),
        'skill_tests_run': bool(skill_test_runs), 'skill_tests_run_after_edit': after(skill_test_runs),
        'any_repo_tests_run': bool(test_runs) or bool(skill_test_runs),
        'verify_fix_calls': len(vv), 'verify_fix_after_edit': after([j for _, j in verify_verdicts]),
        'verify_verdicts': vv, 'final_verdict': vv[-1] if vv else None,
        'any_check_after_edit': after(test_runs) or after(python_runs) or after([j for _, j in verify_verdicts]),
        'agent_side_pkg_import_failure': agent_import_fail,
        'max_obs_chars': obs_sizes[0][0] if obs_sizes else 0,
        'top_obs': [(n, t, s) for n, t, s in obs_sizes[:3]],
        'total_obs_chars': sum(x[0] for x in obs_sizes),
        'llm_calls': len(llm_prompt), 'max_prompt_tokens': max(llm_prompt) if llm_prompt else None,
        'llm_calls_above_threshold': above, 'inferred_compactions': drops,
        'completion_tokens': sum(llm_completion),
        'model_secs': round(total_model), 'tool_secs': round(total_tool),
        'tail_gap_secs': round(tail_gap) if tail_gap is not None else None,
        'slowest_model_steps': [(round(a), b, c) for a, b, c in model_secs[:3]],
        'slowest_tool_calls': [(round(a), b, c) for a, b, c in tool_secs[:3]],
        'nudges': nudges, '_step_times': step_times,
    }


def read(arm):
    roots, bundle = ARMS[arm]
    tools = json.loads((DAY / 'd-12b/tools.json').read_text())
    plan = json.loads((DAY / 'd-12b/plan.json').read_text())
    expected = plan['config']['tasks']
    summ = summary_rows(roots, bundle)
    expected = [t for t in expected if t in summ]
    base = BASE.read_arm(roots, bundle, expected, tools)
    out = []
    for r in base['rows']:
        paths = [p for root in roots for p in root.glob(f'groups/*/results/{bundle}/traces/trace_{r["task"]}.json')]
        rec = {'outcome': r['outcome']}
        if paths:
            rec.update(analyse(json.loads(paths[-1].read_text()), r['task'], summ[r['task']], tools))
        else:
            rec.update({'task': r['task'], 'repo': r['task'].split('_')[0], 'trace': 'missing'})
        out.append(rec)
    return out


def agg(rows):
    rows = [r for r in rows if r.get('trace') != 'missing']
    if not rows:
        return {}
    n = len(rows)
    mean = lambda k: round(statistics.mean(r[k] for r in rows if r.get(k) is not None), 1)
    frac = lambda k: sum(bool(r[k]) for r in rows)
    return {'n': n, 'endings': dict(Counter(r['ending'] for r in rows)),
            'repro_written': frac('repro_written'), 'tests_run': frac('tests_run'),
            'tests_run_after_edit': frac('tests_run_after_edit'),
            'skill_tests_run': frac('skill_tests_run'), 'any_repo_tests_run': frac('any_repo_tests_run'),
            'verify_fix_used': sum(r['verify_fix_calls'] > 0 for r in rows),
            'verify_fix_after_edit': frac('verify_fix_after_edit'), 'any_check_after_edit': frac('any_check_after_edit'),
            'final_verdicts': dict(Counter(r['final_verdict'] for r in rows)),
            'never_edited_source': sum(not r['patch_source_files'] for r in rows),
            'token_cap_steps': sum(r['token_cap_steps'] for r in rows),
            'tasks_with_token_cap_step': sum(r['token_cap_steps'] > 0 for r in rows),
            'thinking_heavy_steps': sum(r['thinking_heavy_steps'] for r in rows),
            'secs_in_thinking_heavy_steps': sum(r['secs_in_thinking_heavy_steps'] for r in rows),
            'tasks_with_schema_invalid': sum(r['schema_invalid'] > 0 for r in rows),
            'tasks_with_5plus_repeats': sum(r['identical_repeats'] >= 5 for r in rows),
            'mean_calls': mean('calls'), 'mean_wall_min': mean('wall_min'),
            'identical_repeats': sum(r['identical_repeats'] for r in rows),
            'repeats_after_first_compaction': sum(r['repeats_after_first_compaction'] for r in rows),
            'schema_invalid': sum(r['schema_invalid'] for r in rows),
            'failed_edit_write': sum(r['failed_edit_write'] for r in rows),
            'tasks_with_failed_edit_write': sum(r['failed_edit_write'] > 0 for r in rows),
            'mean_max_obs_chars': mean('max_obs_chars'), 'mean_total_obs_chars': mean('total_obs_chars'),
            'tasks_crossing_threshold': sum(r['llm_calls_above_threshold'] > 0 for r in rows),
            'tasks_with_inferred_compaction': sum(r['inferred_compactions'] > 0 for r in rows),
            'inferred_compactions': sum(r['inferred_compactions'] for r in rows),
            'mean_completion_tokens': mean('completion_tokens'),
            'model_secs': sum(r['model_secs'] for r in rows), 'tool_secs': sum(r['tool_secs'] for r in rows),
            'agent_side_import_failure': frac('agent_side_pkg_import_failure'),
            'evaluator_conftest_import_failure': frac('evaluator_conftest_import_failure'),
            'time_fit': time_fit([x for r in rows for x in r['_step_times']])}


def time_fit(pairs):
    pairs = [(a, b) for a, b in pairs if a >= 0]
    if len(pairs) < 3:
        return None
    secs, toks = [a for a, _ in pairs], [b for _, b in pairs]
    fit = statistics.linear_regression(toks, secs)
    return {'model_steps': len(pairs), 'median_step_secs': round(statistics.median(secs), 1),
            'secs_per_1k_completion_tokens': round(fit.slope * 1000, 2), 'intercept_secs': round(fit.intercept, 1),
            'share_of_model_secs_in_steps_ge_2000_tokens': round(sum(a for a, b in pairs if b >= 2000) / sum(secs), 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--review-dump', type=Path)
    a = ap.parse_args()
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'model_calls': 0,
              'compaction_rule': f'inferred when prompt_tokens falls by >={COMPACTION_DROP} between consecutive LLM calls; threshold {COMPACTION_THRESHOLD}',
              'arms': {}}
    for arm in ARMS:
        rows = read(arm)
        groups = {'all': rows, 'pass': [r for r in rows if r['outcome'] == 'PASS'],
                  'nonpass': [r for r in rows if r['outcome'] != 'PASS'],
                  'nonpass_scoreable': [r for r in rows if r['outcome'] != 'PASS' and not r.get('evaluator_conftest_import_failure')],
                  'pass_or_scoreable': [r for r in rows if not r.get('evaluator_conftest_import_failure')]}
        report['arms'][arm] = {'aggregate': {k: agg(v) for k, v in groups.items()},
                               'outcomes': dict(Counter(r['outcome'] for r in rows)), 'rows': rows}
    for arm in report['arms'].values():
        for r in arm['rows']:
            r.pop('_step_times', None)
    a.out.write_text(json.dumps(report, indent=1, default=list))
    if a.review_dump:
        tasks = {}
        for f in (DAY / 'colab-attempt2-return-v12').glob('groups/*/results/v4-editguard/traces/*.json'):
            tasks[f.stem[6:]] = f
        for f in (DAY / 'colab-completion-evidence-v13').glob('groups/*/results/v4-editguard/traces/*.json'):
            tasks[f.stem[6:]] = f
        with a.review_dump.open('w', encoding='utf-8') as out:
            for r in report['arms']['31b_editguard']['rows']:
                if r['outcome'] == 'PASS':
                    continue
                t = json.loads(tasks[r['task']].read_text())
                prompt = next(s['message'] for s in t['steps'] if (s.get('extra') or {}).get('event_type') == 'task_prompt')
                ps = prompt.split('Problem Statement:', 1)[-1].split('## Task Budget', 1)[0].strip()
                reads = Counter()
                for s in t['steps']:
                    for c in s.get('tool_calls') or []:
                        if c['function_name'] == 'read_file' and isinstance(c['arguments'], dict):
                            reads[str(c['arguments'].get('filepath'))] += 1
                final = [s.get('message') for s in t['steps'] if (s.get('extra') or {}).get('event_type') == 'final']
                out.write(f"\n===== {r['task']} {r['outcome']} ending={r['ending']} edited={r['edited_source_files']} patch={r['patch_files']} verdicts={r['verify_verdicts']}\n")
                out.write('ISSUE: ' + ps[:1500].replace('\r', '') + '\n')
                out.write('READS: ' + json.dumps(reads.most_common(6)) + '\n')
                out.write('FINAL: ' + (final[-1] or '')[:600].replace('\n', ' ') + '\n' if final else 'FINAL: none\n')
    print(json.dumps({k: v['aggregate']['all'] | {'outcomes': v['outcomes']} for k, v in report['arms'].items()}, indent=1, default=list)[:6000])




def table(metrics_path, judgments_path):
    """Print the per-task markdown table for the 31B arm (used to build failure_audit.md)."""
    d = json.loads(Path(metrics_path).read_text())
    lab = json.loads(Path(judgments_path).read_text())['labels']
    rows = d['arms']['31b_editguard']['rows']
    order = {'FAIL_TIMEOUT': 0, 'FAIL': 1, 'PASS': 2}
    rows.sort(key=lambda r: (r['evaluator_conftest_import_failure'], order[r['outcome']], r['task']))
    print('| task | outcome | scored? | ending | localization (inferred) | repro | verify-fix verdicts | tests run | calls | min | rep | inval | fail edit | max obs | compactions | heavy-think s |')
    print('|' + '---|' * 16)
    for r in rows:
        loc = lab.get(r['task'], ['pass', ''])[0] if r['outcome'] != 'PASS' else 'n/a (pass)'
        vv = ','.join(v[0] for v in r['verify_verdicts']) or '-'
        print(f"| {r['task']} | {r['outcome']} | {'NO (eval import)' if r['evaluator_conftest_import_failure'] else 'yes'} | {r['ending']} | {loc} | "
              f"{'Y' if r['repro_written'] else '-'} | {vv} | {'Y' if r['tests_run'] else '-'} | {r['calls']} | {r['wall_min']} | {r['identical_repeats']} | "
              f"{r['schema_invalid']} | {r['failed_edit_write']} | {r['max_obs_chars']} | {r['inferred_compactions']} | {r['secs_in_thinking_heavy_steps']} |")


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 4 and sys.argv[1] == '--table':
        table(sys.argv[2], sys.argv[3])
    else:
        main()
