"""CPU check for v2-c32 against v2: the real harness (swegemma 0.2.11 / ADK 1.36.1) with a scripted fake model.

The fake makes 34 cheap run_command calls (echo), then a final text. From the saved trace we read, per call index,
whether it executed, carried the harness budget_warning, or was refused. Expected: v2 warns from call 19 and refuses
from call 29; v2-c32 warns from call 23 and refuses from call 33 (warning appears once remaining <= 10).
Also: bundle byte-identity outside eval_config.yaml, and parser safety. Run in WSL with a task env python.
"""
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
M2 = ROOT / 'eval/dev-loop/20261024-sprint0/m2-parallel-harness'
sys.path.insert(0, str(M2))
import m2_driver  # noqa: E402  (reuses its episode runner, proxy and synthetic fixture)

N_CALLS = 34


class Fake:
    def __init__(self):
        self.n = 0
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                system = next((m['content'] for m in body['messages'] if m['role'] == 'system'), '')
                if 'autonomous software engineer' not in str(system):
                    msg, finish = {'role': 'assistant', 'content': 'Summary.'}, 'stop'
                else:
                    fake.n += 1
                    if fake.n <= N_CALLS:
                        msg = {'role': 'assistant', 'content': None, 'tool_calls': [
                            {'id': f'c{fake.n}', 'type': 'function',
                             'function': {'name': 'run_command', 'arguments': json.dumps({'command': f'echo call-{fake.n}'})}}]}
                        finish = 'tool_calls'
                    else:
                        msg, finish = {'role': 'assistant', 'content': 'Done.'}, 'stop'
                out = json.dumps({'id': 'x', 'object': 'chat.completion', 'model': body.get('model'),
                                  'choices': [{'index': 0, 'message': msg, 'finish_reason': finish}],
                                  'usage': {'prompt_tokens': 100, 'completion_tokens': 10, 'total_tokens': 110}}).encode()
                self.send_response(200); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out))); self.end_headers(); self.wfile.write(out)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_port}/v1/chat/completions'


def call_table(trace_path):
    rows = []
    for s in json.loads(trace_path.read_text())['steps']:
        for c in (s.get('tool_calls') or []) if s.get('source') == 'agent' else []:
            obs = json.dumps(s.get('observation') or {})
            cmd = (c.get('arguments') or {}).get('command', '')
            rows.append({'call': int(cmd.split('-')[-1]) if cmd.startswith('echo call-') else None,
                         'executed': 'call-' in obs and 'stdout' in obs,
                         'warning': 'budget_warning' in obs, 'refused': 'Budget' in obs and 'xceed' in obs})
    return rows


def first(rows, key):
    hits = [r['call'] for r in rows if r[key]]
    return min(hits) if hits else None


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    base, cand = ROOT / 'submissions/ext-budgetaware-v2', ROOT / 'submissions/v2-c32'
    identical = {f: sha(base / f) == sha(cand / f) for f in ['agent.yaml', 'configs/sampling.yaml', 'prompts/system.md']}
    cfg_diff = [l for l in (cand / 'eval_config.yaml').read_text().splitlines()
                if l not in (base / 'eval_config.yaml').read_text().splitlines()]
    work = HERE / time.strftime('cpu-check-%Y%m%dT%H%M%S')
    work.mkdir()
    m2_driver.OUT = work
    result = {}
    for name, bundle in (('v2', base), ('v2-c32', cand)):
        fake = Fake()
        row = m2_driver.episode(name, 'synthetic', str(bundle), 'click_2397', fake.url, 'k', time.time() + 900)
        fake.server.shutdown()
        table = call_table(work / name / 'episode/trace.json')
        result[name] = {'state': row['state'], 'agent_error': row['agent_error'], 'calls_seen': len(table),
                        'executed': sum(r['executed'] for r in table), 'first_warning_call': first(table, 'warning'),
                        'first_refused_call': first(table, 'refused')}
        print(name, json.dumps(result[name]), flush=True)
    parser = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(cand)],
                            capture_output=True, text=True).stdout.strip()
    checks = {
        'only eval_config differs (other files byte-identical)': all(identical.values()) and cfg_diff == ['  max_tool_calls: 32'],
        'parser-safe': 'parser-safe' in parser,
        'v2 executes 28 calls, refuses from 29': result['v2']['executed'] == 28 and result['v2']['first_refused_call'] == 29,
        'v2-c32 executes 32 calls, refuses from 33': result['v2-c32']['executed'] == 32 and result['v2-c32']['first_refused_call'] == 33,
        'budget_warning starts 4 calls later in v2-c32': (result['v2']['first_warning_call'] is not None and
            result['v2-c32']['first_warning_call'] == result['v2']['first_warning_call'] + 4),
    }
    for k, v in checks.items():
        print(('PASS ' if v else 'FAIL ') + k, flush=True)
    (work / 'cpu-check.json').write_text(json.dumps({'identical': identical, 'cfg_diff': cfg_diff, 'parser': parser,
                                                     'result': result, 'checks': checks}, indent=2))


if __name__ == '__main__':
    main()
