"""Readout for the Friday runs, applying each run's rule as fixed before results.

  python -I eval/dev-loop/20261030-friday/readout_friday.py optA <run root>
  python -I eval/dev-loop/20261030-friday/readout_friday.py optB <run root> --c32-7m-vs-v2-duration-ratio 0.9146
  python -I eval/dev-loop/20261030-friday/readout_friday.py confirm <run root> <second run root>
  python -I eval/dev-loop/20261030-friday/readout_friday.py confirm-c32 <run root> <second run root>
  python -I eval/dev-loop/20261030-friday/readout_friday.py info23-c32-7m5 <run root> [<second run root>]
  python -I eval/dev-loop/20261030-friday/readout_friday.py info23-v2-shell <run root> [<second run root>]
  python -I eval/dev-loop/20261030-friday/readout_friday.py info23-v2-reads60 <run root> [<second run root>]
  python -I eval/dev-loop/20261030-friday/readout_friday.py confirm-reads60 <run root> <second run root>
  python -I eval/dev-loop/20261030-friday/readout_friday.py confirm-c32reads60 <run root> <second run root>

Reuses eval/dev-loop/20261026-c32-7m/readout.py (metadata only: resolved flags, error categories, durations, trace
timestamps). Rules:
  optA / optB (eval/dev-loop/20261027-thinking-light/README.md):
    ADVANCE  net >= 0, no paired loss on the 5 v2-stable tasks, agent time <= control -5%
             (optB also: chained total duration <= 0.95 x v2)
    PARK     net <= -2, or a stable-task loss, or agent time > control -2%
    else INCONCLUSIVE; an incomplete panel is INCONCLUSIVE.
  confirm (README.md in this folder): pooled over both declared full54 runs, c32-7m vs v2
    CONFIRMED  pooled net >= +3        PARK  pooled net <= -3
    pooled net -2..+2: WALL-SAFE EQUIVALENT if pooled total duration <= 0.95 x v2, else SOLVE-EQUIVALENT, NOT WALL-SAFE
    Fewer than two runs, or any incomplete run, is INCONCLUSIVE; every attempt is kept in the output.
  v24 (ext-idris-v24 vs v2 on swing20; owner-approved 27 Oct, before any result):
    ADVANCE  net >= +2, no paired loss on the 5 v2-stable tasks, total duration <= v2's
    PARK     net <= -1, or a stable-task loss, or total duration > v2 +5%
    else INCONCLUSIVE; an incomplete panel is INCONCLUSIVE.
  confirm-c32 (owner F2, 29 Oct, before any result; research/second-pick-20261029/SECOND_PICK_2026-10-29.md section 5b):
    pooled over both declared full54 runs, c32 vs v2, the same panel and pooling as confirm
    CONFIRMED      pooled net >= +3: keep c32 on every upload slot; final picks favour c32
    CONSISTENT     pooled net -2..+2: keep c32 on every upload slot
    NOT CONFIRMED  pooled net <= -3: recommend reverting the queue to leader repeats, picks by public score
    Fewer than two runs, or any incomplete run, is INCONCLUSIVE. Reports the six-run net with c32's four earlier runs.
  info23-* (screening pipeline, owner 29 Oct "Proceed with all free options"; eval/dev-loop/PIPELINE_2026-10-29.md):
    the frozen 23-task panel, candidate vs v2. After pair 1: net <= -3 PARK (stop), else run pair 2.
    Pooled over two pairs: >= +3 ADVANCE to the full54 confirmation; +1..+2 HOLD (third pair only on the owner's word);
    <= 0 PARK. An incomplete pair is INCONCLUSIVE. Reports the pooled total-duration ratio vs v2 (wall evidence).
  info23-v2-shell (Codex T1, a time donor; fixed 31 Oct before any T1 run): the info23 rule above, unchanged, plus
    over two complete pairs: DONOR if pooled total duration <= 0.92 x v2 and pooled net >= 0 (Codex's predeclared
    target, research/ai-briefs-20261029/REPLY_CODEX_CANDIDATES.md); then the same interface with 32 calls (Codex #1)
    gets its own screen. Otherwise NOT A DONOR, and T1 is not tuned and re-run. Also reports, per arm, model turns,
    completion tokens, reads, searches, edit attempts and failures, and calls to undeclared tools (report only).
  info23-v2-reads60 (bounded reads; fixed 1 Nov before any run, research/candidates-20261101/SHORTLIST_2026-11-01.md):
    the info23 rule above, unchanged, no extra label. Report only, per arm: the counters above plus read_file calls,
    those without end_line (open-ended), those spanning more than 60 lines, and compactions (prompt-token drops).
  confirm-reads60 (owner 7 Nov "Yes, at reset", after the info23 ADVANCE; fixed 7 Nov before any full54 run;
    eval/dev-loop/20261030-friday/README.md): pooled over both declared full54 runs, v2-reads60 vs v2, the same panel and
    pooling as confirm-c32. CONFIRMED pooled net >= +3; CONSISTENT -2..+2; NOT CONFIRMED <= -3. Fewer than two runs, or
    any incomplete run, is INCONCLUSIVE. No queue or final-pick action is attached: those are the owner's decisions.
    Report only: pooled duration ratio, the net per repository (pydicom against the rest, since the screens' +6 was
    all pydicom), and per root the mechanism and read-shape counters of info23-v2-reads60.
  confirm-c32reads60 (owner 9 Nov "Yes, switch it": replaces confirm-reads60 at the 14 Nov reset; fixed 9 Nov before
    any v2-c32-reads60 run; eval/dev-loop/20261030-friday/README.md): pooled over both declared full54 runs,
    v2-c32-reads60 vs v2-c32, the same thresholds, pooling and reports as confirm-reads60. next_step: CONFIRMED ->
    rerun the slot model with the measured pooled duration ratio, then put the queue switch to the owner (never
    automatic); any other label -> c32 stays on every slot and no switch is proposed.
  All (owner, 27 Oct, before any result): a positive label (ADVANCE / CONFIRMED) must also hold with flagged tasks
  (test exit 2/4) removed, otherwise INCONCLUSIVE.

  python -I eval/dev-loop/20261030-friday/readout_friday.py v24 <run root>
"""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'eval/dev-loop/20261026-c32-7m'))
import readout as base  # noqa: E402

OUT = HERE  # base.main writes its intermediate readout.json here, never over the 26 Oct c32-7m readout
CAPS = {'ext-budgetaware-v2': 8, 'v2-k1024': 8, 'v2-c32-7m': 7, 'v2-c32-7m-k1024': 7, 'ext-idris-v24': 8, 'v2-c32': 8, 'v2-c32-7m5': 7.5, 'v2-shell': 8, 'v2-reads60': 8, 'v2-c32-reads60': 8}
ARMS = {'optA': ('ext-budgetaware-v2', 'v2-k1024'), 'optB': ('v2-c32-7m', 'v2-c32-7m-k1024'),
        'confirm': ('ext-budgetaware-v2', 'v2-c32-7m'), 'v24': ('ext-budgetaware-v2', 'ext-idris-v24'),
        'confirm-c32': ('ext-budgetaware-v2', 'v2-c32'), 'info23-c32-7m5': ('ext-budgetaware-v2', 'v2-c32-7m5'),
        'info23-v2-shell': ('ext-budgetaware-v2', 'v2-shell'), 'info23-v2-reads60': ('ext-budgetaware-v2', 'v2-reads60'),
        'confirm-reads60': ('ext-budgetaware-v2', 'v2-reads60'), 'confirm-c32reads60': ('v2-c32', 'v2-c32-reads60')}
SWING20 = list(base.PANEL)
STABLE5 = list(base.STABLE)
CONFIRM_QUEUE = json.loads((HERE / 'confirm-full54-c327m-vs-v2/dataset/queue.json').read_text())
FULL54 = sorted(CONFIRM_QUEUE['configs']['full54']['tasks'])  # the frozen manifest, not whatever rows came back
WALL_SAFE_MAX = 0.95
DONOR_MAX = 0.92  # info23-v2-shell only: Codex T1's time target, fixed 31 Oct before any T1 run
# c32's four earlier paired runs (eval/dev-loop/20261024-c32/READOUT_2026-10-24.md): r1, r2 Vertex full54; r3 L4 full54; r4 L4 swing16
EARLIER_C32_NETS = (-3, 8, 3, 3)
INFO23 = sorted(json.loads((HERE / 'info23-c32-7m5-vs-v2/dataset/queue.json').read_text())['configs']['full54']['tasks'])


def run_one(kind, root):
    control, candidate = ARMS[kind]
    base.CONTROL, base.CANDIDATE = control, candidate
    base.CAP_MIN = {b: CAPS[b] for b in ARMS[kind]}
    base.PANEL = FULL54 if kind in ('confirm', 'confirm-c32', 'confirm-reads60', 'confirm-c32reads60') else INFO23 if kind.startswith('info23') else SWING20
    base.STABLE = [t for t in STABLE5 if t in base.PANEL]
    base.HERE = OUT
    base.main(root)
    r = json.loads((OUT / 'readout.json').read_text())
    r.pop('verdict', None)  # the 26 Oct screen's rule; this script applies its own below
    if r.get('complete'):
        _, raw, _ = base.ex.load_rows(root)
        r['duration_seconds'] = {b: round(sum(raw[(b, t)][0].get('duration_seconds') or 0 for t in base.PANEL), 1)
                                 for b in (control, candidate)}
    return r


def ab_rule(s, chained):
    t = s['agent_time_change_pct']
    stable_losses = [x for x in s['losses'] if x in STABLE5]
    if t is None:
        return 'INCONCLUSIVE'
    if s['net'] <= -2 or stable_losses or t > -2:
        return 'PARK'
    if s['net'] >= 0 and t <= -5 and (chained is None or chained <= 0.95):
        return 'ADVANCE'
    return 'INCONCLUSIVE'


def chain(ratio, s):
    return None if ratio is None else round(ratio * (1 + s['duration_change_pct'] / 100), 4)


def ab_verdict(r, ratio=None):
    """optA / optB. ratio is c32-7m / v2 total duration (optB only)."""
    if not r.get('complete'):
        return 'INCONCLUSIVE (incomplete or infrastructure rows)'
    v = ab_rule(r['all'], chain(ratio, r['all']))
    if v == 'ADVANCE' and r.get('flagged_tasks'):
        s = r['sensitivity_without_flagged']
        if ab_rule(s, chain(ratio, s)) != 'ADVANCE':
            return 'INCONCLUSIVE (ADVANCE does not hold without flagged tasks)'
    return v


def v24_rule(s):
    d = s['duration_change_pct']
    stable_losses = [x for x in s['losses'] if x in STABLE5]
    if d is None:
        return 'INCONCLUSIVE'
    if s['net'] <= -1 or stable_losses or d > 5:
        return 'PARK'
    if s['net'] >= 2 and d <= 0:
        return 'ADVANCE'
    return 'INCONCLUSIVE'


def v24_verdict(r):
    if not r.get('complete'):
        return 'INCONCLUSIVE (incomplete or infrastructure rows)'
    v = v24_rule(r['all'])
    if v == 'ADVANCE' and r.get('flagged_tasks') and v24_rule(r['sensitivity_without_flagged']) != 'ADVANCE':
        return 'INCONCLUSIVE (ADVANCE does not hold without flagged tasks)'
    return v


def confirm_verdict(results):
    out = {'attempts': len(results), 'complete': [bool(r.get('complete')) for r in results]}
    if len(results) != 2:
        return dict(out, verdict='INCONCLUSIVE (needs both declared full54 runs)')
    if not all(out['complete']):
        return dict(out, verdict='INCONCLUSIVE (an incomplete run)')
    control, candidate = ARMS['confirm']
    net = sum(r['all']['net'] for r in results)
    ratio = round(sum(r['duration_seconds'][candidate] for r in results) /
                  sum(r['duration_seconds'][control] for r in results), 4)
    out.update(pooled_net=net, pooled_duration_ratio=ratio,
               per_run_duration_change_pct=[r['all']['duration_change_pct'] for r in results])
    if net >= 3:
        v = 'CONFIRMED'
        if any(r.get('flagged_tasks') for r in results):
            out['pooled_net_without_flagged'] = sum(r['sensitivity_without_flagged']['net'] for r in results)
            if out['pooled_net_without_flagged'] < 3:
                v = 'INCONCLUSIVE (CONFIRMED does not hold without flagged tasks)'
    elif net <= -3:
        v = 'PARK'
    else:
        v = 'WALL-SAFE EQUIVALENT' if ratio <= WALL_SAFE_MAX else 'SOLVE-EQUIVALENT, NOT WALL-SAFE'
    return dict(out, verdict=v)


def confirm_c32_verdict(results):
    out = {'attempts': len(results), 'complete': [bool(r.get('complete')) for r in results]}
    if len(results) != 2:
        return dict(out, verdict='INCONCLUSIVE (needs both declared full54 runs)')
    if not all(out['complete']):
        return dict(out, verdict='INCONCLUSIVE (an incomplete run)')
    control, candidate = ARMS['confirm-c32']
    net = sum(r['all']['net'] for r in results)
    ratio = round(sum(r['duration_seconds'][candidate] for r in results) /
                  sum(r['duration_seconds'][control] for r in results), 4)
    out.update(pooled_net=net, pooled_duration_ratio=ratio,
               per_run_duration_change_pct=[r['all']['duration_change_pct'] for r in results],
               six_run_net=net + sum(EARLIER_C32_NETS))
    if net >= 3:
        v = 'CONFIRMED: keep c32 on every slot; final picks favour c32'
        if any(r.get('flagged_tasks') for r in results):
            out['pooled_net_without_flagged'] = sum(r['sensitivity_without_flagged']['net'] for r in results)
            if out['pooled_net_without_flagged'] < 3:
                v = 'INCONCLUSIVE (CONFIRMED does not hold without flagged tasks): keep c32 on every slot'
    elif net <= -3:
        v = 'NOT CONFIRMED: recommend reverting the queue to leader repeats, picks by public score'
    else:
        v = 'CONSISTENT: keep c32 on every slot'
    return dict(out, verdict=v)


def repo_net(results):
    """Pooled net per repository (task id prefix), from each run's win and loss lists."""
    net = {}
    for r in results:
        for key, sign in (('wins', 1), ('losses', -1)):
            for t in r['all'].get(key, []):
                net[t.split('_')[0]] = net.get(t.split('_')[0], 0) + sign
    return dict(sorted(net.items()))


def confirm_reads60_verdict(results, kind='confirm-reads60'):
    out = {'attempts': len(results), 'complete': [bool(r.get('complete')) for r in results]}
    if len(results) != 2:
        return dict(out, verdict='INCONCLUSIVE (needs both declared full54 runs)')
    if not all(out['complete']):
        return dict(out, verdict='INCONCLUSIVE (an incomplete run)')
    control, candidate = ARMS[kind]
    net = sum(r['all']['net'] for r in results)
    ratio = round(sum(r['duration_seconds'][candidate] for r in results) /
                  sum(r['duration_seconds'][control] for r in results), 4)
    by_repo = repo_net(results)
    out.update(pooled_net=net, pooled_duration_ratio=ratio,
               per_run_duration_change_pct=[r['all']['duration_change_pct'] for r in results],
               net_by_repo=by_repo, net_pydicom=by_repo.get('pydicom', 0),
               net_other_repos=sum(v for k, v in by_repo.items() if k != 'pydicom'))
    if net >= 3:
        v = 'CONFIRMED'
        if any(r.get('flagged_tasks') for r in results):
            out['pooled_net_without_flagged'] = sum(r['sensitivity_without_flagged']['net'] for r in results)
            if out['pooled_net_without_flagged'] < 3:
                v = 'INCONCLUSIVE (CONFIRMED does not hold without flagged tasks)'
    elif net <= -3:
        v = 'NOT CONFIRMED'
    else:
        v = 'CONSISTENT'
    return dict(out, verdict=v)


def confirm_c32reads60_verdict(results):
    out = confirm_reads60_verdict(results, 'confirm-c32reads60')
    out['next_step'] = ('rerun the slot model (research/plan-20261108/slots_1108.py) with the measured pooled duration '
                        'ratio; the queue switch to v2-c32-reads60 is the owner decision' if out['verdict'] == 'CONFIRMED'
                        else 'v2-c32 stays on every upload slot; no switch is proposed')
    return out


def screen_verdict(kind, results):
    out = {'attempts': len(results), 'complete': [bool(r.get('complete')) for r in results]}
    if not results or len(results) > 2:
        return dict(out, verdict='INCONCLUSIVE (needs one or two declared pairs)')
    if not all(out['complete']):
        return dict(out, verdict='INCONCLUSIVE (an incomplete pair)')
    control, candidate = ARMS[kind]
    net = sum(r['all']['net'] for r in results)
    ratio = round(sum(r['duration_seconds'][candidate] for r in results) /
                  sum(r['duration_seconds'][control] for r in results), 4)
    out.update(pooled_net=net, pooled_duration_ratio=ratio, duration_at_or_under_wall_line=ratio <= WALL_SAFE_MAX)
    if len(results) == 1:
        return dict(out, verdict='PARK (stopped after pair 1)' if net <= -3 else 'CONTINUE: run pair 2')
    if net >= 3:
        v = 'ADVANCE to the full54 confirmation'
        if any(r.get('flagged_tasks') for r in results):
            out['pooled_net_without_flagged'] = sum(r['sensitivity_without_flagged']['net'] for r in results)
            if out['pooled_net_without_flagged'] < 3:
                v = 'INCONCLUSIVE (ADVANCE does not hold without flagged tasks)'
    elif net <= 0:
        v = 'PARK'
    else:
        v = "HOLD: a third pair only on the owner's word"
    if kind == 'info23-v2-shell':
        out['donor'] = ('DONOR: stage the shell interface with 32 calls (Codex #1) for its own screen'
                        if ratio <= DONOR_MAX and net >= 0 else 'NOT A DONOR')
    return dict(out, verdict=v)


def declared_tools(root, bundle):
    lines = (Path(root) / 'agents' / bundle / 'agent.yaml').read_text().splitlines()
    tools, i = set(), lines.index('tools:') + 1
    while i < len(lines) and lines[i].startswith('  - '):
        tools.add(lines[i][4:].strip())
        i += 1
    return tools


def mechanism(kind, root):
    """Report only: per arm over the panel, how the episodes spent their turns (metadata from the traces)."""
    _, raw, _ = base.ex.load_rows(root)
    out = {}
    for b in ARMS[kind]:
        tools = declared_tools(root, b)
        m = dict(episodes_traced=0, model_turns=0, completion_tokens=0, tool_calls=0, undeclared_tool_calls=0,
                 reads=0, searches=0, edit_attempts=0, edit_failures=0)
        for t in base.PANEL:
            r, gdir = raw[(b, t)]
            path = base.ex.find_trace(root, gdir, r)
            if path is None:
                continue
            m['episodes_traced'] += 1
            for st in base.ex.parse_trace(path)[1]:
                if st['src'] != 'agent':
                    continue
                m['model_turns'] += 1
                m['completion_tokens'] += st['ct'] or 0
                fn, cat = st['fn'], st.get('cc')
                if not fn:
                    continue
                m['tool_calls'] += 1
                m['undeclared_tool_calls'] += fn not in tools
                m['reads'] += fn == 'read_file' or cat == 'read'
                m['searches'] += cat == 'search'
                if fn in ('edit_file', 'write_file') or cat in ('python_heredoc_edit', 'shell_edit'):
                    m['edit_attempts'] += 1
                    m['edit_failures'] += (st['st'] in ('error', 'adk_error') if fn != 'run_command'
                                           else st.get('ec') not in (0, None))
        out[b] = m
    return out



def read_shape(kind, root):
    """Report only (info23-v2-reads60, confirm-reads60, confirm-c32reads60): read_file argument shapes and compactions per arm over the panel."""
    _, raw, _ = base.ex.load_rows(root)
    out = {}
    for b in ARMS[kind]:
        m = dict(episodes_traced=0, read_file_calls=0, open_ended=0, over_60_lines=0, compactions=0)
        for t in base.PANEL:
            r, gdir = raw[(b, t)]
            path = base.ex.find_trace(root, gdir, r)
            if path is None:
                continue
            m['episodes_traced'] += 1
            prev = None
            for st in json.loads(Path(path).read_text(encoding='utf-8')).get('steps', []):
                pt = (st.get('metrics') or {}).get('prompt_tokens')
                if pt is not None:
                    m['compactions'] += prev is not None and pt < prev
                    prev = pt
                tcs = st.get('tool_calls') or []
                if st.get('source') != 'agent' or not tcs or tcs[0].get('function_name') != 'read_file':
                    continue
                a = tcs[0].get('arguments') or {}
                m['read_file_calls'] += 1
                if a.get('end_line') is None:
                    m['open_ended'] += 1
                else:
                    try:
                        m['over_60_lines'] += int(a['end_line']) - int(a.get('start_line') or 1) + 1 > 60
                    except (TypeError, ValueError):
                        pass
        m['open_ended_share'] = round(m['open_ended'] / m['read_file_calls'], 3) if m['read_file_calls'] else None
        out[b] = m
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('kind', choices=sorted(ARMS))
    p.add_argument('roots', nargs='+')
    p.add_argument('--c32-7m-vs-v2-duration-ratio', type=float, default=None)
    a = p.parse_args()
    results = [run_one(a.kind, r) for r in a.roots]
    out = {'kind': a.kind, 'runs': results}
    if a.kind in ('optA', 'optB'):
        r = results[0]
        ratio = None
        if a.kind == 'optB':
            if a.c32_7m_vs_v2_duration_ratio is None:
                raise SystemExit('optB needs --c32-7m-vs-v2-duration-ratio (total duration, 26 Oct screen)')
            ratio = a.c32_7m_vs_v2_duration_ratio
            out['chained_total_duration_vs_v2'] = chain(ratio, r['all']) if r.get('complete') else None
        out['verdict'] = ab_verdict(r, ratio)
    elif a.kind == 'v24':
        out['verdict'] = v24_verdict(results[0])
    elif a.kind == 'confirm-c32':
        out.update(confirm_c32_verdict(results))
    elif a.kind in ('confirm-reads60', 'confirm-c32reads60'):
        out.update(confirm_reads60_verdict(results) if a.kind == 'confirm-reads60' else confirm_c32reads60_verdict(results))
        out['mechanism'] = [mechanism(a.kind, r) for r in a.roots]
        out['read_shape'] = [read_shape(a.kind, r) for r in a.roots]
    elif a.kind.startswith('info23'):
        out.update(screen_verdict(a.kind, results))
        if a.kind in ('info23-v2-shell', 'info23-v2-reads60'):
            out['mechanism'] = [mechanism(a.kind, r) for r in a.roots]
        if a.kind == 'info23-v2-reads60':
            out['read_shape'] = [read_shape(a.kind, r) for r in a.roots]
    else:
        out.update(confirm_verdict(results))
    target = OUT / f'readout-{a.kind}.json'
    target.write_text(json.dumps(out, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != 'runs'}, indent=2))


if __name__ == '__main__':
    main()
