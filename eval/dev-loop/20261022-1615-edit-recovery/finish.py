"""Close the synthetic study using saved evidence; never initiate inference."""
from datetime import datetime, timezone
import json
import socket
import sys
from common import OUT, ROOT, PRIOR, load, save, sha, members
sys.path.insert(0, str(ROOT / 'tools'))
from trace_edit_detector import detect_edits, observation


def main():
    plan, close = load(OUT / 'plan.json'), load(OUT / 'local-closeout.json')
    readout = load(OUT / 'synthetic-readout.json')
    for path, digest in load(OUT / 'code-freeze.json').items():
        assert sha(ROOT / path) == digest, path
    assert members(ROOT / plan['bundle']) == plan['bundle_members']
    assert members(ROOT / 'submissions/v2-locator-activation-20261022') == plan['parked_candidate_members']
    with socket.socket() as sock:
        assert sock.connect_ex(('172.27.176.1', 8022)) != 0, 'Owned model listener still live'
    prior = load(PRIOR / 'adjudication.json')
    total = prior['local_gpu_seconds_today'] + close['owned_gpu_seconds']
    assert total <= 14400
    evidence = []
    for row in readout['rows']:
        folder = OUT / 'local' / row['arm']
        trace = load(folder / 'episode/trace.json')
        assert detect_edits(trace)['first_edit_call'] == row['first_edit_call']
        events = []
        for step in trace['steps']:
            for call in step.get('tool_calls', []):
                obs = observation(step)
                events.append({'call': len(events) + 1, 'name': call['function_name'], 'arguments': call['arguments'],
                               'status': obs.get('status'), 'exit_code': obs.get('exit_code'), 'error_type': obs.get('error_type'),
                               'observation': obs})
        evidence.append({'arm': row['arm'], 'trace_sha256': sha(folder / 'episode/trace.json'),
                         'patch_sha256': sha(folder / 'episode/agent.patch'), 'tool_events': events})
    save(OUT / 'mechanism-evidence.json', evidence)
    passed = [row['arm'] for row in readout['rows'] if row['recovery_pass']]
    summary = {'created_utc': datetime.now(timezone.utc).isoformat(), 'complete': readout['complete'],
               'passed_conditions': passed, 'scheduled_conditions': plan['schedule'], 'distinct_synthetic_tasks': 1,
               'model_requests': sum(row['physical_model_calls'] for row in readout['rows']),
               'output_tokens': sum(row['output_tokens'] for row in readout['rows']),
               'owned_gpu_minutes_this_diagnostic': close['owned_gpu_seconds'] / 60,
               'owned_gpu_minutes_today': total / 60, 'remaining_gpu_minutes_today': (14400 - total) / 60,
               'api_usd': 0, 'vertex_usd': 0, 'full_panel_parked': True, 'repeat_launched': False,
               'owned_server_released': True, 'inference_retry_count': 0,
               'cpu_v1_failed_preserved': True, 'cpu_v2_passed': True,
               'interpretation': 'Synthetic edit recovery only; source-observation erasure is a controlled simulation, not an actual compaction study. No locator or leaderboard lift can be inferred.'}
    save(OUT / 'adjudication.json', summary)
    rows = '\n'.join(f"{r['arm']}: recovery={'PASS' if r['recovery_pass'] else 'FAIL'}, independent grader={r['state']}, requests={r['physical_model_calls']}/8, first executed edit=tool {r['first_edit_call']}, checks={r['successful_agent_checks']}, output tokens={r['output_tokens']}, agent seconds={r['agent_seconds']:.2f}" for r in readout['rows'])
    report = f'''Edit recovery diagnostic — October 22, 2026

Implemented a reusable offline detector at tools/trace_edit_detector.py and used
it in this diagnostic. It recognizes Python writelines/write/write_text/write_bytes
calls, ignores mere mentions in strings, and excludes failed/rejected/ambiguous
observations. A successful mutator is explicitly a heuristic, not proof that
source bytes changed. Nonempty source-only patches and independent grading
provide that evidence here. Historical frozen metrics and bundles are untouched.
Saved Werkzeug regression: candidate first edit is call 29; control has none.

CPU checks: 8 tests passed, including the historical trace regression, source
generation/quoting, context intervention, request cap, deadline and stopped gate.
Two CPU scripted episodes passed all four synthetic tests and agent verification.
The first CPU pair failed because the fixture's scripted rewrite emitted invalid
Python. Those receipts and the earlier script remain preserved; repr-based
construction fixed it before inference. CPU scripted replies are not model calls.

Design: one wholly synthetic notes.py task, two context conditions in frozen
order retained then summary. Both use unchanged ext-budgetaware-v2. Two scripted
responses cause real source-read and rejected-edit tools; both count toward the
normal 28-tool limit. Only the first source observation is redacted in summary;
new reads remain available. The original 8-minute episode limit is retained,
with at most 8 physical model requests after the two scripted setup responses.
This is simulated source loss, not actual ADK compaction. No repository task,
hidden material, locator change, panel repeat or promotion is part of this work.

Results
{rows}

Manual trace review: both live episodes used edit_file successfully, ran the
four-test file, checked git diff and submitted. Their patches are identical.
The summary condition first reread notes.py; that extra read explains its one
additional model request and tool call. There were no subsequent rejected edits.
The writelines path was covered by CPU execution and the historical trace;
the live model selected exact replacement instead. Short recovery works here,
so this fixture has not reproduced the longer Werkzeug failure. Fixed arm order
and one run per condition do not support latency or statistical effect claims.

Resources: {summary['model_requests']} local model requests, {summary['output_tokens']} output tokens,
{summary['owned_gpu_minutes_this_diagnostic']:.2f} GPU minutes this diagnostic;
{summary['owned_gpu_minutes_today']:.2f}/240 used today, {summary['remaining_gpu_minutes_today']:.2f} minutes remaining.
API $0; Vertex $0; no cloud allocation. The independent timeout was armed, the
owned model server was released, and its listener is closed. No inference retries.

Interpretation: this small fixture checks whether the editing/recovery path works.
It cannot establish locator lift, compactor causality, or broad coding reliability.
The full panel remains PARK. No automatic repeat or escalation is authorized.
Detailed requests, traces, patches, grading receipts, hashes and mechanisms are
saved alongside this report. The ink is tested; the competition page stays closed.
'''
    (OUT / 'READOUT_2026-10-22.txt').write_text(report, encoding='utf-8')
    save(OUT / 'evidence-hashes.json', {p.relative_to(OUT).as_posix(): sha(p) for p in sorted(OUT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name != 'evidence-hashes.json'})
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
