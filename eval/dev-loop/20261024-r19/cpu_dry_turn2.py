"""CPU dry run of `r19.py run` against a scripted fake model (no GPU): turn 1 runs the check, turn 2 ends.
Checks the plumbing: per-task env subprocesses, 2-turn limit, grading and gate. Output: run-cpu-dry-*/."""
import json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
HERE = Path(__file__).resolve().parent

class H(BaseHTTPRequestHandler):
    n = {}
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        key = json.dumps(body['messages'][1]['content'] if len(body['messages']) > 1 else '')[:200]
        k = H.n.get(key, 0); H.n[key] = k + 1
        if k == 0:
            msg = {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'c1', 'type': 'function',
                   'function': {'name': 'run_command', 'arguments': json.dumps({'command': 'python check_contract.py; echo EXIT=$?'})}}]}
            fin = 'tool_calls'
        else:
            msg = {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'c2', 'type': 'function', 'function': {'name': 'run_command', 'arguments': json.dumps({'command': 'echo "# r19 dry edit" >> $(ls src/*/__init__.py | head -1)'})}}]}; fin = 'tool_calls'
        out = json.dumps({'id': 'x', 'object': 'chat.completion', 'model': 'm', 'choices': [{'index': 0, 'message': msg, 'finish_reason': fin}],
                          'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15}}).encode()
        self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(out))); self.end_headers(); self.wfile.write(out)

srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
env = {**os.environ, 'R19_UPSTREAM': f'http://127.0.0.1:{srv.server_port}/v1/chat/completions', 'R19_KEY': 'k',
       'R19_DEADLINE': str(time.time() + 1500), 'R19_RUN_DIR': time.strftime('run-cpu-dry-%H%M%S')}
p = subprocess.run([sys.executable, str(HERE / 'r19.py'), 'run'], env=env, capture_output=True, text=True, timeout=1500)
print(p.stdout[-3000:]); print(p.stderr[-2000:])
srv.shutdown()
