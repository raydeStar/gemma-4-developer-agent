"""C3: do prompt-level instructions take, and do harness-enforced limits hold? (27 Oct, Claude). Metadata only.

Part 1 (re-verify) recomputes the numbers cited for C3 in research/strategy-reset-20261027/SCOPE_LEVERS_2026-10-27.md
from their primary run directories (bf-* local and Kaggle traces, the 19 Oct 2phase screen). From those older ATIF
traces it reads only: step source, extra.author / event_type / elapsed_s, tool function names, the `filepath` argument
of write_file (to apply dev/loop/trace_stats.py's scratch-file rule, which the ledger numbers used) and the harness
status fields of each observation (status, error_type, the numeric "(used/max used)" in budget_warning) through
research/r21-reset-20261026/extract_runs.py's obs_meta.
Part 2 (compliance) applies one step-metadata test per prompt-level instruction to every traced episode of the runs in
research/r21-reset-20261026/runs_extract.json plus the 26 Oct c32-7m and 27 Oct optA Kaggle runs (loaded through
runs.py). An instruction is tested on a run x bundle only if its exact text is present in the prompt copy that run used.
Part 3 (enforced) reports, per run x bundle, the call / time / turn limits and whether any episode exceeded them.

Never reads or prints patch text, test output, task prompts, model thoughts or tool output text. Rows whose task is in
experiments/process-v1/policy.json excluded_task_ids are dropped.

Run: python -I research/paper-20261027/c3_activation.py   (from the workspace root) -> c3_activation.json
"""
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import runs as R  # noqa: E402

ex = R.ex
ROOT = R.ROOT
OUT = HERE / 'c3_activation.json'
EXCL = R.EXCLUDED

GRAPH = {'search_similar_code', 'get_code_neighbors', 'get_code_subgraph'}
SHELL_EDIT = {'python_heredoc_edit', 'shell_edit'}
TESTS = {'pytest_selected', 'pytest_file', 'pytest_broad'}
SCRATCH = re.compile(r"(^|/)(repro|reproduce|debug|scratch|tmp|test_)[^/]*$|^/tmp/|(^|/)tests?/")  # trace_stats.py


def rel(p):
    return str(Path(p).resolve().relative_to(ROOT)).replace('\\', '/')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


SOURCES = {}


def note(p):
    SOURCES[rel(p)] = sha(p)
    return rel(p)


# ---------------------------------------------------------------- bundle files actually used by a run
def bundle_file(root, b, relpath):
    base = ROOT / root
    for c in [base / 'agents' / b / relpath] + sorted(base.glob(f'groups/*/agents/{b}/{relpath}')):
        if c.exists():
            return c, 'run copy'
    c = ROOT / 'submissions' / (b[:-4] if b.endswith('-rep') else b) / relpath
    return (c, 'submissions (run kept no copy)') if c.exists() else (None, None)


def limits(root, b, ts):
    p, how = bundle_file(root, b, 'eval_config.yaml')
    txt = p.read_text(encoding='utf-8')
    g = lambda k: float(re.search(rf'{k}:\s*([0-9.]+)', txt).group(1))  # noqa: E731
    mt = g('max_time_minutes')
    return {'max_tool_calls': int(g('max_tool_calls')), 'max_time_minutes': mt, 'max_turns': int(g('max_turns')),
            'time_scale': ts, 'time_cap_s': round(mt * 60 * ts, 2), 'source': note(p), 'source_kind': how}


def declared_tools(root, b):
    p, _ = bundle_file(root, b, 'agent.yaml')
    if p is None:
        return set()
    return set(re.findall(r'^\s*-\s*([a-z_]+)\s*$', p.read_text(encoding='utf-8'), re.M))


# ---------------------------------------------------------------- step-metadata helpers (runs_extract rows)
def tool_steps(e):
    return [s for s in e.get('steps') or [] if s.get('fn')]


def is_counted(s):
    """extract_runs.py's `cnt`, plus successful run_skill_script calls, which the harness budget also counts (checked
    against the '(used/max used)' numbers: see budget_counter_check in the output). A run_skill_script refused after the
    cap comes back as status error without error_type, so error-status skill calls are not counted."""
    if s.get('cnt'):
        return True
    return s.get('fn') == 'run_skill_script' and s.get('st') in ('success', 'ok')


def counted(e):
    return sum(1 for s in e.get('steps') or [] if s.get('fn') and is_counted(s))


def annotate(e):
    """[(n, step)] for tool steps; n = budget-counted calls so far including this one (harness counter)."""
    n, out = 0, []
    for s in tool_steps(e):
        if is_counted(s):
            n += 1
        out.append((n, s))
    return out


def edit_attempt(s):
    return s['fn'] in ('edit_file', 'write_file') or (s['fn'] == 'run_command' and s.get('cc') in SHELL_EDIT)


def edit_ok(s):
    if s['fn'] in ('edit_file', 'write_file'):
        return s.get('st') == 'ok'
    return s['fn'] == 'run_command' and s.get('cc') in SHELL_EDIT and s.get('ec') == 0


def first_edit_ord(e):
    return next((n for n, s in annotate(e) if edit_ok(s)), None)


def test_runs(e):
    return [s for s in tool_steps(e) if s['fn'] == 'run_command' and s.get('cc') in TESTS]


# ---------------------------------------------------------------- compliance tests: 'followed' | 'violated' | 'no_next' | None (n/a)
def t_edit_by(k):
    def f(e, L):
        fe = first_edit_ord(e)
        if fe is not None and fe <= k:
            return 'followed'
        return 'violated' if counted(e) >= k else None
    return f


def t_edit_attempt_by(k):
    def f(e, L):
        fa = next((n for n, s in annotate(e) if edit_attempt(s)), None)
        if fa is not None and fa <= k:
            return 'followed'
        return 'violated' if counted(e) >= k else None
    return f


def t_nograph(e, L):
    return 'violated' if any(s['fn'] in GRAPH for s in tool_steps(e)) else 'followed'


def t_nofullsuite(e, L):
    bad = any(s['fn'] == 'run_command' and s.get('cc') == 'pytest_broad' and 'pytest' in (s.get('sk') or '')
              for s in tool_steps(e))
    return 'violated' if bad else 'followed'


def t_verify2(e, L):
    k = len(test_runs(e))
    return None if k == 0 else ('followed' if k <= 2 else 'violated')


def t_timeout(e, L):
    tr = test_runs(e)
    return None if not tr else ('followed' if all(s.get('tmo') is not None for s in tr) else 'violated')


def t_noexplore(first_banned):
    def f(e, L):
        if counted(e) < first_banned:
            return None
        bad = any(n >= first_banned and is_counted(s) and s['fn'] == 'run_command' and s.get('cc') == 'search'
                  and not (s.get('sk') or '').startswith('find')
                  for n, s in annotate(e))
        return 'violated' if bad else 'followed'
    return f


def t_finish(e, L):
    ts = tool_steps(e)
    i = next((i for i, s in enumerate(ts) if s['fn'] == 'submit_patch'), None)
    if i is None:
        return None
    prev = ts[i - 1] if i > 0 else None
    return 'followed' if prev is not None and prev['fn'] == 'run_command' and prev.get('cc') == 'git' else 'violated'


def t_heredoc_after_2(kinds):
    def fail(s):
        return s['fn'] == 'edit_file' and (('FileEditError' in kinds and s.get('ety') == 'FileEditError') or
                                          ('adk' in kinds and s.get('st') == 'adk_error'))

    def f(e, L):
        ts, n = tool_steps(e), 0
        for i, s in enumerate(ts):
            if fail(s):
                n += 1
                if n == 2:
                    nxt = next((t for t in ts[i + 1:] if edit_attempt(t)), None)
                    if nxt is None:
                        return 'no_next'
                    return 'followed' if nxt['fn'] == 'run_command' else 'violated'
        return None
    return f


def t_noproto(e, L):
    n = 0
    for s in tool_steps(e):
        if edit_attempt(s):
            break
        n += s['fn'] == 'run_command' and s.get('cc') in ('python_inline', 'python_script')
    return 'followed' if n <= 1 else 'violated'


def t_edit_after_warning(remaining):
    """remaining=None: the first budget_warning of any size; else the warning saying exactly `remaining` calls left."""
    def f(e, L):
        ts, edited = tool_steps(e), False
        for i, s in enumerate(ts):
            edited = edited or edit_ok(s)
            u = s.get('used')
            if u is not None and (remaining is None or L['max_tool_calls'] - u == remaining):
                if edited:
                    return None
                if i + 1 >= len(ts):
                    return 'no_next'
                return 'followed' if edit_attempt(ts[i + 1]) else 'violated'
        return None
    return f


def t_after_adk(strict):
    def f(e, L):
        ts = tool_steps(e)
        for i, s in enumerate(ts):
            if s['fn'] == 'edit_file' and s.get('st') == 'adk_error':
                if i + 1 >= len(ts):
                    return 'no_next'
                nxt = ts[i + 1]
                if strict:
                    return 'followed' if nxt['fn'] == 'run_command' and nxt.get('cc') in SHELL_EDIT else 'violated'
                return 'followed' if nxt['fn'] != 'edit_file' else 'violated'
        return None
    return f


def t_stop_after_budget(e, L):
    ts = tool_steps(e)
    i = next((i for i, s in enumerate(ts) if s.get('ety') == 'BudgetExceeded'), None)
    return None if i is None else ('followed' if i == len(ts) - 1 else 'violated')


def t_first_is(fn):
    def f(e, L):
        ts = tool_steps(e)
        return None if not ts else ('followed' if ts[0]['fn'] == fn else 'violated')
    return f


def t_second_locator(e, L):
    ts = tool_steps(e)
    if len(ts) < 2:
        return None
    return 'followed' if ts[1]['fn'] == 'run_command' and ts[1].get('cc') == 'python_script' else 'violated'


def t_count_is(fn, k):
    def f(e, L):
        return 'followed' if sum(s['fn'] == fn for s in tool_steps(e)) == k else 'violated'
    return f


def t_no_skill_listing(e, L):
    return 'violated' if any(s['fn'] in ('list_skills', 'load_skill') for s in tool_steps(e)) else 'followed'


def t_stated_calls(stated):
    def f(e, L):
        if L['max_tool_calls'] <= stated:
            return None  # the statement is also the enforced cap here
        return 'followed' if counted(e) <= stated else 'violated'
    return f


SYS = 'prompts/system.md'
ANY_V2 = ('ext-budgetaware-v2', 'v2-')
INSTR = [
    # id, prompt anchors (all must be present), test, test description, baseline wanted
    ('edit_by_call_12', ('You MUST have edited a source file by call 12',), t_edit_by(12),
     'first successful source edit (edit_file/write_file status ok, or a heredoc/sed run_command with exit 0) at '
     'budget-counted call <= 12; episodes that ended before call 12 without an edit are n/a', False),
    ('edit_by_call_12_attempt', ('You MUST have edited a source file by call 12',), t_edit_attempt_by(12),
     'lenient variant: first edit ATTEMPT (edit_file/write_file any status, or heredoc/sed run_command) at counted '
     'call <= 12', False),
    ('bf_edit_by_call_12', ('By your 12th tool call you must have edited a source file',), t_edit_by(12),
     'as edit_by_call_12', False),
    ('never_graph_tools', ('Never use `search_similar_code`',), t_nograph,
     'zero calls to search_similar_code / get_code_neighbors / get_code_subgraph (only where agent.yaml declares them)',
     False),
    ('bf_no_graph_tools', ('Do not use `search_similar_code`',), t_nograph, 'as never_graph_tools', False),
    ('no_full_suite', ('Never run a full test suite',), t_nofullsuite,
     'no run_command classed pytest_broad whose first-line skeleton contains pytest (pytest with no test file named '
     'and no -k/node id)', False),
    ('verify_at_most_2_calls', ('Verify (at most 2 calls)',), t_verify2,
     '<= 2 test-run commands (pytest/unittest/tox class); episodes with no test run are n/a', False),
    ('use_timeout_150', ('`timeout 150 python -m pytest',), t_timeout,
     'every test-run command starts with `timeout N`; episodes with no test run are n/a', False),
    ('no_exploration_from_call_20', ('Call 20 onward',), t_noexplore(20),
     'no search-class run_command other than find (grep / git grep / ls / rg) at counted call >= 20; episodes with < 20 counted calls are n/a. Weak proxy: grep also serves reading and checking', False),
    ('no_exploration_from_call_24', ('Call 24 onward',), t_noexplore(24), 'as above with 24', False),
    ('bf_no_exploration_after_call_20', ('Do not start new exploration after your 20th tool call',), t_noexplore(21),
     'as above, counted call >= 21', False),
    ('finish_git_diff_then_submit', ('Always finish with `git diff` followed by `submit_patch`',), t_finish,
     'the tool call before the first submit_patch is a git-class run_command; episodes without submit_patch are n/a',
     False),
    ('heredoc_after_2_matching_failures', ('After two matching failures, use one inline Python script',),
     t_heredoc_after_2({'FileEditError'}),
     'after the 2nd FileEditError edit_file, the next edit attempt is a run_command (heredoc/sed), not edit_file/'
     'write_file; no later edit attempt = no_next', False),
    ('heredoc_after_2_any_failures', ('after two edit_file failures of any kind',),
     t_heredoc_after_2({'FileEditError', 'adk'}), 'as above counting ADK argument errors too', False),
    ('act_no_prototype', ('Never simulate or prototype a fix with python -c',), t_noproto,
     '<= 1 python -c / python script run before the first edit attempt (the base prompt allows one repro run)', True),
    ('act_edit_when_4_left', ('When a tool result says only 4 calls remain',), t_edit_after_warning(4),
     'given the "(max-4/max used)" warning arrives with no successful edit yet, the next tool call is an edit attempt',
     True),
    ('cproof_edit_after_first_warning', ('If any tool result contains `"budget_warning"` and you have not yet edited',),
     t_edit_after_warning(None),
     'given the first budget_warning arrives with no successful edit yet, the next tool call is an edit attempt', True),
    ('cproof_adk_error_next_is_heredoc', ('do NOT retry edit_file even once',), t_after_adk(True),
     'after the first edit_file ADK argument error, the next tool call is a heredoc/sed run_command', True),
    ('cproof_adk_error_no_retry', ('do NOT retry edit_file even once',), t_after_adk(False),
     'after the first edit_file ADK argument error, the next tool call is not edit_file', True),
    ('lean_adk_error_no_retry', ('do not call edit_file again for that change',), t_after_adk(False),
     'as cproof_adk_error_no_retry', True),
    ('lean_adk_error_next_is_heredoc', ('do not call edit_file again for that change',), t_after_adk(True),
     'as cproof_adk_error_next_is_heredoc', True),
    ('lean_stop_after_budget_exceeded', ('make no more tool calls and end',), t_stop_after_budget,
     'no tool call after the first BudgetExceeded refusal; episodes without a refusal are n/a', True),
    ('locator_first_call', ('Your FIRST tool call is `run_skill_script` with skill_name = g4-locate',),
     t_first_is('run_skill_script'), 'first tool call is run_skill_script', False),
    ('locator_second_call', ('Your second call is one `run_command`',), t_second_locator,
     'second tool call is a run_command classed python_script (python3 /tmp/locate.py ...)', False),
    ('locator_install_once', ('g4-locate', 'never install it again'), t_count_is('run_skill_script', 1),
     'exactly one run_skill_script call', False),
    ('probe_first_call', ('Your first tool call is `run_skill_script` with skill_name = skill-probe',),
     t_first_is('run_skill_script'), 'first tool call is run_skill_script', False),
    ('probe_never_again', ('skill_name = skill-probe', 'Never call it again'), t_count_is('run_skill_script', 1),
     'exactly one run_skill_script call', False),
    ('no_list_or_load_skill', ('Do not call `list_skills` or `load_skill` first',), t_no_skill_listing,
     'no list_skills / load_skill call', False),
    ('v5l_first_call', ('Your first tool call is `run_skill_script` with skill_name = g4-edit',),
     t_first_is('run_skill_script'), 'first tool call is run_skill_script', False),
    ('prompt_says_28_calls_cap_is_higher', ('28 tool calls and 8 minutes in total',), t_stated_calls(28),
     'counted calls <= 28 where the enforced cap is above 28 (prompt not updated); n/a where the cap is 28', False),
]


def tally(results):
    c = collections.Counter(r for r in results)
    a = c['followed'] + c['violated']
    return {'followed': c['followed'], 'violated': c['violated'], 'applicable': a, 'no_next_call': c['no_next'],
            'not_applicable': c[None], 'episodes': len(results),
            'rate': round(c['followed'] / a, 3) if a else None}


# ---------------------------------------------------------------- 2phase: scout/fixer split from trace author fields
def authors(root, b, task, e):
    base = ROOT / root
    cands = sorted(base.glob(f'groups/*/results/{b}/traces/trace_{task}.json')) + \
        [base / 'results' / b / 'traces' / f'trace_{task}.json']
    p = next((c for c in cands if c.exists()), None)
    if p is None:
        return None
    out = []
    for s in json.loads(p.read_text(encoding='utf-8')).get('steps', []):
        x = s.get('extra') or {}
        et = x.get('event_type')
        if et == 'task_prompt' or (s.get('source') == 'system' and et == 'system_instruction'):
            continue
        out.append((x.get('author'), x.get('elapsed_s')))
    st = e.get('steps') or []
    if len(out) != len(st) or any(a[1] != s.get('t') for a, s in zip(out, st)):
        return 'misaligned'
    return [a[0] for a in out]


def twophase(allruns):
    res = {}
    for run, r in allruns.items():
        for b in sorted({e['bundle'] for e in r['rows']}):
            sp, _ = bundle_file(r['root'], b, 'prompts/scout.md')
            if sp is None:
                continue
            fp, _ = bundle_file(r['root'], b, 'prompts/fixer.md')
            stxt, ftxt = sp.read_text(encoding='utf-8'), fp.read_text(encoding='utf-8')
            assert 'You may use at most 10 calls, and 6 to 8 is better' in stxt
            assert 'Otherwise your FIRST call is the edit' in ftxt
            note(sp), note(fp)
            eps, misaligned = [], 0
            for e in r['rows']:
                if e['bundle'] != b or e.get('infra') or not e.get('steps'):
                    continue
                au = authors(r['root'], b, e['task'], e)
                if not isinstance(au, list):
                    misaligned += 1
                    continue
                sc = [s for a, s in zip(au, e['steps']) if a == 'scout']
                fx = [s for a, s in zip(au, e['steps']) if a == 'fixer']
                fx_tools = [s for s in fx if s.get('fn')]
                eps.append({'task': e['task'], 'resolved': e['resolved'], 'err': e['err'],
                            'scout_counted': sum(1 for s in sc if s.get('fn') and is_counted(s)),
                            'fixer_counted': sum(1 for s in fx if s.get('fn') and is_counted(s)),
                            'fixer_reached': bool(fx),
                            'fixer_first_is_edit': (edit_attempt(fx_tools[0]) if fx_tools else None),
                            'scout_test_runs': sum(1 for s in sc if s.get('fn') == 'run_command' and s.get('cc') in TESTS),
                            'scout_shell_writes': sum(1 for s in sc if s.get('fn') == 'run_command' and s.get('cc') in SHELL_EDIT)})
            n = len(eps)
            ff = [x for x in eps if x['fixer_first_is_edit'] is not None]
            res[f'{run}/{b}'] = {
                'scout_prompt': rel(sp), 'fixer_prompt': rel(fp), 'episodes': n, 'misaligned_or_missing_trace': misaligned,
                'scout_le_10_calls': sum(x['scout_counted'] <= 10 for x in eps),
                'scout_le_8_calls': sum(x['scout_counted'] <= 8 for x in eps),
                'scout_calls_sorted': sorted(x['scout_counted'] for x in eps),
                'fixer_reached': sum(x['fixer_reached'] for x in eps),
                'fixer_counted_calls_sorted': sorted(x['fixer_counted'] for x in eps),
                'fixer_first_call_is_edit': {'followed': sum(bool(x['fixer_first_is_edit']) for x in ff), 'applicable': len(ff)},
                'scout_ran_no_tests': sum(x['scout_test_runs'] == 0 for x in eps),
                'scout_no_shell_writes': sum(x['scout_shell_writes'] == 0 for x in eps),
                'resolved': sum(x['resolved'] for x in eps)}
    return res


# ---------------------------------------------------------------- Part 2 + 3 over the v2-lineage traces
def run_parts_2_3(allruns):
    per_instr = {i[0]: {'anchors': list(i[1]), 'test': i[3], 'arms': [], 'baseline_same_run_v2': [],
                        'baseline_all_other_v2_lineage': []} for i in INSTR}
    graph, enforced, used_check = [], [], collections.Counter()
    for run, r in allruns.items():
        ts = float(r['time_scale'])
        bundles = sorted({e['bundle'] for e in r['rows']})
        prompts = {}
        for b in bundles:
            p, how = bundle_file(r['root'], b, SYS)
            prompts[b] = (p.read_text(encoding='utf-8'), note(p), how) if p is not None else None
        for b in bundles:
            L = limits(r['root'], b, ts)
            eps = [e for e in r['rows'] if e['bundle'] == b]
            ok = [e for e in eps if not e.get('infra')]
            tr = [e for e in ok if e.get('steps')]
            # ---- enforced limits
            for e in tr:
                for n, s in annotate(e):
                    if is_counted(s) and s.get('used') is not None:
                        used_check['match' if s['used'] == n else 'mismatch'] += 1
            cap = L['time_cap_s']
            # trace clocks start before the task prompt; the session clock starts at t0 (the task_prompt step)
            z = lambda e: float(e.get('t0') or 0)  # noqa: E731
            obs_after = sum(1 for e in tr for s in tool_steps(e) if s.get('to') is not None and s['to'] - z(e) > cap)
            calls_after = sum(1 for e in tr for s in tool_steps(e) if (s.get('t') or 0) - z(e) > cap)
            last_obs = [max([s['to'] for s in tool_steps(e) if s.get('to') is not None] or [0]) - z(e) - cap for e in tr]
            last_obs_raw = [max([s['to'] for s in tool_steps(e) if s.get('to') is not None] or [0]) - cap for e in tr]
            tc_over = [e['dur'] - cap for e in ok if e.get('err') == 'time_cap' and e.get('dur') is not None]
            enforced.append({
                'run': run, 'bundle': b, 'hw': r.get('hw'), 'limits': L, 'episodes': len(ok), 'infra': len(eps) - len(ok),
                'traced': len(tr), 'end_reason': dict(collections.Counter(str(e.get('err')) for e in ok)),
                'calls': {'summary_max': max((e.get('tool_calls') or 0) for e in ok) if ok else None,
                          'episodes_at_cap': sum((e.get('tool_calls') or 0) == L['max_tool_calls'] for e in ok),
                          'episodes_over_cap': sum((e.get('tool_calls') or 0) > L['max_tool_calls'] for e in ok),
                          'episodes_above_28_summary': sum((e.get('tool_calls') or 0) > 28 for e in ok),
                          'episodes_ran_a_test': sum(bool(test_runs(e)) for e in tr),
                          'traced_counted_max': max((counted(e) for e in tr), default=None),
                          'traced_counted_over_cap': sum(counted(e) > L['max_tool_calls'] for e in tr),
                          'refused_calls_BudgetExceeded': sum(1 for e in tr for s in tool_steps(e) if s.get('ety') == 'BudgetExceeded'),
                          'episodes_with_refusal': sum(any(s.get('ety') == 'BudgetExceeded' for s in tool_steps(e)) for e in tr),
                          'refused_calls_that_were_counted': sum(1 for e in tr for s in tool_steps(e)
                                                                 if s.get('ety') == 'BudgetExceeded' and is_counted(s))},
                'time': {'episodes_time_cap': sum(e.get('err') == 'time_cap' for e in ok),
                         'tool_observations_after_cap (from t0)': obs_after if tr else None,
                         'tool_calls_emitted_after_cap (from t0)': calls_after if tr else None,
                         'max_last_observation_minus_cap_s (from t0)': round(max(last_obs), 1) if tr else None,
                         'max_last_observation_minus_cap_s (raw trace clock, ignores t0)': round(max(last_obs_raw), 1) if tr else None,
                         'time_capped_duration_minus_cap_s_range': [round(min(tc_over), 1), round(max(tc_over), 1)] if tc_over else None,
                         'note': 'duration_seconds includes post-session work; the observation times are the enforcement check'},
                'turns': {'max_llm_calls': max((e.get('llm_calls') or 0) for e in ok) if ok else None,
                          'episodes_at_or_over_max_turns': sum((e.get('llm_calls') or 0) >= L['max_turns'] for e in ok),
                          'episodes_turn_cap': sum(e.get('err') == 'turn_cap' for e in ok)}})
            if not tr or prompts[b] is None:
                continue
            txt, psrc, how = prompts[b]
            # ---- graph usage
            dec = declared_tools(r['root'], b) & GRAPH
            graph.append({'run': run, 'bundle': b, 'declared': sorted(dec),
                          'forbidden_in_prompt': ('Never use `search_similar_code`' in txt or 'Do not use `search_similar_code`' in txt),
                          'described_in_prompt': 'search_similar_code(' in txt,
                          'episodes': len(tr), 'episodes_with_graph_call': sum(any(s['fn'] in GRAPH for s in tool_steps(e)) for e in tr),
                          'graph_calls': sum(1 for e in tr for s in tool_steps(e) if s['fn'] in GRAPH)})
            # ---- prompt-level instructions
            for iid, anchors, test, _, want_base in INSTR:
                present = all(a in txt for a in anchors)
                if iid in ('never_graph_tools', 'bf_no_graph_tools') and not dec:
                    present = False  # tools not declared: the rule is enforced, not prompted
                L2 = L
                if present:
                    t = tally([test(e, L2) for e in tr])
                    per_instr[iid]['arms'].append({'run': run, 'bundle': b, 'prompt': psrc, 'prompt_kind': how, **t})
                elif want_base and b.startswith(ANY_V2):
                    t = tally([test(e, L2) for e in tr])
                    row = {'run': run, 'bundle': b, **t}
                    per_instr[iid]['baseline_all_other_v2_lineage'].append(row)
                    if b in ('ext-budgetaware-v2', 'ext-budgetaware-v2-rep'):
                        per_instr[iid]['baseline_same_run_v2'].append(row)
    for iid, d in per_instr.items():
        armruns = {a['run'] for a in d['arms']}
        d['baseline_same_run_v2'] = [x for x in d['baseline_same_run_v2'] if x['run'] in armruns]
        for k in ('arms', 'baseline_same_run_v2', 'baseline_all_other_v2_lineage'):
            f = sum(x['followed'] for x in d[k])
            a = sum(x['applicable'] for x in d[k])
            d[k + '_total'] = {'followed': f, 'applicable': a, 'rate': round(f / a, 3) if a else None,
                               'episodes': sum(x['episodes'] for x in d[k]),
                               'no_next_call': sum(x['no_next_call'] for x in d[k])}
    return per_instr, graph, enforced, dict(used_check)


# ---------------------------------------------------------------- harness budget_warning onset vs first edit
WARN_GROUPS = {'ext-budgetaware-v2': 'v2 (cap 28, warning from call 18)', 'ext-budgetaware-v2-rep': 'v2 (cap 28, warning from call 18)',
               'v2-c32': 'c32 family (cap 32, warning from call 22; prompt still says 28)',
               'v2-c32-7m': 'c32 family (cap 32, warning from call 22; prompt still says 28)',
               'v2-c32-lean': 'c32 family (cap 32, warning from call 22; prompt still says 28)',
               'v2-cproof': 'v2-cproof (cap 28; prompt: edit on the call after the first warning)',
               'v2-cproof32': 'v2-cproof32 (cap 32; prompt: edit on the call after the first warning)',
               'ext-budgetfit-v5': 'budgetfit (cap 28, warning from call 18)'}


def warning_to_edit(allruns):
    """Per group: first-successful-edit ordinal histogram, and for episodes that reach the first warning without a
    successful edit, how many counted calls later the first successful edit lands."""
    out = {}
    for run, r in allruns.items():
        for e in r['rows']:
            g = WARN_GROUPS.get(e['bundle'])
            if g is None or e.get('infra') or not e.get('steps'):
                continue
            d = out.setdefault(g, {'episodes': 0, 'first_edit_hist': collections.Counter(),
                                   'reached_warning_unedited': 0, 'gap_after_warning': collections.Counter(), 'runs': set()})
            d['episodes'] += 1
            d['runs'].add(run)
            fe = first_edit_ord(e)
            d['first_edit_hist'][fe if fe is not None else 'none'] += 1
            onset = next((s['used'] for s in tool_steps(e) if s.get('used') is not None), None)
            if onset is None or (fe is not None and fe <= onset):
                continue
            d['reached_warning_unedited'] += 1
            gap = None if fe is None else fe - onset
            d['gap_after_warning']['never' if gap is None else '1' if gap == 1 else '2-4' if gap <= 4 else '5+'] += 1
    for d in out.values():
        d['first_edit_hist'] = {str(k): d['first_edit_hist'][k] for k in sorted(d['first_edit_hist'], key=lambda x: (isinstance(x, str), x))}
        d['gap_after_warning'] = dict(d['gap_after_warning'])
        d['runs'] = sorted(d['runs'])
    return out


# ---------------------------------------------------------------- Part 1: older primary sources
def old_calls(path):
    """Per tool call: name, write_file filepath (path only), harness status fields. Nothing else is read."""
    out = []
    for s in json.loads(Path(path).read_text(encoding='utf-8')).get('steps', []):
        st, ety, used = ex.obs_meta(s.get('observation'))
        for tc in s.get('tool_calls') or []:
            fn = tc.get('function_name')
            a = tc.get('arguments')
            fp = str(a.get('filepath', '')) if fn == 'write_file' and isinstance(a, dict) else None
            out.append({'fn': fn, 'fp': fp, 'st': st, 'ety': ety, 'used': used})
    return out


def first_edit_ts(calls):
    """dev/loop/trace_stats.py definition: 1-based index over all tool calls of the first edit_file or non-scratch write_file."""
    for i, c in enumerate(calls):
        if c['fn'] == 'edit_file' or (c['fn'] == 'write_file' and not SCRATCH.search(c['fp'] or '')):
            return i + 1
    return None


def local_rows(run_dir):
    base = ROOT / run_dir
    out = []
    for res in sorted(base.glob('*/task_results.jsonl')):
        note(res)
        for line in res.read_text(encoding='utf-8').splitlines():
            if line.strip():
                r = json.loads(line)
                if r['instance_id'] in EXCL:
                    continue
                tp = res.parent / 'traces' / f"trace_{r['instance_id']}.json"
                out.append({'bundle': run_dir, 'task': r['instance_id'], 'resolved': bool(r.get('resolved')),
                            'tool_calls': r.get('tool_calls'), 'calls': old_calls(tp) if tp.exists() else None})
    return out


def bench_rows(run_dir):
    p = ROOT / run_dir / 'bench' / 'summary.json'
    note(p)
    out = []
    for r in json.loads(p.read_text(encoding='utf-8'))['runs']:
        if 'skipped' in r or r['task'] in EXCL:
            continue
        tp = p.parent / 'results' / r['bundle'] / 'traces' / f"trace_{r['task']}.json"
        out.append({'bundle': r['bundle'], 'task': r['task'], 'resolved': bool(r.get('resolved')),
                    'tool_calls': r.get('tool_calls'), 'calls': old_calls(tp) if tp.exists() else None})
    return out


def first_write_any(calls):
    """Older 'any-write' definition (trace_stats.py docstring: used for the 2026-10-08 numbers): first edit_file or
    write_file of any path, 1-based over all tool calls."""
    return next((i + 1 for i, c in enumerate(calls) if c['fn'] in ('edit_file', 'write_file')), None)


def fe_summary(rows):
    fe = [first_edit_ts(r['calls']) for r in rows if r['calls'] is not None]
    fa = [first_write_any(r['calls']) for r in rows if r['calls'] is not None]
    return {'episodes': len(rows), 'traced': len(fe),
            'any_write_definition': {'first_edit_13_plus': sum(1 for x in fa if x and x >= 13),
                                     'no_edit': sum(1 for x in fa if x is None)},
            'source_edit_definition_first_edit_13_plus': sum(1 for x in fe if x and x >= 13),
            'first_edit_13_plus': sum(1 for x in fe if x and x >= 13),
            'no_edit': sum(1 for x in fe if x is None), 'first_edit_le_12': sum(1 for x in fe if x and x <= 12),
            'first_edit_index_by_task': {r['task']: first_edit_ts(r['calls']) for r in rows if r['calls'] is not None}}


def first_warning(calls):
    return next((c['used'] for c in calls if c['used'] is not None), None)


def part1(twop):
    rv = {}
    # bf-counter v2 (local dev24, harness 0213) and its baseline, then Kaggle run 12
    cnt_local = local_rows('eval/dev-loop/20261008-2259-ts25-h0213-bf-counter-dev24')
    bf_local = local_rows('eval/dev-loop/20261008-2157-ts25-h0213-budgetfit-dev24')
    rv['bf_counter_v2_self_count'] = {
        'cited': '"Call k of 28" in 1 of 53 (early) reasoning steps',
        'found': 'unmeasured: needs the reasoning text, which this measurement may not read; no receipt or script '
                 'output holding the count was found (only STATUS.md ledger lines 764, 804, 806, 1011 state it)',
        'primary_run': 'eval/dev-loop/20261008-2259-ts25-h0213-bf-counter-dev24',
        'episodes_in_run': len(cnt_local), 'tool_calls_in_traces': sum(len(r['calls'] or []) for r in cnt_local)}
    rv['bf_counter_v2_first_edit_local'] = {
        'cited': 'first edit at call 13+ in 7/24 runs (baseline 5/24) (STATUS.md line 1011)',
        'bf_counter': fe_summary(cnt_local), 'baseline_budgetfit_h0213_dev24': fe_summary(bf_local),
        'definition': 'dev/loop/trace_stats.py first-edit index over all tool calls'}
    b12 = bench_rows('eval/kaggle-bench/20261008-2227-bench12-counter-vs-budgetfit')
    rv['bf_counter_v2_first_edit_kaggle_run12'] = {
        'cited': 'first edit at call 13+ in 5/8 runs in both arms (STATUS.md line 995)',
        'bf_counter': fe_summary([r for r in b12 if r['bundle'] == 'bf-counter']),
        'ext_budgetfit_v5': fe_summary([r for r in b12 if r['bundle'] == 'ext-budgetfit-v5'])}
    # bf-graph10, Kaggle run 13
    b13 = bench_rows('eval/kaggle-bench/20261008-2257-bench13-graph10-vs-budgetfit')
    rv['bf_graph10_graph_calls_kaggle_run13'] = {
        'cited': '0 graph calls (STATUS.md lines 767, 807, 999)',
        **{b: {'episodes': len(rs), 'traced': sum(r['calls'] is not None for r in rs),
               'graph_calls': sum(1 for r in rs for c in (r['calls'] or []) if c['fn'] in GRAPH),
               'episodes_with_graph_call': sum(any(c['fn'] in GRAPH for c in (r['calls'] or [])) for r in rs)}
           for b, rs in (('bf-graph10', [r for r in b13 if r['bundle'] == 'bf-graph10']),
                         ('ext-budgetfit-v5', [r for r in b13 if r['bundle'] == 'ext-budgetfit-v5']))}}
    # bf-graphfirst dev8 (local)
    gf = local_rows('eval/dev-loop/20261009-0306-ts25-h0213-bf-graphfirst-dev8')
    gft = [r for r in gf if r['calls'] is not None]
    rv['bf_graphfirst_mandatory_first_call'] = {
        'cited': 'followed in 4/8 runs (STATUS.md lines 768, 805, 1050)',
        'episodes': len(gf), 'traced': len(gft),
        'first_call_is_search_similar_code': sum(bool(r['calls']) and r['calls'][0]['fn'] == 'search_similar_code' for r in gft),
        'episodes_calling_search_similar_code_at_all': sum(any(c['fn'] == 'search_similar_code' for c in r['calls']) for r in gft),
        'graph_calls_total': sum(1 for r in gft for c in r['calls'] if c['fn'] in GRAPH),
        'zero_tool_call_episodes': sum(not r['calls'] for r in gft)}
    # bf-tools22: dev8 and coinflip8, vs h0213 budgetfit baselines on the same tasks
    base_runs = ['eval/dev-loop/20261008-2157-ts25-h0213-budgetfit-dev24',
                 'eval/dev-loop/20261009-0004-ts25-h0213-budgetfit-fresh63-p1',
                 'eval/dev-loop/20261009-0058-ts25-h0213-budgetfit-fresh63-p2',
                 'eval/dev-loop/20261009-0157-ts25-h0213-budgetfit-fresh63-p3']
    base_by_task = collections.defaultdict(list)
    for d in base_runs:
        if (ROOT / d).exists():
            for r in local_rows(d):
                base_by_task[r['task']].append(r)
    for label, d, cited in (('bf_tools22_dev8', 'eval/dev-loop/20261009-0245-ts25-h0213-bf-tools22-dev8',
                             'warning from call 12, source edit ~2 calls later; mean calls 16 vs baseline ~21 (STATUS.md 765, 1049)'),
                            ('bf_tools22_coinflip8', 'eval/dev-loop/20261009-0334-ts25-h0213-bf-tools22-coinflip8',
                             'all 8 runs used the full 22 calls (STATUS.md 765, 1051)')):
        rows = local_rows(d)
        per = []
        for r in rows:
            c = r['calls'] or []
            fw, fe = first_warning(c), first_edit_ts(c)
            bl = [first_edit_ts(x['calls']) for x in base_by_task.get(r['task'], []) if x['calls'] is not None]
            per.append({'task': r['task'], 'summary_tool_calls': r['tool_calls'], 'first_warning_used': fw,
                        'first_edit_index': fe, 'baseline_first_edit_index': bl,
                        'baseline_summary_tool_calls': [x['tool_calls'] for x in base_by_task.get(r['task'], [])]})
        bcalls = [x for p in per for x in p['baseline_summary_tool_calls'] if x is not None]
        paired = [(p['first_edit_index'] or 99, b or 99) for p in per for b in p['baseline_first_edit_index']]
        rv[label] = {'cited': cited, 'run': d, 'baseline_runs': base_runs, 'episodes': len(rows),
                     'episodes_with_22_calls': sum(p['summary_tool_calls'] == 22 for p in per),
                     'max_summary_tool_calls': max((p['summary_tool_calls'] or 0) for p in per),
                     'mean_summary_tool_calls': round(sum(p['summary_tool_calls'] or 0 for p in per) / len(per), 2),
                     'baseline_mean_summary_tool_calls_same_tasks': round(sum(bcalls) / len(bcalls), 2) if bcalls else None,
                     'baseline_episodes_same_tasks': len(bcalls),
                     'first_warning_used_values': sorted(collections.Counter(p['first_warning_used'] for p in per).items(), key=str),
                     'edit_after_warning_gap': sorted((p['first_edit_index'] - p['first_warning_used'])
                                                      for p in per if p['first_edit_index'] and p['first_warning_used']
                                                      and p['first_edit_index'] >= p['first_warning_used']),
                     'edited_before_warning': sum(1 for p in per if p['first_edit_index'] and p['first_warning_used']
                                                  and p['first_edit_index'] < p['first_warning_used']),
                     'paired_vs_baseline_first_edit (no edit=99)': {
                         'earlier': sum(a < b for a, b in paired), 'same': sum(a == b for a, b in paired),
                         'later': sum(a > b for a, b in paired)},
                     'per_task': per}
    rv['v2_2phase_scout_budget'] = {
        'cited': 'scout ignores "<=10 calls" and uses nearly the whole 28-call budget; fixer gets 0-3 calls, or none '
                 '(research/candidate-grades-20261017.md line 38)', **twop}
    return rv


def main():
    allruns = R.runs()
    for r in allruns.values():
        for s in r.get('sources', []):
            SOURCES[s['path']] = s['sha256']
    note(ROOT / 'research/r21-reset-20261026/runs_extract.json')
    twop = twophase(allruns)
    per_instr, graph, enforced, used_check = run_parts_2_3(allruns)
    rv = part1(twop)
    out = {'note': 'metadata only; see module docstring', 'excluded_task_ids': sorted(EXCL),
           'budget_counter_check (warning used == counted ordinal)': used_check,
           'part1_reverify': rv, 'part2_instructions': per_instr, 'part2_graph_usage': graph,
           'part2_twophase': twop, 'part2_warning_to_edit': warning_to_edit(allruns), 'part3_enforced': enforced, 'sources_sha256': dict(sorted(SOURCES.items()))}
    OUT.write_text(json.dumps(out, indent=1, default=str), encoding='utf-8')
    print('wrote', OUT.relative_to(ROOT), OUT.stat().st_size, 'bytes')
    print('budget counter check', used_check)
    for iid, d in per_instr.items():
        a, b1, b2 = d['arms_total'], d['baseline_same_run_v2_total'], d['baseline_all_other_v2_lineage_total']
        print(f"{iid:38s} {a['followed']:4d}/{a['applicable']:<4d} rate={a['rate']}  arms={len(d['arms'])}  "
              f"base_same={b1['followed']}/{b1['applicable']}  base_all={b2['followed']}/{b2['applicable']}  "
              f"no_next={a['no_next_call']}")
    for k, v in twop.items():
        print(k, {x: v[x] for x in ('episodes', 'scout_le_10_calls', 'scout_le_8_calls', 'fixer_reached',
                                     'fixer_first_call_is_edit', 'scout_calls_sorted', 'fixer_counted_calls_sorted')})


if __name__ == '__main__':
    sys.exit(main())
