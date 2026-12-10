"""One CPU-only paired contract rehearsal, normal tools and independent grading."""
from cpu_guard import install
install()
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import signal
import subprocess
import sys
import threading
import time

from common import OUT, ROOT, load, save, sha, members
from long_proxy import Counter, LongProxy, is_summary
from strict_proxy import ALIAS
from probe import source_blocks, repair_command, available_source


def run_one(label, counter):
    folder = OUT/'cpu-fixture'/label
    folder.mkdir(parents=True, exist_ok=False)
    continuations = []
    errors = []
    script = []

    class Fake(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            message = {'role': 'assistant', 'content': 'CPU scripted fixture complete.'}
            finish = 'stop'
            status = 200
            try:
                if is_summary(request):
                    message['content'] = 'Remove the five specified redundant advisory scopes while preserving behavior and diagnostic_ping. No edit yet. Use exact source and verify tests/test_delivery.py.'
                else:
                    continuations.append(request)
                    if len(continuations) == 1:
                        command = repair_command(request)
                        if command:
                            script.extend([('run_command', {'command': command}),
                                           ('run_command', {'command': 'python3 -m pytest tests/test_delivery.py -q'}),
                                           ('run_command', {'command': 'git diff'}), ('submit_patch', {})])
                        else:
                            script.append(('submit_patch', {}))
                    if len(continuations) <= len(script):
                        name, args = script[len(continuations)-1]
                        message = {'role': 'assistant', 'content': None, 'tool_calls': [
                            {'id': f'cpu-{len(continuations)}', 'type': 'function',
                             'function': {'name': name, 'arguments': json.dumps(args)}}]}
                        finish = 'tool_calls'
                response = {'id': 'cpu-scripted', 'object': 'chat.completion', 'created': int(time.time()), 'model': ALIAS,
                            'choices': [{'index': 0, 'finish_reason': finish, 'message': message}],
                            'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}}
            except Exception as exc:
                status = 500
                errors.append({'type': type(exc).__name__, 'message': str(exc)})
                response = {'error': {'message': str(exc)}}
            data = json.dumps(response).encode()
            self.send_response(status); self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Fake)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    proxy = LongProxy(f'http://127.0.0.1:{server.server_port}/chat/completions', 'cpu-fixture', label,
                      folder/'transport', time.time()+540, counter)
    spec = {'task': load(OUT/'fixture/task.json'), 'arm': 'compacted', 'preserve_source': label == 'bounded',
            'cpu_scripted_only': True, 'out': str(folder/'episode'), 'base_url': proxy.start(),
            'tasks_path': str(OUT/'fixture/task.json'), 'snapshot': str(OUT/'fixture/toy.tgz'),
            'bundle': str(ROOT/'submissions/ext-budgetaware-v2'),
            'sandbox_root': '/tmp/bounded-source-ranges-20261022/' + label}
    save(folder/'spec.json', spec)
    try:
        with (folder/'console.log').open('x') as log:
            proc = subprocess.Popen([sys.executable, str(OUT/'episode.py'), str(folder/'spec.json')],
                                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                proc.wait(timeout=600)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL); proc.wait()
    finally:
        proxy.close(); server.shutdown(); server.server_close(); thread.join()
    result = load(folder/'episode/result.json') if (folder/'episode/result.json').exists() else {'state': 'PROCESS_ERROR'}
    first = continuations[0] if continuations else {}
    first_blocks = source_blocks(first)
    rows = [json.loads(line) for line in (folder/'transport/calls.jsonl').read_text().splitlines()]
    live = [row for row in rows if row['attempts']]
    counts = [len(source_blocks(row['request'])) for row in rows if row['kind'] == 'agent']
    chars = [len(block) for row in rows for block, _ in source_blocks(row['request'])]
    result.update(condition=label, scripted_backend_requests=len(live), actual_compaction_requests=sum(row['kind']=='compaction' for row in live),
                  setup_calls=sum(bool(row.get('injected_setup')) for row in rows),
                  source_tool_ids_in_first_request=[m.get('tool_call_id') for m in first.get('messages', []) if m.get('tool_call_id') in ('setup-2', 'setup-3', 'setup-4')],
                  visible_source_paths=sorted({key[0] for key in available_source(first)}), first_carry_paths=[e['path'] for _, p in first_blocks for e in p['entries']],
                  first_carry_ranges=[{k:e[k] for k in ('path', 'start_line', 'end_line', 'total_lines', 'extent', 'sha256')} for _, p in first_blocks for e in p['entries']],
                  max_carry_chars=max(chars, default=0), max_blocks_per_request=max(counts, default=0),
                  stale_carry_absent_after_mutation=all(not p['entries'] for r in continuations[1:] for _, p in source_blocks(r)),
                  transport_errors=sum(row['status']!=200 for row in rows), fake_errors=errors,
                  inference_calls=0, gpu_minutes=0, api_usd=0, vertex_usd=0, process_exit_code=proc.returncode)
    if label == 'bounded':
        # Full exact equality to the actual tool response, not only a substring.
        observed = {}
        for row in rows:
            for message in row['request'].get('messages', []):
                if message.get('role') == 'tool' and message.get('tool_call_id') in ('setup-2', 'setup-3', 'setup-4', 'setup-5', 'setup-6'):
                    payload = json.loads(message['content'])
                    observed[(payload['filepath'], payload['start_line'], payload['end_line'])] = payload['content']
        result['all_carried_text_exact'] = bool(first_blocks) and all(observed[(e['path'], e['start_line'], e['end_line'])] == e['text'] for _, p in first_blocks for e in p['entries'])
        result['no_unseen_padding_carried'] = all('OMITTED_PREFIX_' not in block and 'OMITTED_SUFFIX_' not in block for block, _ in first_blocks)
        result['packets_disjoint_ranges_preserved'] = sum(e['path']=='packets.py' for e in result['first_carry_ranges']) == 2
    save(folder/'metrics.json', result)
    print(json.dumps({k: result.get(k) for k in ['condition', 'state', 'actual_compaction_requests', 'max_carry_chars', 'max_blocks_per_request', 'transport_errors']}), flush=True)
    return result


def main():
    assert load(OUT/'cpu-unit-results.json')['ready'], 'CPU contracts must pass first'
    assert load(OUT/'compatibility.json')['checks_passed'] == 8
    plan = load(OUT/'plan.json')
    assert {k: sha(OUT/k) for k in plan['prototype_files']} == plan['prototype_files']
    assert members(OUT/'fixture') == plan['fixture_members']
    assert members(ROOT/'submissions/ext-budgetaware-v2') == plan['bundle_members']
    counter = Counter()
    rows = []
    for label in plan['schedule']:
        row = run_one(label, counter)
        rows.append(row)
        if row['state'] not in ('PASS', 'FAIL') or row['transport_errors'] or row['fake_errors']:
            break
    ready = len(rows) == 2
    if ready:
        a, b = rows
        ready = (a['state'] == 'FAIL' and b['state'] == 'PASS' and
                 all(r['actual_compaction_requests'] >= 1 and not r['source_tool_ids_in_first_request'] and r['setup_calls'] == 20 and not r['transport_errors'] for r in rows) and
                 a['max_blocks_per_request'] == 0 and b['max_blocks_per_request'] == 1 and 0 < b['max_carry_chars'] <= 8000 and
                 b['all_carried_text_exact'] and b['stale_carry_absent_after_mutation'] and b['no_unseen_padding_carried'] and b['packets_disjoint_ranges_preserved'] and
                 len(b['first_carry_ranges']) == 5 and
                 all(p in b['first_carry_paths'] for p in ('packets.py', 'channels.py')))
    save(OUT/'cpu-fixture-proof.json', {'ready': bool(ready), 'rows': rows,
         'meaning': 'Scripted source-availability contract only; no inference, no model win/loss claim',
         'all_owned_cpu_endpoints_closed': True, 'inference_calls': 0, 'owned_gpu_minutes': 0, 'vertex_usd': 0})
    assert ready, 'CPU contract failed; preserve receipts and keep model runs parked'
    print('Exact source survived the compactor. The model has yet to take the examination.')


if __name__ == '__main__':
    main()
