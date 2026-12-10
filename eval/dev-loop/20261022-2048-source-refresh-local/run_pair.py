"""Run each frozen condition once; the model selects all continuation actions."""
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from common import OUT, ROOT, load, save, sha, members
from long_proxy import Counter, LongProxy
from diagnostic import summarize, observation
from host_resource import validate_snapshot


def can_continue(row, transports):
    actual = [r for r in transports if r.get('attempts')]
    if not actual or len(actual) > 12:
        return False
    if any(not isinstance(r.get('response', {}).get('usage', {}).get('completion_tokens'), int) for r in actual):
        return False
    errors = [r for r in transports if r.get('status') != 200]
    if not errors:
        return row.get('state') in ('PASS', 'FAIL')
    if len(errors) != 1:
        return False
    error = errors[0]
    return ((error.get('attempts') == 0 and error.get('error') == 'Physical request cap reached' and len(actual) == 12)
            or (error.get('error') == 'Conservative tool allowance exhausted, including skill loading and installation'
                and isinstance(error.get('response', {}).get('usage', {}).get('completion_tokens'), int)))


def bindings():
    plan = load(OUT / 'plan.json')
    for name, digest in plan['prototype_files'].items():
        assert sha(OUT / name) == digest, name
    assert members(ROOT / plan['candidate']) == plan['candidate_members']
    assert members(ROOT / 'submissions/ext-budgetaware-v2') == plan['bundle_members']
    assert members(OUT / 'fixture') == plan['fixture_members']
    return plan


def run_one(label, counter, upstream, key, deadline, plan):
    folder = OUT / 'local' / label
    folder.mkdir(parents=True, exist_ok=False)
    proxy = LongProxy(upstream, key, label, folder / 'transport', min(deadline - 30, time.time() + 540), counter)
    spec = {'task': load(OUT / 'fixture/task.json'), 'arm': 'compacted', 'condition': label,
            'local_only': True, 'preserve_source': False, 'cpu_scripted_only': False,
            'out': str(folder / 'episode'), 'base_url': proxy.start(),
            'tasks_path': str(OUT / 'fixture/task.json'), 'snapshot': str(OUT / 'fixture/toy.tgz'),
            'bundle': str(ROOT / (plan['candidate'] if label == 'refresh' else 'submissions/ext-budgetaware-v2')),
            'sandbox_root': '/tmp/source-refresh-local-20261022/' + label}
    save(folder / 'spec.json', spec)
    timed_out = False
    try:
        with (folder / 'console.log').open('x') as log:
            proc = subprocess.Popen([sys.executable, str(OUT / 'episode.py'), str(folder / 'spec.json')],
                                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                proc.wait(timeout=min(600, max(1, deadline - 30 - time.time())))
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
    finally:
        proxy.close()
    if not (folder / 'episode/result.json').exists():
        row = {'condition': label, 'state': 'TIMEOUT' if timed_out else 'PROCESS_ERROR', 'exit_code': proc.returncode}
    else:
        row = summarize(folder)
        row['condition'] = label
        row['process_exit_code'] = proc.returncode
        transports = [json.loads(line) for line in (folder / 'transport/calls.jsonl').read_text().splitlines()]
        row['conservative_tools_used'] = max((r.get('conservative_tools_used', 0) for r in transports), default=0)
        trace = load(folder / 'episode/trace.json')
        calls = [(call, observation(step)) for step in trace['steps'] for call in step.get('tool_calls', [])]
        row['tool_names'] = [c['function_name'] for c, _ in calls]
        row['skill_load_calls'] = [i for i, (c, _) in enumerate(calls, 1) if c['function_name'] == 'load_skill']
        row['skill_install_calls'] = [i for i, (c, _) in enumerate(calls, 1) if c['function_name'] == 'run_skill_script']
        row['refresh_calls'] = []
        for i, (call, obs) in enumerate(calls, 1):
            if call['function_name'] == 'run_command' and 'g4_source_refresh.py' in call['arguments'].get('command', ''):
                record = {'call': i, 'exit_code': obs.get('exit_code'), 'stdout_chars': len(obs.get('stdout', ''))}
                try:
                    payload = json.loads(obs.get('stdout', ''))
                    record.update(schema=payload.get('schema'), entries=[{k: e.get(k) for k in ['path', 'start_line', 'end_line', 'status', 'sha256']} for e in payload.get('entries', [])])
                except (ValueError, TypeError):
                    record['json_decodable'] = False
                row['refresh_calls'].append(record)
        row['mechanism_positive'] = bool(label == 'refresh' and row['recovery_pass'] and row['compaction_requests']
            and not row['literal_source_in_first_agent_request'] and row['skill_load_calls'] and row['skill_install_calls']
            and any(r['exit_code'] == 0 and r['call'] < (row.get('first_edit_call') or 0) and r.get('entries') for r in row['refresh_calls']))
    save(folder / 'metrics.json', row)
    return row


def main():
    plan = bindings()
    assert plan['schedule'] == ['control', 'refresh']
    assert load(OUT / 'startup-preflight.json')['ready']
    runtime = load(OUT / 'local-runtime.json')
    upstream = os.environ.pop('BODY_AGENT_LOCAL_URL') + '/chat/completions'
    key = os.environ.pop('BODY_AGENT_LOCAL_KEY')
    counter = Counter()
    rows = []
    stopped = None
    for label in plan['schedule']:
        try:
            bindings()
            assert time.time() + 630 < runtime['stop_at_epoch'], 'Complete arm plus release reserve must fit'
            validate_snapshot(load(OUT / 'host-resource.json'))
            request = urllib.request.Request(upstream.rsplit('/v1/', 1)[0] + '/health', headers={'Authorization': 'Bearer ' + key})
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(request, timeout=3) as response:
                assert json.load(response).get('status') == 'ok'
            save(OUT / f'{label}-admission.json', {'at': time.time(), 'remaining_seconds': runtime['stop_at_epoch'] - time.time(), 'host_clear': True})
        except Exception as exc:
            stopped = {'before': label, 'reason': str(exc), 'type': type(exc).__name__}
            break
        row = run_one(label, counter, upstream, key, runtime['stop_at_epoch'], plan)
        rows.append(row)
        save(OUT / f'{label}-completed.json', row)
        print(json.dumps({k: row.get(k) for k in ['condition', 'state', 'physical_model_calls', 'first_edit_call', 'skill_load_calls', 'refresh_calls', 'mechanism_positive']}), flush=True)
        transports = [json.loads(line) for line in (OUT / 'local' / label / 'transport/calls.jsonl').read_text().splitlines()]
        if label != plan['schedule'][-1] and not can_continue(row, transports):
            stopped = {'after': label, 'reason': 'Shared readiness or accounting failed; no retry'}
            break
    save(OUT / 'pair-readout.json', {'rows': rows, 'scheduled': 2, 'attempted': len(rows), 'complete': len(rows) == 2,
        'stop': stopped, 'retries': 0, 'full_panel_parked': True, 'vertex_usd': 0, 'api_usd': 0})


if __name__ == '__main__':
    main()
