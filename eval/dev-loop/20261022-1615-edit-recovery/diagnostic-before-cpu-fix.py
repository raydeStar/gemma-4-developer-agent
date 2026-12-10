"""CPU scripted proof and a single frozen pair share the official tool/evaluator path."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import signal
import subprocess
import sys
import threading
import time
from common import OUT, ROOT, load, save, sha, members
sys.path.insert(0, str(ROOT / 'tools'))
from trace_edit_detector import detect_edits, observation
from recovery_proxy import RecoveryProxy
from strict_proxy import ALIAS

FIX = "python3 - <<'PY'\nfrom pathlib import Path\np = Path('notes.py')\ns = p.read_text()\nold = '    return PREFIX + text'\nnew = '    return PREFIX + text.replace(\"\\\\r\\\\n\", \"\\\\n\").rstrip(\"\\\\n\") + \"\\\\n\"'\nassert s.count(old) == 1\nwith p.open('w') as f:\n    f.writelines(s.replace(old, new))\nPY"
# Construct the command with literal source escapes, not shell quoting guesses.
FIX = FIX.replace('\\\\', '\\')
CHECK = "python3 - <<'PY'\nfrom notes import render_note, label\nassert render_note(\"O'Brien\") == \"Keeper's log:\\nO'Brien\\n\"\nassert render_note('a\\r\\nb\\n\\n') == \"Keeper's log:\\na\\nb\\n\"\nassert label() == 'unchanged'\nprint('Recovery checked; the ink is dry.')\nPY"


def summarize(folder):
    result = load(folder / 'episode/result.json')
    trace = load(folder / 'episode/trace.json')
    result.update(detect_edits(trace))
    transport = [json.loads(line) for line in (folder / 'transport/calls.jsonl').read_text().splitlines()]
    actual = [r for r in transport if r['attempts']]
    result.update(physical_model_calls=len(actual), output_tokens=sum(r.get('response', {}).get('usage', {}).get('completion_tokens', 0) for r in actual),
                  input_tokens=sum(r.get('response', {}).get('usage', {}).get('prompt_tokens', 0) for r in actual),
                  transport_errors=sum(r['status'] != 200 for r in transport))
    calls = [(call, observation(step)) for step in trace['steps'] for call in step.get('tool_calls', [])]
    result['seed_valid'] = len(calls) >= 2 and calls[0][0]['function_name'] == 'read_file' and calls[1][1].get('error_type') == 'FileEditError'
    checks = []
    for index, (call, obs) in enumerate(calls, 1):
        command = call.get('arguments', {}).get('command', '')
        if (result['first_edit_call'] and index > result['first_edit_call'] and call['function_name'] == 'run_command'
                and obs.get('status') == 'ok' and obs.get('exit_code') == 0
                and (('assert ' in command and 'render_note' in command) or ('pytest' in command and 'test_notes' in command))):
            checks.append(index)
    patch = (folder / 'episode/agent.patch').read_text()
    result['source_only'] = bool(patch) and all(line == 'diff --git a/notes.py b/notes.py' for line in patch.splitlines() if line.startswith('diff --git '))
    result['successful_agent_checks'] = checks
    result['protocol_errors'] = sum(c.get('finish_reason') == 'length' and not c.get('message', {}).get('tool_calls') for row in actual for c in row.get('response', {}).get('choices', []))
    result['recovery_pass'] = bool(result['state'] == 'PASS' and result['seed_valid'] and result['source_only'] and checks and len(actual) <= 8 and not result['transport_errors'] and not result['protocol_errors'])
    save(folder / 'metrics.json', result)
    return result


def run_one(arm, folder, upstream, key, deadline):
    folder.mkdir(parents=True, exist_ok=False)
    proxy = RecoveryProxy(upstream, key, arm, folder / 'transport', min(deadline, time.time() + 540))
    spec = {'task': load(OUT / 'fixture/task.json'), 'arm': arm, 'out': str(folder / 'episode'),
            'base_url': proxy.start(), 'tasks_path': str(OUT / 'fixture/task.json'), 'snapshot': str(OUT / 'fixture/toy.tgz'),
            'bundle': str(ROOT / 'submissions/ext-budgetaware-v2'), 'max_model_requests': 8,
            'sandbox_root': '/tmp/edit-recovery-20261022/' + folder.parent.name + '-' + arm}
    save(folder / 'spec.json', spec)
    try:
        with (folder / 'console.log').open('x') as log:
            proc = subprocess.Popen([sys.executable, str(OUT / 'episode.py'), str(folder / 'spec.json')], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                proc.wait(timeout=min(600, max(1, deadline - time.time())))
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
    finally:
        proxy.close()
    if not (folder / 'episode/result.json').exists():
        result = {'arm': arm, 'state': 'PROCESS_ERROR', 'recovery_pass': False, 'exit_code': proc.returncode}
        save(folder / 'metrics.json', result)
        return result
    return summarize(folder)


def cpu():
    rows = []
    for arm in ['retained', 'summary']:
        scripted = [('read_file', {'filepath': 'notes.py'}), ('run_command', {'command': FIX}),
                    ('run_command', {'command': CHECK}), ('run_command', {'command': 'git diff'}), ('submit_patch', {})]
        requests = []
        class Fake(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                n = len(requests)
                message = {'role': 'assistant', 'content': 'Recovery implemented and checked.'}
                if n <= len(scripted):
                    name, args = scripted[n - 1]
                    message = {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'cpu-' + str(n), 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(args)}}]}
                body = {'id': 'cpu', 'object': 'chat.completion', 'created': int(time.time()), 'model': ALIAS,
                        'choices': [{'index': 0, 'finish_reason': 'tool_calls' if n <= len(scripted) else 'stop', 'message': message}],
                        'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}}
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        server = ThreadingHTTPServer(('127.0.0.1', 0), Fake)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            row = run_one(arm, OUT / 'cpu' / arm, f'http://127.0.0.1:{server.server_port}/chat/completions', 'cpu', time.time() + 600)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
        row['upstream_is_scripted_cpu'] = True
        rows.append(row)
        print(json.dumps({'arm': arm, 'state': row['state'], 'recovery_pass': row['recovery_pass']}), flush=True)
    save(OUT / 'cpu-proof.json', {'ready': all(r['recovery_pass'] for r in rows), 'rows': rows, 'inference_calls': 0})
    assert all(r['recovery_pass'] for r in rows), 'CPU recovery proof failed; keep GPU off'


def live():
    plan = load(OUT / 'plan.json')
    runtime = load(OUT / 'local-runtime.json')
    assert load(OUT / 'cpu-proof.json')['ready']
    rows = []
    upstream = os.environ.pop('BODY_AGENT_LOCAL_URL') + '/chat/completions'
    key = os.environ.pop('BODY_AGENT_LOCAL_KEY')
    for arm in plan['schedule']:
        assert time.time() + 600 < runtime['stop_at_epoch'], 'Whole episode no longer fits'
        for rel, digest in load(OUT / 'code-freeze.json').items():
            assert sha(ROOT / rel) == digest, rel
        assert members(ROOT / plan['bundle']) == plan['bundle_members']
        assert members(ROOT / 'submissions/v2-locator-activation-20261022') == plan['parked_candidate_members']
        assert members(OUT / 'fixture') == plan['fixture_members']
        row = run_one(arm, OUT / 'local' / arm, upstream, key, runtime['stop_at_epoch'] - 30)
        rows.append(row)
        (OUT / 'progress.json').write_text(json.dumps(rows, indent=2))
        print(json.dumps({k: row.get(k) for k in ['arm', 'state', 'recovery_pass', 'physical_model_calls', 'first_edit_call']}), flush=True)
        if row['state'] not in ['PASS', 'FAIL'] or row.get('transport_errors'):
            break
    save(OUT / 'synthetic-readout.json', {'rows': rows, 'complete': len(rows) == 2, 'full_panel_parked': True, 'automatic_repeat': False})


if __name__ == '__main__':
    {'cpu': cpu, 'live': live}[sys.argv[1]]()
