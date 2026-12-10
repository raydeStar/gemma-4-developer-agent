"""R21 extractor: structural metadata only from existing bench summaries and agent traces.

Reads, per row: resolved, status, harness error category, duration, call counts, test exit code,
patch length (never the patch text), and from the agent's own ATIF trace: per-step timestamps,
tool names, token counts, message/argument character LENGTHS, and the harness-produced tool
status fields (status / error_type / the numeric "(used/max used)" in budget_warning).
Never reads or prints patch text, test_output_tail, task prompts, thoughts or tool output text.
No hidden tests, gold patches, fastapi_14482 or holdout task content are opened.

Run: python -I research/r21-reset-20261026/extract_runs.py   (from the workspace root)
Output: research/r21-reset-20261026/runs_extract.json
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / 'runs_extract.json'
DL = 'eval/dev-loop/'

# name, summary root (dir containing summary.json or groups/), time_scale, hardware note, family
RUNS = [
    ('c32_r1', DL + '20261024-c32/evidence-r1/evidence/working/full54', 'Vertex A100-40 conc2'),
    ('c32_r2', DL + '20261024-c32/evidence-r2/evidence/working/full54', 'Vertex A100-40 conc2'),
    ('c32_r3', DL + '20261024-c32/kaggle-l4/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32/working/full54', 'Kaggle 4xL4 conc2'),
    ('c32_r4', DL + '20261024-c32/kaggle-l4-swing16/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32/working/full54', 'Kaggle 4xL4 conc2'),
    ('lean_r1', DL + '20261025-c32lean/kaggle-l4/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32-lean/working/full54', 'Kaggle 4xL4 conc2'),
    ('v2fast6', DL + '20261017/full54-v2fast6-vs-v2-hostedcap/evidence/working/full54', 'Colab A100-40 conc2'),
    ('notes_think', DL + '20261017/screen-notes-think/evidence/working/full54', 'Colab A100-40 conc4'),
    ('v2act_r1', DL + '20261019/full54-v2act-vs-v2-r1/evidence/evidence/working/full54', 'Colab A100-80 conc2'),
    ('v2act_r2', DL + '20261019/full54-v2act-vs-v2-r2-vertex/evidence/evidence/working/full54', 'Vertex A100-40 conc2'),
    ('twophase', DL + '20261019/screen-2phase/evidence/evidence/working/full54', 'Colab A100-80 conc4'),
    ('v2act_screen', DL + '20261019/screen-v2act/evidence/evidence/working/full54', 'Colab A100-40 conc4'),
    ('cproof', DL + '20261020/full54-cproof-r1-vertex/evidence/final/evidence/working/full54', 'Vertex A100-40 conc3'),
    ('locator', DL + '20261020/full54-locator-probe-r1b-vertex/evidence/evidence/working/full54', 'Vertex A100-40 conc3'),
    ('temp_r1', DL + '20261020/full54-temp-r1-vertex/evidence/evidence/working/full54', 'Vertex A100-40 conc3'),
    ('bf_l4', 'eval/kaggle-heldout-bench/out-v5/z/working/full54', 'Kaggle 4xL4 conc2'),
    ('bf_colab', DL + 'full54-v5l-vs-budgetfit-20261016/return/working/full54', 'Colab A100-80 conc2'),
]

COUNTED = {'run_command', 'read_file', 'edit_file', 'write_file',
           'get_code_neighbors', 'search_similar_code', 'get_code_subgraph'}
USED_RE = re.compile(r'\((\d+)/(\d+) used\)')
VLLM_KEYS = ('vllm:generation_tokens_total', 'vllm:request_success_total', 'vllm:prompt_tokens_total',
             'vllm:inter_token_latency_seconds_sum', 'vllm:inter_token_latency_seconds_count',
             'vllm:e2e_request_latency_seconds_sum', 'vllm:request_prefill_time_seconds_sum',
             'vllm:request_prefill_time_seconds_count', 'vllm:request_decode_time_seconds_sum',
             'vllm:prompt_tokens_cached_total')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def err_cat(msg):
    m = (msg or '').lower()
    if not m:
        return None
    if 'session timeout' in m:
        return 'time_cap'
    if 'tool call budget' in m:
        return 'call_cap'
    if 'turns budget' in m or 'llm turns' in m:
        return 'turn_cap'
    if 'without calling submit_patch' in m:
        return 'no_submit_no_diff'
    return 'other'


def obs_meta(obs):
    """Harness status fields only."""
    if not obs:
        return None, None, None
    c = obs.get('content')
    try:
        j = json.loads(c) if isinstance(c, str) else c
    except Exception:
        return 'unparsed', None, None
    if not isinstance(j, dict):
        return 'nondict', None, None
    used = None
    bw = j.get('budget_warning')
    if isinstance(bw, str):
        m = USED_RE.search(bw)
        if m:
            used = int(m.group(1))
    if 'status' not in j and 'error' in j:
        return 'adk_error', None, used
    return j.get('status'), j.get('error_type'), used


def obs_cmd_meta(obs):
    """run_command harness fields only: exit_code, and whether the harness error text says it timed out."""
    if not obs:
        return None, None
    try:
        j = json.loads(obs.get('content')) if isinstance(obs.get('content'), str) else obs.get('content')
    except Exception:
        return None, None
    if not isinstance(j, dict):
        return None, None
    em = j.get('error_message') if isinstance(j.get('error_message'), str) else ''
    return j.get('exit_code'), bool(re.search(r'timed? ?out', em[:300], re.I))


SKEL_KEEP = re.compile(r'^(-{1,2}[A-Za-z][\w-]*=?|timeout|python3?|pytest|pip3?|install|git|grep|sed|cat|head|tail|'
                       r'find|ls|cd|&&|\|\||\||;|-m|-c|-k|-x|-q|-v|-n|tox|make|uv|poetry|setup\.py|bash|sh|rg|wc|'
                       r'diff|status|ls-files|show|log|apply|checkout|stash|[0-9]+s?)$')


def cmd_meta(cmd):
    """Category label + token skeleton of the agent's own shell command (paths/strings/code masked)."""
    if not isinstance(cmd, str):
        return None, None, None
    first = cmd.strip().splitlines()[0] if cmd.strip() else ''
    low = cmd.lower()
    tmo = re.search(r'\btimeout\s+(\d+)', first)
    if re.search(r'\bpip3?\s+install\b|setup\.py\s+(develop|install)|\buv\s+pip\b|poetry\s+install', low):
        cat = 'install'
    elif re.search(r'\bpytest\b|-m\s+pytest|\btox\b|unittest', low):
        if re.search(r'\s-k\s|::', cmd):
            cat = 'pytest_selected'      # -k or node id
        elif re.search(r'\S+\.py\b', first):
            cat = 'pytest_file'          # one or more test files, no selection
        else:
            cat = 'pytest_broad'         # directory or whole suite
    elif re.search(r"python3?\s+-\s*<<|python3?\s+<<|<<\s*'?EOF", cmd) and re.search(r'write|replace|open\(', low):
        cat = 'python_heredoc_edit'
    elif re.search(r'\bpython3?\s+-c\b|\bpython3?\s+-\s*<<|\bpython3?\s+<<', cmd):
        cat = 'python_inline'
    elif re.search(r'\bpython3?\s+\S+\.py', cmd):
        cat = 'python_script'
    elif re.search(r'\bsed\s+-i\b|>\s*\S+\.py\b|\bpatch\b|git\s+apply', cmd):
        cat = 'shell_edit'
    elif re.search(r'\bgit\s+(diff|status|show|log|stash|checkout)\b', cmd):
        cat = 'git'
    elif re.search(r'\b(grep|rg|find|ls|git\s+grep|git\s+ls-files)\b', cmd):
        cat = 'search'
    elif re.search(r'\b(sed\s+-n|cat|head|tail|nl|awk)\b', cmd):
        cat = 'read'
    else:
        cat = 'other'
    toks = re.split(r'\s+', first.strip())[:14]
    skel = ' '.join(t if SKEL_KEEP.match(t) else ('<path>' if '/' in t or t.endswith('.py') else '<x>') for t in toks)
    skel = re.sub(r'(<x> ?)+', '<x> ', skel).strip()
    return cat, skel[:90], int(tmo.group(1)) if tmo else None


def args_chars(args):
    if not isinstance(args, dict):
        return len(str(args or ''))
    return sum(len(str(k)) + len(v if isinstance(v, str) else json.dumps(v)) for k, v in args.items())


def parse_trace(path):
    d = json.loads(Path(path).read_text(encoding='utf-8'))
    t0 = None
    steps = []
    for s in d.get('steps', []):
        ex = s.get('extra') or {}
        et = ex.get('event_type')
        if et == 'task_prompt':
            t0 = ex.get('elapsed_s')
            continue
        if s.get('source') == 'system' and et == 'system_instruction':
            continue
        tcs = s.get('tool_calls') or []
        ob = s.get('observation')
        status, etype, used = obs_meta(ob)
        m = s.get('metrics') or {}
        fn = tcs[0].get('function_name') if tcs else None
        counted = bool(fn in COUNTED and status not in (None, 'adk_error', 'unparsed', 'nondict')
                       and etype != 'BudgetExceeded')
        if fn in COUNTED and ob is None:
            counted = None  # in flight when the episode ended (cancelled); resolved by the analysis
        extra = {}
        if fn == 'run_command':
            cat, skel, tmo = cmd_meta((tcs[0].get('arguments') or {}).get('command'))
            ec, tmo_hit = obs_cmd_meta(ob)
            extra = {'cc': cat, 'sk': skel, 'tmo': tmo, 'ec': ec, 'th': tmo_hit}
        steps.append({**extra,
            'src': s.get('source'), 'et': et, 't': ex.get('elapsed_s'),
            'to': (ob.get('extra') or {}).get('elapsed_s') if ob else None,
            'fn': fn, 'ntc': len(tcs), 'ac': sum(args_chars(tc.get('arguments')) for tc in tcs),
            'mc': len(s.get('message') or ''), 'ct': m.get('completion_tokens'), 'pt': m.get('prompt_tokens'),
            'st': status, 'ety': etype, 'used': used, 'cnt': counted,
        })
    return t0, steps


def load_rows(root):
    root = ROOT / root
    top = root / 'summary.json'
    sources = []
    rows, cfg = {}, None
    summaries = ([top] if top.exists() else []) + sorted((root / 'groups').glob('*/summary.json'))
    for p in summaries:
        d = json.loads(p.read_text(encoding='utf-8'))
        sources.append({'path': str(p.relative_to(ROOT)).replace('\\', '/'), 'sha256': sha(p)})
        cfg = cfg or d.get('config', {})
        for r in d.get('runs', []):
            key = (r.get('bundle'), r.get('task'))
            if key in rows or key[0] is None:
                continue
            rows[key] = (r, p.parent)
    return cfg, rows, sources


def find_trace(root, group_dir, r):
    tp = r.get('trace_path') or ''
    tail = tp.split('/full54/', 1)[-1] if '/full54/' in tp else None
    cands = []
    if tail:
        cands.append(ROOT / root / tail)
    cands.append(group_dir / 'results' / r['bundle'] / 'traces' / f"trace_{r['task']}.json")
    for c in cands:
        if c.exists():
            return c
    return None


def main():
    out = {'note': 'structural metadata only; see module docstring', 'runs': {}}
    for name, root, hw in RUNS:
        if not (ROOT / root).exists():
            print('missing', name, root)
            continue
        cfg, rows, sources = load_rows(root)
        ts = float(cfg.get('time_scale') or 1.0)
        recs = []
        ntr = 0
        for (bundle, task), (r, gdir) in sorted(rows.items()):
            if 'exception' in r or r.get('skipped'):
                recs.append({'bundle': bundle, 'task': task, 'infra': True})
                continue
            rec = {
                'bundle': bundle, 'task': task, 'resolved': bool(r.get('resolved')), 'status': r.get('status'),
                'err': err_cat(r.get('error_message')), 'dur': r.get('duration_seconds'),
                'wall': r.get('wall_seconds'), 'tool_calls': r.get('tool_calls'),
                'llm_calls': r.get('total_llm_calls'), 'exit': r.get('test_exit_code'),
                'patch_chars': r.get('patch_chars'),
                'vllm': {k: (r.get('vllm_delta') or {}).get(k) for k in VLLM_KEYS},
                'vllm_shared': r.get('vllm_delta_shared'),
            }
            tp = find_trace(root, gdir, r)
            if tp is not None:
                t0, steps = parse_trace(tp)
                rec['t0'], rec['steps'] = t0, steps
                ntr += 1
            recs.append(rec)
        cap = 8 * 60 * ts  # v2/c32/budget-fit all use max_time_minutes 8
        limits = {}
        for b in sorted({k[0] for k in rows}):
            cands = list((ROOT / root / 'agents' / b).glob('eval_config.yaml')) + \
                list((ROOT / root).glob(f'groups/*/agents/{b}/eval_config.yaml'))
            if cands:
                txt = cands[0].read_text(encoding='utf-8')
                g = lambda k: (re.search(rf'{k}:\s*([0-9.]+)', txt) or [None, None])[1]
                limits[b] = {'max_tool_calls': g('max_tool_calls'), 'max_time_minutes': g('max_time_minutes')}
                sp = cands[0].parent / 'configs' / 'sampling.yaml'
                if sp.exists():
                    st = sp.read_text(encoding='utf-8')
                    limits[b]['thinking_budget'] = (re.search(r'thinking_budget:\s*(\d+)', st) or [None, None])[1]
                    limits[b]['max_output_tokens'] = (re.search(r'max_output_tokens:\s*(\d+)', st) or [None, None])[1]
        out['runs'][name] = {'root': root, 'hw': hw, 'time_scale': ts, 'cap_s': cap, 'limits': limits,
                             'concurrency': cfg.get('concurrency'), 'bundles': cfg.get('bundles'),
                             'n_rows': len(recs), 'n_traced': ntr, 'sources': sources, 'rows': recs}
        print(f'{name:13s} ts={ts:<5} cap={cap:6.1f}s rows={len(recs):4d} traced={ntr:4d} bundles={cfg.get("bundles")}')
    OUT.write_text(json.dumps(out, separators=(',', ':')), encoding='utf-8')
    print('wrote', OUT, OUT.stat().st_size, 'bytes')


if __name__ == '__main__':
    sys.exit(main())
