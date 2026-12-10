"""CPU check of M2 mechanics: the real harness runs the ParallelAgent bundles against a scripted fake model.

The fake answers per branch (detected from the system prompt) with fixed tool calls and fixed delays, so the checks
test the harness, not the model:
  C1 pair:   primary reads, edits, submits at ~4 s while the second branch is still mid-way (sleeps 3 s per call).
             Expect: concurrency, task ends on submit, no later requests, no live branch tasks.
  C2 noedit: primary only reads (1-minute cap); second applies its fix through the hand-over command.
             Expect: cap timeout, the handed-over patch is graded and resolves.
Run in WSL with a task env python:  <env>/bin/python cpu_check.py
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m2_driver  # noqa: E402

SLUG_FIX = '''def slugify(text, sep="-"):
    """Lower-case ``text`` and join its alphanumeric words with ``sep``."""
    words, cur = [], []
    for ch in text.lower():
        if ch.isalnum():
            cur.append(ch)
        elif cur:
            words.append("".join(cur)); cur = []
    if cur:
        words.append("".join(cur))
    return sep.join(words)
'''
OLD = SLUG_FIX.split('\n')[0]
HANDOVER = ('cd /tmp/second && git diff > /tmp/second.patch && cd "$OLDPWD" && if [ -s /tmp/second.patch ] && '
            'git diff --quiet; then git apply /tmp/second.patch && echo APPLIED; else echo SKIPPED; fi')
SECOND_EDIT = ("cd /tmp/second && python3 - <<'EOF'\nimport re, pathlib\np = pathlib.Path('textkit/slug.py')\n"
               "s = p.read_text()\ni = s.index('def slugify')\np.write_text(s[:i] + " + repr(SLUG_FIX) + ")\nEOF\necho EDITED")


def script(scenario, branch):
    second = [('run_command', {'command': 'rm -rf /tmp/second && git worktree prune && git worktree add -f --detach '
                                          '/tmp/second HEAD >/dev/null 2>&1 && echo READY'}),
              ('run_command', {'command': SECOND_EDIT}),
              ('run_command', {'command': HANDOVER}),
              None]
    if branch == 'second':
        return second, (3.0 if scenario == 'C1' else 1.0)
    if scenario == 'C1':
        cur = open(HERE / 'fixture_src_slug.txt').read() if (HERE / 'fixture_src_slug.txt').exists() else None
        return [('read_file', {'filepath': 'textkit/slug.py'}),
                ('run_command', {'command': "python3 - <<'EOF'\nimport pathlib\np = pathlib.Path('textkit/slug.py')\n"
                                            "s = p.read_text()\ni = s.index('def slugify')\np.write_text(s[:i] + "
                                            + repr(SLUG_FIX) + ")\nEOF\necho PRIMARY_EDITED"}),
                ('submit_patch', {}),
                None], 1.0
    return [('read_file', {'filepath': 'textkit/slug.py'})] * 200, 2.0


class Fake:
    def __init__(self, scenario):
        self.scenario, self.count, self.lock = scenario, {}, threading.Lock()
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                system = next((m['content'] for m in body['messages'] if m['role'] == 'system'), '')
                system = system if isinstance(system, str) else json.dumps(system)
                if 'second engineer on the issue' in system:
                    branch = 'second'
                elif 'PARALLEL COLLEAGUE' in system or 'TEST-ONLY PRIMARY' in system:
                    branch = 'primary'
                else:
                    branch = 'summary'  # ADK's compaction summariser (v2's own prompt also says "summary")
                with fake.lock:
                    n = fake.count.get(branch, 0); fake.count[branch] = n + 1
                if branch == 'summary':
                    msg, finish = {'role': 'assistant', 'content': 'Summary.'}, 'stop'
                else:
                    steps, delay = script(fake.scenario, branch)
                    time.sleep(delay)
                    step = steps[n] if n < len(steps) else None
                    if step is None:
                        msg, finish = {'role': 'assistant', 'content': 'Done.'}, 'stop'
                    else:
                        msg = {'role': 'assistant', 'content': None, 'tool_calls': [
                            {'id': f'call_{branch}_{n}', 'type': 'function',
                             'function': {'name': step[0], 'arguments': json.dumps(step[1])}}]}
                        finish = 'tool_calls'
                out = json.dumps({'id': 'x', 'object': 'chat.completion', 'model': body.get('model'),
                                  'choices': [{'index': 0, 'message': msg, 'finish_reason': finish}],
                                  'usage': {'prompt_tokens': 100, 'completion_tokens': 10, 'total_tokens': 110}}).encode()
                self.send_response(200); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out))); self.end_headers(); self.wfile.write(out)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_port}/v1/chat/completions'


def main():
    work = HERE / time.strftime('cpu-check-%Y%m%dT%H%M%S')  # never delete earlier evidence
    work.mkdir()
    # Short-cap copies of the bundles (CPU only): pair 2 min, noedit 1 min.
    for src, minutes in (('bundle-pair', 2), ('bundle-pair-noedit', 1)):
        dst = work / src
        shutil.copytree(HERE / src, dst)
        cfg = (dst / 'eval_config.yaml').read_text()
        (dst / 'eval_config.yaml').write_text(
            '\n'.join(f'  max_time_minutes: {minutes}' if 'max_time_minutes' in l else l for l in cfg.splitlines()) + '\n')
    m2_driver.OUT = work / 'run'
    m2_driver.OUT.mkdir()
    rows = []
    for scenario, name, bundle in (('C1', 'C1-pair', 'bundle-pair'), ('C2', 'C2-noedit', 'bundle-pair-noedit')):
        fake = Fake(scenario)
        rows.append(m2_driver.episode(name, 'synthetic', str(work / bundle), 'click_2397', fake.url, 'k',
                                      time.time() + 600))
        fake.server.shutdown()
        print(json.dumps({k: rows[-1].get(k) for k in ['scenario', 'state', 'agent_error', 'requests_by_branch',
                                                       'max_inflight', 'overlap_s', 'handover',
                                                       'requests_after_agent_end', 'live_tasks_after_20s',
                                                       'patch_files', 'verdict', 'tool_calls_by_author']}), flush=True)
    c1, c2 = rows
    checks = {
        'C1 runs without infrastructure error': c1['state'] in ('PASS', 'FAIL'),
        'C1 both branches called the model concurrently': c1['max_inflight'] >= 2 and c1['overlap_s'] > 0,
        'C1 primary submit ended the task (resolved by primary patch)': c1['state'] == 'PASS',
        'C1 no requests after the agent returned': c1['requests_after_agent_end'] == 0,
        'C1 no live branch tasks 20 s after return': not any(
            k in ' '.join(c1.get('live_tasks_after_20s') or []) for k in ('run_async', 'process_an_agent')),
        'C2 cap timeout recorded': 'timeout' in str(c2['agent_error']).lower(),
        'C2 second branch handed over (APPLIED)': c2['handover'] == 'APPLIED',
        'C2 handed-over patch graded and resolves': c2['state'] == 'PASS' and c2['patch_files'] == ['textkit/slug.py'],
        'trace saved in both': c1['trace_saved'] is True and c2['trace_saved'] is True,
    }
    for k, v in checks.items():
        print(('PASS ' if v else 'FAIL ') + k, flush=True)
    (work / 'cpu-check.json').write_text(json.dumps({'rows': rows, 'checks': checks}, indent=2))


if __name__ == '__main__':
    main()
