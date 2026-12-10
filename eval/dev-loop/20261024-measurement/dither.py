"""Why does v2 end with no edit on tasks it can solve? Trace study (CPU; own traces, own patches; no gold/hidden tests).

Tasks: the 20 v2 has solved at least once in 8 runs. Runs: the 6 v2 arms with local traces.
'Right file' = a non-test file edited by any of our resolved runs (v2 or c32) for that task.
Per run: first call touching a right file, first source-edit call, what happened after, compactions
(prompt drops >30%), long thoughts (>1000 completion tokens), and how the run ended (call cap / time cap).
"""
import collections, json, re, statistics
from pathlib import Path

DEV = Path(__file__).resolve().parents[1]
O = json.loads(Path(__file__).with_name('outcomes.json').read_text())
tasks = sorted(next(iter(O.values())))
v2 = {k: v for k, v in O.items() if k.endswith('ext-budgetaware-v2')}
ever = [t for t in tasks if any(r[t]['resolved'] for r in v2.values())]
TEST = re.compile(r'(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$|conftest\.py$')
istest = lambda f: bool(TEST.search(f))
right = {t: sorted({f for r in O.values() for f in r[t]['patch_files'] if r[t]['resolved'] and not istest(f)}) for t in ever}
EDIT_CMD = re.compile(r"sed -i|<<\s*'?[A-Z]+'?|write_text\(|open\([^)]*['\"]w|>\s*[\w./-]+\.py\b|\bpatch\b -p|git apply")
CAP_S = 8 * 60 * 0.61


def calls_of(trace):
    out, prev_prompt = [], None
    for s in trace['steps']:
        if s['source'] != 'agent':
            continue
        m = s.get('metrics') or {}
        pt, ct = m.get('prompt_tokens') or 0, m.get('completion_tokens') or 0
        compaction = prev_prompt is not None and pt < 0.7 * prev_prompt
        prev_prompt = pt
        el = (s.get('extra') or {}).get('elapsed_s')
        obs = str((s.get('observation') or {}).get('content', ''))[:200]
        for c in s.get('tool_calls') or []:
            a = c.get('arguments') or {}
            out.append({'tool': c['function_name'], 'args': a, 'text': json.dumps(a), 't': el, 'ct': ct,
                        'compaction': compaction, 'obs_err': '"status": "error"' in obs})
            ct, compaction = 0, False
    return out


def touches(c, files):
    return any(n in c['text'] for n in files + [f.split('/')[-1] for f in files])


def is_edit(c, files):
    if c['tool'] in ('edit_file', 'write_file'):
        fp = c['args'].get('filepath', '')
        return not istest(fp) and not fp.startswith('/tmp') and not c['obs_err']
    if c['tool'] == 'run_command':
        return bool(EDIT_CMD.search(c['args'].get('command', ''))) and touches(c, files) and not c['obs_err']
    return False


def kind(c, files):
    cmd = c['args'].get('command', '') if c['tool'] == 'run_command' else ''
    if is_edit(c, files):
        return 'edit'
    if c['tool'] in ('edit_file', 'write_file'):
        return 'failed_edit'
    if c['tool'] == 'read_file' or re.search(r'\bsed -n|\bcat |\bhead |\btail |\bnl ', cmd):
        return 'read_right' if touches(c, files) else 'read_other'
    if re.search(r'\bgrep\b|git grep|\bfind\b|ls-files|\bls\b', cmd):
        return 'search'
    if re.search(r'pytest|unittest|python3? -c|python3? -m|python3? \S+\.py', cmd):
        return 'run_probe'
    return 'other'


def trace_path(runname, rel):
    for p in (DEV / runname).rglob(Path(rel).name):
        s = str(p).replace(chr(92), '/')
        if '/download/' not in s and s.endswith(rel.split('/', 1)[-1]):
            return p
    return None


rows = []
for key, run in v2.items():
    runname = key.split('|')[0]
    for t in ever:
        r = run[t]
        tp = trace_path(runname, r['trace'])
        if tp is None:
            continue
        cs = calls_of(json.loads(tp.read_text(encoding='utf-8')))
        files = right[t]
        src_patch = [f for f in r['patch_files'] if not istest(f)]
        group = 'SOLVED' if r['resolved'] else ('FAIL_EDIT' if src_patch else 'FAIL_NOEDIT')
        first_touch = next((i + 1 for i, c in enumerate(cs) if touches(c, files)), None)
        first_edit = next((i + 1 for i, c in enumerate(cs) if is_edit(c, files)), None)
        kinds = [kind(c, files) for c in cs]
        end = 'call_cap' if len(cs) >= 28 else ('time_cap' if (r['seconds'] or 0) >= CAP_S * 0.95 else 'stopped')
        long_time, prev = 0.0, 0.0
        for c in cs:
            if c['t'] is not None:
                if c['ct'] > 1000:
                    long_time += c['t'] - prev
                prev = c['t']
        rows.append({'run': runname, 'task': t, 'group': group, 'calls': len(cs), 'seconds': round(r['seconds'] or 0),
                     'end': end, 'first_touch': first_touch, 'first_edit': first_edit,
                     'kinds': kinds, 'compactions': sum(c['compaction'] for c in cs),
                     'long_thoughts': sum(1 for c in cs if c['ct'] > 1000),
                     'long_thought_share': round(long_time / max(1, r['seconds'] or 1), 2)})
Path(__file__).with_name('dither-rows.json').write_text(json.dumps(rows, indent=1))

med = lambda xs: statistics.median(xs) if xs else None
g = collections.defaultdict(list)
for r in rows:
    g[r['group']].append(r)
print('rows', len(rows), {k: len(v) for k, v in g.items()}, '| tasks', len(ever), '| runs with traces', len({r['run'] for r in rows}))
for name in ('SOLVED', 'FAIL_EDIT', 'FAIL_NOEDIT'):
    rs = g[name]
    print(f"{name:12s} n={len(rs):3d} first_touch med {med([r['first_touch'] for r in rs if r['first_touch']])} "
          f"| never touched {sum(1 for r in rs if not r['first_touch'])} | first_edit med {med([r['first_edit'] for r in rs if r['first_edit']])} "
          f"| calls med {med([r['calls'] for r in rs])} | end {dict(collections.Counter(r['end'] for r in rs))} "
          f"| compactions med {med([r['compactions'] for r in rs])} | long-thought share med {med([r['long_thought_share'] for r in rs])}")


def bucket(r):
    if not r['first_touch']:
        return 'A never touched the right file'
    if r['first_touch'] >= 15:
        return 'B found it late (call >= 15)'
    if r['end'] == 'time_cap' and r['calls'] < 20:
        return 'D found it, then ran out of time with < 20 calls'
    return 'C found it by call 14, used the calls, never edited'


ne = g['FAIL_NOEDIT']
print('\nNO-EDIT failures on solvable tasks:', dict(collections.Counter(bucket(r) for r in ne)))
for label, pool in (('no-edit, found by call 14', [r for r in ne if r['first_touch'] and r['first_touch'] < 15]),
                    ('solved', g['SOLVED'])):
    agg = collections.Counter()
    for r in pool:
        stop = r['first_edit'] - 1 if (label == 'solved' and r['first_edit']) else len(r['kinds'])
        agg.update(r['kinds'][r['first_touch'] - 1:stop] if r['first_touch'] else [])
    tot = sum(agg.values()) or 1
    print(f'{label}: calls between first touch and first edit (or end):',
          {k: f'{v} ({100 * v / tot:.0f}%)' for k, v in agg.most_common()}, f'| per run {tot / max(1, len(pool)):.1f}')
print('solved: calls from first touch to first edit, median',
      med([r['first_edit'] - r['first_touch'] for r in g['SOLVED'] if r['first_touch'] and r['first_edit'] and r['first_edit'] >= r['first_touch']]))
