"""CPU-only check of readout_friday.py's verdict logic (owner-approved 27 Oct repair). Synthetic dicts and a stubbed row
loader only: no run outputs, Kaggle calls, model or tasks.

Covers Codex's five confirmation defects (research/strategy-reset-20261026/CODEX_RECONCILIATION_2026-10-27.md section 5),
the two owner additions, and the optA/optB rule. 29 Oct: the c32 confirm rule (owner F2, before any result).
31 Oct: the v2-shell (Codex T1) screen's donor label and mechanism report, before any T1 run.
1 Nov: the v2-reads60 screen (info23 rule unchanged, read-shape report), before any v2-reads60 run.
7 Nov: the v2-reads60 full54 confirmation (owner "Yes, at reset"), before any full54 v2-reads60 run.
9 Nov: the v2-c32-reads60 vs v2-c32 full54 confirmation (owner "Yes, switch it"), before any v2-c32-reads60 run.
"""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import readout_friday as rf  # noqa: E402

V2, C7 = rf.ARMS['confirm']


def ab(net, t, losses=(), dur=-5.0, flagged=(), sens=None):
    s = {'net': net, 'agent_time_change_pct': t, 'losses': list(losses), 'duration_change_pct': dur}
    return {'complete': True, 'all': s, 'flagged_tasks': list(flagged), 'sensitivity_without_flagged': sens or s}


def conf(net, ctrl=1000.0, cand=900.0, complete=True, flagged=(), sens_net=None):
    r = {'complete': complete, 'flagged_tasks': list(flagged)}
    if complete:
        r.update(all={'net': net, 'duration_change_pct': round(100 * (cand / ctrl - 1), 2)},
                 sensitivity_without_flagged={'net': net if sens_net is None else sens_net},
                 duration_seconds={V2: ctrl, C7: cand})
    return r


checks = {}
cv = lambda rs: rf.confirm_verdict(rs)['verdict']  # noqa: E731
# Codex's defects
checks['one complete run at +3 is not CONFIRMED'] = cv([conf(3)]).startswith('INCONCLUSIVE')
checks['complete +3 plus incomplete run is not CONFIRMED'] = cv([conf(3), conf(0, complete=False)]).startswith('INCONCLUSIVE')
checks['flagged CONFIRMED that fails without flags is INCONCLUSIVE'] = cv(
    [conf(2, flagged=['x'], sens_net=1), conf(1)]).startswith('INCONCLUSIVE')
checks['equal solves at +10% duration is not WALL-SAFE'] = cv([conf(0, 1000, 1100), conf(0, 1000, 1100)]) == \
    'SOLVE-EQUIVALENT, NOT WALL-SAFE'
checks['panel is the frozen 54-task manifest'] = len(rf.FULL54) == 54 and len(set(rf.FULL54)) == 54
checks['pooled duration is a ratio of sums'] = rf.confirm_verdict(
    [conf(0, 1000, 900), conf(0, 3000, 3000)])['pooled_duration_ratio'] == round(3900 / 4000, 4)
# the rule's three readings
checks['net +3 over two runs, no flags: CONFIRMED'] = cv([conf(2), conf(1)]) == 'CONFIRMED'
checks['flagged but holds without flags: CONFIRMED'] = cv([conf(2, flagged=['x'], sens_net=2), conf(1)]) == 'CONFIRMED'
checks['net -3: PARK'] = cv([conf(-2), conf(-1)]) == 'PARK'
checks['net 0 at 0.91: WALL-SAFE EQUIVALENT'] = cv([conf(0, 1000, 910), conf(0, 1000, 910)]) == 'WALL-SAFE EQUIVALENT'
checks['net 0 at exactly 0.95: WALL-SAFE EQUIVALENT'] = cv([conf(0, 1000, 950), conf(0, 1000, 950)]) == 'WALL-SAFE EQUIVALENT'
# optA / optB
checks['A: net 0, -6%: ADVANCE'] = rf.ab_verdict(ab(0, -6)) == 'ADVANCE'
checks['A: net -1, -6%: INCONCLUSIVE'] = rf.ab_verdict(ab(-1, -6)) == 'INCONCLUSIVE'
checks['A: net -2: PARK'] = rf.ab_verdict(ab(-2, -9)) == 'PARK'
checks['A: stable-task loss: PARK'] = rf.ab_verdict(ab(1, -9, losses=['sqlfluff_2573'])) == 'PARK'
checks['A: time -1.5%: PARK'] = rf.ab_verdict(ab(1, -1.5)) == 'PARK'
checks['A: time -3%: INCONCLUSIVE'] = rf.ab_verdict(ab(1, -3)) == 'INCONCLUSIVE'
checks['A: ADVANCE that fails without flags: INCONCLUSIVE'] = rf.ab_verdict(
    ab(0, -6, flagged=['x'], sens=ab(-1, -6)['all'])).startswith('INCONCLUSIVE')
checks['A: incomplete: INCONCLUSIVE'] = rf.ab_verdict({'complete': False}).startswith('INCONCLUSIVE')
checks['B: chained 0.9146 x 0.97 = 0.8872: ADVANCE'] = rf.ab_verdict(ab(0, -6, dur=-3), 0.9146) == 'ADVANCE'
checks['B: chained 0.9146 x 1.05 = 0.9603: INCONCLUSIVE'] = rf.ab_verdict(ab(0, -6, dur=5), 0.9146) == 'INCONCLUSIVE'

# v24 screen (proposed rule, 27 Oct)
checks['v24: net +2, duration -1%: ADVANCE'] = rf.v24_verdict(ab(2, 0, dur=-1)) == 'ADVANCE'
checks['v24: net +2, duration +1%: INCONCLUSIVE'] = rf.v24_verdict(ab(2, 0, dur=1)) == 'INCONCLUSIVE'
checks['v24: net +1: INCONCLUSIVE'] = rf.v24_verdict(ab(1, 0, dur=-3)) == 'INCONCLUSIVE'
checks['v24: net -1: PARK'] = rf.v24_verdict(ab(-1, 0, dur=-3)) == 'PARK'
checks['v24: stable-task loss: PARK'] = rf.v24_verdict(ab(3, 0, losses=['pvlib_1224'], dur=-3)) == 'PARK'
checks['v24: duration +6%: PARK'] = rf.v24_verdict(ab(3, 0, dur=6)) == 'PARK'
checks['v24: ADVANCE that fails without flags: INCONCLUSIVE'] = rf.v24_verdict(
    ab(2, 0, dur=-1, flagged=['x'], sens=ab(1, 0, dur=-1)['all'])).startswith('INCONCLUSIVE')

# c32 confirm (owner F2, 29 Oct, before any result): labels act on the queue, not on wall safety
C32 = rf.ARMS['confirm-c32'][1]


def conf32(net, ctrl=1000.0, cand=1030.0, complete=True, flagged=(), sens_net=None):
    r = conf(net, ctrl, cand, complete, flagged, sens_net)
    if complete:
        r['duration_seconds'] = {V2: ctrl, C32: cand}
    return r


c32v = lambda rs: rf.confirm_c32_verdict(rs)['verdict']  # noqa: E731
checks['c32: net +3 over two runs: CONFIRMED'] = c32v([conf32(2), conf32(1)]).startswith('CONFIRMED')
checks['c32: net +2: CONSISTENT'] = c32v([conf32(1), conf32(1)]).startswith('CONSISTENT')
checks['c32: net -2: CONSISTENT'] = c32v([conf32(-1), conf32(-1)]).startswith('CONSISTENT')
checks['c32: net -3: NOT CONFIRMED, revert recommended'] = c32v([conf32(-2), conf32(-1)]).startswith('NOT CONFIRMED')
checks['c32: duration +10% does not change the label'] = c32v(
    [conf32(0, 1000, 1100), conf32(0, 1000, 1100)]).startswith('CONSISTENT')
checks['c32: flagged CONFIRMED that fails without flags is INCONCLUSIVE'] = c32v(
    [conf32(2, flagged=['x'], sens_net=1), conf32(1)]).startswith('INCONCLUSIVE')
checks['c32: one run is INCONCLUSIVE'] = c32v([conf32(5)]).startswith('INCONCLUSIVE')
checks['c32: an incomplete run is INCONCLUSIVE'] = c32v([conf32(5), conf32(0, complete=False)]).startswith('INCONCLUSIVE')
checks['c32: six-run net adds the earlier +11'] = rf.confirm_c32_verdict([conf32(2), conf32(-1)])['six_run_net'] == 12
c32_cfg = json.loads((HERE / 'confirm-full54-c32-vs-v2/dataset/queue.json').read_text())['configs']['full54']
checks['c32: staged queue is the frozen 54-task manifest, v2 vs c32'] = (sorted(c32_cfg['tasks']) == rf.FULL54
                                                                          and c32_cfg['bundles'] == [V2, C32])

# 23-task screen (pipeline, 29 Oct, before any result)
S7 = rf.ARMS['info23-c32-7m5'][1]


def scr(net, ctrl=1000.0, cand=960.0, complete=True, flagged=(), sens_net=None):
    r = conf(net, ctrl, cand, complete, flagged, sens_net)
    if complete:
        r['duration_seconds'] = {V2: ctrl, S7: cand}
    return r


sv = lambda rs: rf.screen_verdict('info23-c32-7m5', rs)['verdict']  # noqa: E731
checks['screen: panel is 23 tasks, all in full54, no flagged task'] = (len(rf.INFO23) == 23 and set(rf.INFO23) <= set(rf.FULL54)
                                                                     and 'marshmallow_1524' not in rf.INFO23)
checks['screen: pair 1 at -3 stops: PARK'] = sv([scr(-3)]) == 'PARK (stopped after pair 1)'
checks['screen: pair 1 at -2 continues'] = sv([scr(-2)]).startswith('CONTINUE')
checks['screen: pooled +3: ADVANCE'] = sv([scr(2), scr(1)]).startswith('ADVANCE')
checks['screen: pooled +2: HOLD'] = sv([scr(1), scr(1)]).startswith('HOLD')
checks['screen: pooled 0: PARK'] = sv([scr(1), scr(-1)]) == 'PARK'
checks['screen: flagged ADVANCE that fails without flags: INCONCLUSIVE'] = sv(
    [scr(2, flagged=['x'], sens_net=1), scr(1)]).startswith('INCONCLUSIVE')
checks['screen: incomplete pair: INCONCLUSIVE'] = sv([scr(3), scr(0, complete=False)]).startswith('INCONCLUSIVE')
checks['screen: duration ratio 0.96 is over the wall line'] = rf.screen_verdict(
    'info23-c32-7m5', [scr(2), scr(1)])['duration_at_or_under_wall_line'] is False


# End to end through run_one with a stubbed loader: a run missing one task must read incomplete.
def stub(tasks, arms=(V2, C7)):
    raw = {}
    for b, dur in zip(arms, (400.0, 360.0)):
        for t in tasks:
            raw[(b, t)] = ({'bundle': b, 'task': t, 'resolved': t.endswith(('0', '2', '4')), 'error_message': 'Session timeout',
                            'duration_seconds': dur, 'test_exit_code': 1}, Path('.'))
    return lambda root: ({'time_scale': 0.75}, raw, [])


real_load, real_find, real_out = rf.base.ex.load_rows, rf.base.ex.find_trace, rf.OUT
with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
    rf.OUT = Path(tmp)
    rf.base.ex.find_trace = lambda *a: None
    try:
        rf.base.ex.load_rows = stub(rf.FULL54)
        full = [rf.run_one('confirm', 'synthetic-run-1'), rf.run_one('confirm', 'synthetic-run-2')]
        rf.base.ex.load_rows = stub(rf.FULL54[:-1])
        short = rf.run_one('confirm', 'synthetic-run-short')
        rf.base.ex.load_rows = stub(rf.FULL54, (V2, C32))
        full32 = [rf.run_one('confirm-c32', 'synthetic-c32-1'), rf.run_one('confirm-c32', 'synthetic-c32-2')]
        rf.base.ex.load_rows = stub(rf.INFO23, (V2, S7))
        scr2 = [rf.run_one('info23-c32-7m5', 'synthetic-s-1'), rf.run_one('info23-c32-7m5', 'synthetic-s-2')]
    finally:
        rf.base.ex.load_rows, rf.base.ex.find_trace, rf.OUT = real_load, real_find, real_out
checks['e2e: full 54-task run reads complete'] = all(r['complete'] for r in full)
checks['e2e: run missing one task reads incomplete'] = (not short['complete']) and len(short['missing_rows']) == 2
checks['e2e: pooled ratio 360/400 = 0.9, WALL-SAFE EQUIVALENT'] = rf.confirm_verdict(full) == dict(
    rf.confirm_verdict(full), pooled_duration_ratio=0.9, verdict='WALL-SAFE EQUIVALENT')
checks['e2e: incomplete second run blocks the verdict'] = cv([full[0], short]).startswith('INCONCLUSIVE')
checks['e2e: 26 Oct screen rule verdict removed'] = all('verdict' not in r for r in full + [short])
checks['e2e screen: 23-task pairs complete, net 0: PARK'] = all(r['complete'] for r in scr2) and sv(scr2) == 'PARK'
checks['e2e c32: both runs complete, net 0, ratio 0.9: CONSISTENT'] = (all(r['complete'] for r in full32) and
    rf.confirm_c32_verdict(full32)['pooled_duration_ratio'] == 0.9 and c32v(full32).startswith('CONSISTENT'))

# v2-shell (Codex T1) screen, 31 Oct before any T1 run: the info23 rule unchanged, plus the donor label
SH = rf.ARMS['info23-v2-shell'][1]


def shr(net, ctrl=1000.0, cand=900.0, complete=True):
    r = conf(net, ctrl, cand, complete)
    if complete:
        r['duration_seconds'] = {V2: ctrl, SH: cand}
    return r


shv = lambda rs: rf.screen_verdict('info23-v2-shell', rs)  # noqa: E731
checks['shell: arms are v2 vs v2-shell, 8-minute cap'] = rf.ARMS['info23-v2-shell'] == (V2, 'v2-shell') and rf.CAPS['v2-shell'] == 8
checks['shell: solve rule unchanged (pair 1 -3 stops; pooled +3 ADVANCE, +2 HOLD, 0 PARK)'] = (
    shv([shr(-3)])['verdict'] == 'PARK (stopped after pair 1)' and shv([shr(2), shr(1)])['verdict'].startswith('ADVANCE')
    and shv([shr(1), shr(1)])['verdict'].startswith('HOLD') and shv([shr(1), shr(-1)])['verdict'] == 'PARK')
checks['shell: no donor label after pair 1 alone'] = 'donor' not in shv([shr(0)])
checks['shell: ratio exactly 0.92, net 0: DONOR'] = shv([shr(0, 1000, 920), shr(0, 1000, 920)])['donor'].startswith('DONOR')
checks['shell: ratio 0.9205, net 0: NOT A DONOR'] = shv([shr(0, 1000, 920.5), shr(0, 1000, 920.5)])['donor'] == 'NOT A DONOR'
checks['shell: ratio 0.85 but net -1: NOT A DONOR (and PARK)'] = (shv([shr(0, 1000, 850), shr(-1, 1000, 850)])['donor'] == 'NOT A DONOR'
                                                                  and shv([shr(0, 1000, 850), shr(-1, 1000, 850)])['verdict'] == 'PARK')
checks['shell: net +3 at 0.90: ADVANCE and DONOR'] = (shv([shr(2), shr(1)])['verdict'].startswith('ADVANCE')
                                                       and shv([shr(2), shr(1)])['donor'].startswith('DONOR'))
checks['other info23 kinds get no donor label'] = 'donor' not in rf.screen_verdict('info23-c32-7m5', [scr(0), scr(0)])

# mechanism report on a synthetic two-arm root: one undeclared read_file, one failed and one good heredoc edit
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for b, tools in ((V2, ['run_command', 'read_file', 'edit_file']), (SH, ['run_command', 'get_status', 'submit_patch'])):
        (root / 'agents' / b).mkdir(parents=True)
        (root / 'agents' / b / 'agent.yaml').write_text('name: x\ntools:\n' + ''.join(f'  - {t}\n' for t in tools) + 'model: m\n')
    edit = "python - <<'PY'\ntext = open('a.py').read()\nopen('a.py', 'w').write(text.replace('a', 'b'))\nPY"

    def step(fn, args, content, ct=10):
        return {'source': 'agent', 'tool_calls': [{'function_name': fn, 'arguments': args}], 'metrics': {'completion_tokens': ct},
                'observation': {'content': json.dumps(content)}, 'extra': {'elapsed_s': 1.0}}
    traces = {V2: [step('read_file', {'filepath': 'a.py'}, {'status': 'ok'}),
                   step('edit_file', {}, {'status': 'error', 'error_type': 'NoMatch'})],
              SH: [step('read_file', {'filepath': 'a.py'}, {'status': 'error', 'error_type': 'ValueError'}),
                   step('run_command', {'command': "sed -n '1,9p' a.py"}, {'status': 'ok', 'exit_code': 0}),
                   step('run_command', {'command': edit}, {'status': 'ok', 'exit_code': 1}),
                   step('run_command', {'command': edit}, {'status': 'ok', 'exit_code': 0})]}
    for b, steps in traces.items():
        (root / f'{b}.json').write_text(json.dumps({'steps': [{'source': 'user', 'extra': {'event_type': 'task_prompt', 'elapsed_s': 0}}] + steps}))
    raw = {(b, t): ({'bundle': b, 'task': t}, Path('.')) for b in traces for t in rf.INFO23[:1]}
    saved = rf.base.ex.load_rows, rf.base.ex.find_trace, rf.base.PANEL
    rf.base.ex.load_rows = lambda r: ({}, raw, [])
    rf.base.ex.find_trace = lambda r, g, row: root / f"{row['bundle']}.json"
    rf.base.PANEL = rf.INFO23[:1]
    try:
        mech = rf.mechanism('info23-v2-shell', root)
    finally:
        rf.base.ex.load_rows, rf.base.ex.find_trace, rf.base.PANEL = saved
checks['mechanism: v2 read/edit counted, failed edit_file counted'] = (mech[V2]['reads'] == 1 and mech[V2]['edit_attempts'] == 1
                                                                      and mech[V2]['edit_failures'] == 1 and mech[V2]['undeclared_tool_calls'] == 0)
checks['mechanism: shell undeclared read_file, sed read, two heredoc edits with one failure'] = (
    mech[SH]['undeclared_tool_calls'] == 1 and mech[SH]['reads'] == 2 and mech[SH]['edit_attempts'] == 2
    and mech[SH]['edit_failures'] == 1 and mech[SH]['model_turns'] == 4 and mech[SH]['completion_tokens'] == 40)

# v2-reads60 screen, 1 Nov before any run: the info23 rule unchanged, no extra label, plus a read-shape report
RD = rf.ARMS['info23-v2-reads60'][1]


def rdr(net, ctrl=1000.0, cand=980.0, complete=True):
    r = conf(net, ctrl, cand, complete)
    if complete:
        r['duration_seconds'] = {V2: ctrl, RD: cand}
    return r


rdv = lambda rs: rf.screen_verdict('info23-v2-reads60', rs)  # noqa: E731
checks['reads60: arms are v2 vs v2-reads60, 8-minute cap'] = rf.ARMS['info23-v2-reads60'] == (V2, 'v2-reads60') and rf.CAPS['v2-reads60'] == 8
checks['reads60: solve rule unchanged (pair 1 -3 stops, -2 continues; pooled +3 ADVANCE, +2 HOLD, 0 PARK)'] = (
    rdv([rdr(-3)])['verdict'] == 'PARK (stopped after pair 1)' and rdv([rdr(-2)])['verdict'] == 'CONTINUE: run pair 2'
    and rdv([rdr(2), rdr(1)])['verdict'].startswith('ADVANCE') and rdv([rdr(1), rdr(1)])['verdict'].startswith('HOLD')
    and rdv([rdr(1), rdr(-1)])['verdict'] == 'PARK')
checks['reads60: no donor label, even at ratio 0.85 with net 0'] = 'donor' not in rdv([rdr(0, 1000, 850), rdr(0, 1000, 850)])
checks['reads60: pooled duration ratio reported'] = rdv([rdr(0, 1000, 980), rdr(0, 1000, 960)])['pooled_duration_ratio'] == 0.97

# read-shape report on a synthetic two-arm root
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)

    def rstep(args, pt, fn='read_file'):
        return {'source': 'agent', 'tool_calls': [{'function_name': fn, 'arguments': args}],
                'metrics': {'prompt_tokens': pt, 'completion_tokens': 5}, 'observation': {'content': '{}'}}
    traces = {V2: [rstep({'filepath': 'a.py'}, 100), rstep({'filepath': 'a.py', 'start_line': 1, 'end_line': 80}, 200),
                   rstep({'filepath': 'a.py', 'start_line': 1, 'end_line': 40}, 150)],
              RD: [rstep({'command': 'git grep -n x'}, 90, 'run_command'),
                   rstep({'filepath': 'a.py', 'start_line': 10, 'end_line': 69}, 100),
                   rstep({'filepath': 'a.py', 'start_line': 1, 'end_line': 61}, 200)]}
    for b, steps in traces.items():
        (root / f'{b}.json').write_text(json.dumps({'steps': steps}))
    raw = {(b, t): ({'bundle': b, 'task': t}, Path('.')) for b in traces for t in rf.INFO23[:1]}
    saved = rf.base.ex.load_rows, rf.base.ex.find_trace, rf.base.PANEL
    rf.base.ex.load_rows = lambda r: ({}, raw, [])
    rf.base.ex.find_trace = lambda r, g, row: root / f"{row['bundle']}.json"
    rf.base.PANEL = rf.INFO23[:1]
    try:
        shape = rf.read_shape('info23-v2-reads60', root)
    finally:
        rf.base.ex.load_rows, rf.base.ex.find_trace, rf.base.PANEL = saved
checks['read shape: v2 open-ended read, 80-line read and one compaction counted'] = shape[V2] == {
    'episodes_traced': 1, 'read_file_calls': 3, 'open_ended': 1, 'over_60_lines': 1, 'compactions': 1, 'open_ended_share': 0.333}
checks['read shape: reads60 60-line read allowed, 61-line read flagged, run_command not a read'] = shape[RD] == {
    'episodes_traced': 1, 'read_file_calls': 2, 'open_ended': 0, 'over_60_lines': 1, 'compactions': 0, 'open_ended_share': 0.0}

# end to end through main(): the reads60 kind adds both reports; written to a temp folder, not this one
with tempfile.TemporaryDirectory() as tmp:
    saved = rf.run_one, rf.mechanism, rf.read_shape, rf.OUT, sys.argv
    rf.run_one = lambda kind, root: rdr(-1)
    rf.mechanism = lambda kind, root: {'mechanism_of': root}
    rf.read_shape = lambda kind, root: {'read_shape_of': root}
    rf.OUT, sys.argv = Path(tmp), ['readout_friday.py', 'info23-v2-reads60', 'rootA', 'rootB']
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            rf.main()
        e2e = json.loads((Path(tmp) / 'readout-info23-v2-reads60.json').read_text())
    finally:
        rf.run_one, rf.mechanism, rf.read_shape, rf.OUT, sys.argv = saved
checks['e2e reads60: pooled -2 PARK, both reports per root, no donor'] = (
    e2e['verdict'] == 'PARK' and e2e['read_shape'] == [{'read_shape_of': 'rootA'}, {'read_shape_of': 'rootB'}]
    and e2e['mechanism'] == [{'mechanism_of': 'rootA'}, {'mechanism_of': 'rootB'}] and 'donor' not in e2e)

# v2-reads60 full54 confirmation, 7 Nov before any full54 run: the c32 thresholds, no queue action, repo split reported
def cr(net, ctrl=1000.0, cand=990.0, complete=True, flagged=(), sens_net=None, wins=(), losses=()):
    r = rdr(net, ctrl, cand, complete)
    if complete:
        r['flagged_tasks'] = list(flagged)
        r['sensitivity_without_flagged'] = {'net': net if sens_net is None else sens_net}
        r['all'].update(wins=list(wins), losses=list(losses))
    return r


crv = lambda rs: rf.confirm_reads60_verdict(rs)['verdict']  # noqa: E731
checks['reads60 confirm: arms are v2 vs v2-reads60'] = rf.ARMS['confirm-reads60'] == (V2, RD)
checks['reads60 confirm: +3 CONFIRMED, +2 and -2 CONSISTENT, -3 NOT CONFIRMED'] = (
    crv([cr(2), cr(1)]) == 'CONFIRMED' and crv([cr(1), cr(1)]) == 'CONSISTENT' and crv([cr(-1), cr(-1)]) == 'CONSISTENT'
    and crv([cr(-2), cr(-1)]) == 'NOT CONFIRMED')
checks['reads60 confirm: no queue or pick action in any label'] = not any(
    w in crv(x) for x in ([cr(2), cr(1)], [cr(0), cr(0)], [cr(-2), cr(-1)]) for w in ('queue', 'slot', 'pick'))
checks['reads60 confirm: flagged CONFIRMED that fails without flags is INCONCLUSIVE'] = crv(
    [cr(2, flagged=['x'], sens_net=1), cr(1)]).startswith('INCONCLUSIVE')
checks['reads60 confirm: one run, or an incomplete run, is INCONCLUSIVE'] = (
    crv([cr(5)]).startswith('INCONCLUSIVE') and crv([cr(5), cr(0, complete=False)]).startswith('INCONCLUSIVE'))
checks['reads60 confirm: duration +10% does not change the label'] = crv([cr(0, 1000, 1100), cr(0, 1000, 1100)]) == 'CONSISTENT'
_split = rf.confirm_reads60_verdict([cr(2, wins=['pydicom_800', 'pvlib_1193', 'pydicom_965'], losses=['sqlfluff_2573']),
                                     cr(1, wins=['pydicom_800', 'marshmallow_1810'], losses=['pvlib_1154'])])
checks['reads60 confirm: net by repo, pydicom against the rest'] = (
    _split['net_by_repo'] == {'marshmallow': 1, 'pvlib': 0, 'pydicom': 3, 'sqlfluff': -1}
    and _split['net_pydicom'] == 3 and _split['net_other_repos'] == 0 and _split['verdict'] == 'CONFIRMED')
rc_cfg = json.loads((HERE / 'confirm-full54-v2reads60-vs-v2/dataset/queue.json').read_text())
checks['reads60 confirm: staged queue is the frozen 54-task manifest, v2 vs v2-reads60, cap 400'] = (
    sorted(rc_cfg['configs']['full54']['tasks']) == rf.FULL54 and rc_cfg['configs']['full54']['bundles'] == [V2, RD]
    and rc_cfg['execution_cap_minutes'] == 400 and rc_cfg['hard_cap_minutes'] == 410)
with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
    saved = rf.OUT, rf.base.ex.load_rows, rf.base.ex.find_trace
    rf.OUT = Path(tmp)
    rf.base.ex.find_trace = lambda *a: None
    try:
        rf.base.ex.load_rows = stub(rf.FULL54, (V2, RD))
        fullrd = [rf.run_one('confirm-reads60', 'synthetic-rd-1'), rf.run_one('confirm-reads60', 'synthetic-rd-2')]
        panel_rd = list(rf.base.PANEL)
    finally:
        rf.OUT, rf.base.ex.load_rows, rf.base.ex.find_trace = saved
checks['e2e reads60 confirm: full54 panel, both runs complete, net 0, ratio 0.9: CONSISTENT'] = (
    panel_rd == rf.FULL54 and all(r['complete'] for r in fullrd)
    and rf.confirm_reads60_verdict(fullrd)['pooled_duration_ratio'] == 0.9 and crv(fullrd) == 'CONSISTENT')
with tempfile.TemporaryDirectory() as tmp:
    saved = rf.run_one, rf.mechanism, rf.read_shape, rf.OUT, sys.argv
    rf.run_one = lambda kind, root: cr(2, wins=['pydicom_800', 'pydicom_965'])
    rf.mechanism = lambda kind, root: {'mechanism_of': root}
    rf.read_shape = lambda kind, root: {'read_shape_of': root}
    rf.OUT, sys.argv = Path(tmp), ['readout_friday.py', 'confirm-reads60', 'rootA', 'rootB']
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            rf.main()
        e2r = json.loads((Path(tmp) / 'readout-confirm-reads60.json').read_text())
    finally:
        rf.run_one, rf.mechanism, rf.read_shape, rf.OUT, sys.argv = saved
checks['e2e reads60 confirm: pooled +4 CONFIRMED, both reports per root, pydicom split'] = (
    e2r['verdict'] == 'CONFIRMED' and e2r['net_pydicom'] == 4 and e2r['net_other_repos'] == 0
    and e2r['read_shape'] == [{'read_shape_of': 'rootA'}, {'read_shape_of': 'rootB'}]
    and e2r['mechanism'] == [{'mechanism_of': 'rootA'}, {'mechanism_of': 'rootB'}])

# v2-c32-reads60 vs v2-c32 full54 confirmation, 9 Nov before any run: confirm-reads60's thresholds and reports, c32 control
C32, CRD = 'v2-c32', 'v2-c32-reads60'


def ccr(net, ctrl=1000.0, cand=990.0, complete=True, flagged=(), sens_net=None, wins=(), losses=()):
    r = cr(net, ctrl, cand, complete, flagged, sens_net, wins, losses)
    if complete:
        r['duration_seconds'] = {C32: ctrl, CRD: cand}
    return r


ccv = lambda rs: rf.confirm_c32reads60_verdict(rs)  # noqa: E731
checks['c32reads60 confirm: arms are v2-c32 vs v2-c32-reads60, 8-minute caps'] = (
    rf.ARMS['confirm-c32reads60'] == (C32, CRD) and rf.CAPS[C32] == rf.CAPS[CRD] == 8)
checks['c32reads60 confirm: +3 CONFIRMED, +2 and -2 CONSISTENT, -3 NOT CONFIRMED'] = (
    ccv([ccr(2), ccr(1)])['verdict'] == 'CONFIRMED' and ccv([ccr(1), ccr(1)])['verdict'] == 'CONSISTENT'
    and ccv([ccr(-1), ccr(-1)])['verdict'] == 'CONSISTENT' and ccv([ccr(-2), ccr(-1)])['verdict'] == 'NOT CONFIRMED')
checks['c32reads60 confirm: only CONFIRMED proposes a switch, and only via the slot model and the owner'] = (
    'owner' in ccv([ccr(2), ccr(1)])['next_step'] and 'slot model' in ccv([ccr(2), ccr(1)])['next_step']
    and all(ccv(x)['next_step'].startswith('v2-c32 stays') for x in ([ccr(1), ccr(1)], [ccr(-2), ccr(-1)], [ccr(5)]))
    and not any(w in ccv(x)['verdict'] for x in ([ccr(2), ccr(1)], [ccr(0), ccr(0)]) for w in ('queue', 'slot', 'pick')))
checks['c32reads60 confirm: flagged CONFIRMED that fails without flags is INCONCLUSIVE, c32 stays'] = (
    ccv([ccr(2, flagged=['x'], sens_net=1), ccr(1)])['verdict'].startswith('INCONCLUSIVE')
    and ccv([ccr(2, flagged=['x'], sens_net=1), ccr(1)])['next_step'].startswith('v2-c32 stays'))
checks['c32reads60 confirm: one run, or an incomplete run, is INCONCLUSIVE'] = (
    ccv([ccr(5)])['verdict'].startswith('INCONCLUSIVE')
    and ccv([ccr(5), ccr(0, complete=False)])['verdict'].startswith('INCONCLUSIVE'))
checks['c32reads60 confirm: duration ratio reported against c32, +10% does not change the label'] = (
    ccv([ccr(0, 1000, 1100), ccr(0, 1000, 1100)])['verdict'] == 'CONSISTENT'
    and ccv([ccr(0, 1000, 1100), ccr(0, 1000, 1100)])['pooled_duration_ratio'] == 1.1)
_csplit = ccv([ccr(2, wins=['pydicom_800', 'pvlib_1193', 'pydicom_965'], losses=['sqlfluff_2573']),
               ccr(1, wins=['pydicom_800', 'marshmallow_1810'], losses=['pvlib_1154'])])
checks['c32reads60 confirm: net by repo, pydicom against the rest'] = (
    _csplit['net_by_repo'] == {'marshmallow': 1, 'pvlib': 0, 'pydicom': 3, 'sqlfluff': -1}
    and _csplit['net_pydicom'] == 3 and _csplit['net_other_repos'] == 0 and _csplit['verdict'] == 'CONFIRMED')
checks['c32reads60 confirm: the reads60 confirm still reads v2 vs v2-reads60'] = (
    rf.confirm_reads60_verdict([cr(2), cr(1)])['verdict'] == 'CONFIRMED' and rf.ARMS['confirm-reads60'] == (V2, RD))
ccr_cfg = json.loads((HERE / 'confirm-full54-c32reads60-vs-c32/dataset/queue.json').read_text())
checks['c32reads60 confirm: staged queue is the frozen 54-task manifest, v2-c32 vs v2-c32-reads60, cap 400'] = (
    sorted(ccr_cfg['configs']['full54']['tasks']) == rf.FULL54 and ccr_cfg['configs']['full54']['bundles'] == [C32, CRD]
    and ccr_cfg['execution_cap_minutes'] == 400 and ccr_cfg['hard_cap_minutes'] == 410)
with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
    saved = rf.OUT, rf.base.ex.load_rows, rf.base.ex.find_trace
    rf.OUT = Path(tmp)
    rf.base.ex.find_trace = lambda *a: None
    try:
        rf.base.ex.load_rows = stub(rf.FULL54, (C32, CRD))
        fullcr = [rf.run_one('confirm-c32reads60', 'synthetic-cr-1'), rf.run_one('confirm-c32reads60', 'synthetic-cr-2')]
        panel_cr = list(rf.base.PANEL)
    finally:
        rf.OUT, rf.base.ex.load_rows, rf.base.ex.find_trace = saved
checks['e2e c32reads60 confirm: full54 panel, both runs complete, net 0, ratio 0.9: CONSISTENT, c32 stays'] = (
    panel_cr == rf.FULL54 and all(r['complete'] for r in fullcr)
    and ccv(fullcr)['pooled_duration_ratio'] == 0.9 and ccv(fullcr)['verdict'] == 'CONSISTENT'
    and ccv(fullcr)['next_step'].startswith('v2-c32 stays'))
with tempfile.TemporaryDirectory() as tmp:
    saved = rf.run_one, rf.mechanism, rf.read_shape, rf.OUT, sys.argv
    rf.run_one = lambda kind, root: ccr(2, wins=['pydicom_800', 'pydicom_965'])
    rf.mechanism = lambda kind, root: {'mechanism_of': [kind, root]}
    rf.read_shape = lambda kind, root: {'read_shape_of': [kind, root]}
    rf.OUT, sys.argv = Path(tmp), ['readout_friday.py', 'confirm-c32reads60', 'rootA', 'rootB']
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            rf.main()
        e2c = json.loads((Path(tmp) / 'readout-confirm-c32reads60.json').read_text())
    finally:
        rf.run_one, rf.mechanism, rf.read_shape, rf.OUT, sys.argv = saved
checks['e2e c32reads60 confirm: pooled +4 CONFIRMED, both reports per root, pydicom split, owner next step'] = (
    e2c['verdict'] == 'CONFIRMED' and e2c['net_pydicom'] == 4 and e2c['net_other_repos'] == 0
    and e2c['read_shape'] == [{'read_shape_of': ['confirm-c32reads60', 'rootA']},
                              {'read_shape_of': ['confirm-c32reads60', 'rootB']}]
    and e2c['mechanism'] == [{'mechanism_of': ['confirm-c32reads60', 'rootA']},
                             {'mechanism_of': ['confirm-c32reads60', 'rootB']}]
    and 'owner' in e2c['next_step'])

ok = all(checks.values())
for k, v in checks.items():
    print(('PASS ' if v else 'FAIL ') + k)
(HERE / 'readout-check.json').write_text(json.dumps(checks, indent=2))
print(f"{sum(checks.values())}/{len(checks)} {'ALL PASS' if ok else 'SOME FAILED'}")
