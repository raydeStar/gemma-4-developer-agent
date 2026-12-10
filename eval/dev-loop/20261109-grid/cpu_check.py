"""CPU check for the 9 Nov operating-point grid: the real harness (swegemma 0.2.11 / adk_submission 0.2.13 / ADK 1.36.1)
with a scripted fake model.

For v2-reads60 (the anchor) and each v2r-* bundle in grid.json (fifteen on 9 Nov, sixteen from 11 Nov), one episode on the synthetic slug task in which the
fake makes 66 cheap run_command calls, each with a short thought attached (reasoning_content). Read from the saved trace:
how many calls executed, where the harness budget_warning starts and where refusals start. Read from the raw request
the harness sends (recorded at the m2 proxy's ingress, before the proxy cleans it; that is the body vLLM gets on the
scorer): enable_thinking, thinking_token_budget, and whether earlier thoughts come back in the assistant messages.

Expected per cell:
  cap        the cap executes, refusal starts one call later, the warning starts (cap - 28) calls after the anchor's
  thinking   budget 0 -> enable_thinking false and no budget field; budget N -> enable_thinking true and budget N
  thoughts   carried (in later requests) when include_thoughts is true and thinking is on; never present when
             include_thoughts is false
  the rest   the same tools, system prompt and other request parameters as the anchor
Also: bundle bytes equal the specification, the packaged archive equals the bundle, parser safety.
No inference, no Docker (subprocess sandbox). Run in WSL with a task env python:
  wsl -e bash -lc "cd '/mnt/c/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp' &&
    /home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/click_2397/bin/python eval/dev-loop/20261109-grid/cpu_check.py"
The first run (cpu-check-20261109T142206, kept) read the request at the fake, where the proxy has already dropped the
thinking fields, so its thinking checks failed for every bundle; its cap checks passed. It also covered three "v2r-toff"
bundles that this grid no longer has (see research/plan-20261109/build_grid.py).
"""
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import threading
import time
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'eval/dev-loop/20261024-c32'))
import cpu_check as c32_check  # noqa: E402  (its call table and the m2_driver episode runner)
import par_proxy  # noqa: E402  (on sys.path via m2_driver)

m2_driver = c32_check.m2_driver
GRID = json.loads((ROOT / 'research/plan-20261109/grid.json').read_text())
ANCHOR = 'v2-reads60'
N_CALLS = 66
SEEN = []
_clean = par_proxy.clean_request


def recording_clean(body):
    msgs = body.get('messages') or []
    if any(m.get('role') == 'system' and 'autonomous software engineer' in str(m.get('content')) for m in msgs):
        with_thought = sum(1 for m in msgs if m.get('role') == 'assistant' and (m.get('reasoning') or m.get('reasoning_content')))
        SEEN.append({'params': {k: v for k, v in body.items() if k not in ('messages', 'tools')},
                     'assistant_messages': sum(1 for m in msgs if m.get('role') == 'assistant'),
                     'assistant_messages_with_thought': with_thought})
    return _clean(body)


par_proxy.clean_request = recording_clean


class Fake:
    """66 echo calls, each with a short thought, then text. Keeps the first agent request's tool names and system prompt."""

    def __init__(self):
        self.n, self.tools, self.system = 0, None, None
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
                    if fake.tools is None:
                        fake.tools = sorted(t['function']['name'] for t in body.get('tools') or [])
                        fake.system = str(system)
                    fake.n += 1
                    if fake.n <= N_CALLS:
                        msg = {'role': 'assistant', 'content': None, 'reasoning_content': f'thought {fake.n}', 'tool_calls': [
                            {'id': f'c{fake.n}', 'type': 'function',
                             'function': {'name': 'run_command', 'arguments': json.dumps({'command': f'echo call-{fake.n}'})}}]}
                        finish = 'tool_calls'
                    else:
                        msg, finish = {'role': 'assistant', 'content': 'Done.'}, 'stop'
                out = json.dumps({'id': 'x', 'object': 'chat.completion', 'model': body.get('model'),
                                  'choices': [{'index': 0, 'message': msg, 'finish_reason': finish}],
                                  'usage': {'prompt_tokens': 100, 'completion_tokens': 10, 'total_tokens': 110}}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_port}/v1/chat/completions'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def spec_ok(name, cell):
    base, cand = ROOT / 'submissions' / ANCHOR, ROOT / 'submissions' / name
    sampling = (base / 'configs/sampling.yaml').read_bytes()
    if cell['thinking_budget'] != 4096:
        sampling = sampling.replace(b'  thinking_budget: 4096', f"  thinking_budget: {cell['thinking_budget']}".encode())
    if not cell['carry_thoughts']:
        sampling = sampling.replace(b'  include_thoughts: true', b'  include_thoughts: false')
    evalc = (base / 'eval_config.yaml').read_bytes().replace(b'  max_tool_calls: 28', f"  max_tool_calls: {cell['max_tool_calls']}".encode())
    want = {'agent.yaml': (base / 'agent.yaml').read_bytes(), 'prompts/system.md': (base / 'prompts/system.md').read_bytes(),
            'configs/sampling.yaml': sampling, 'eval_config.yaml': evalc}
    bytes_ok = all((cand / f).read_bytes() == b for f, b in want.items())
    pack = ROOT / cell['package']
    meta = json.loads((pack / 'package.json').read_text())
    with zipfile.ZipFile(pack / 'submission.zip') as z:
        zipped = {n: sha(z.read(n)) for n in z.namelist()}
    bundle = {p.relative_to(cand).as_posix(): sha(p.read_bytes()) for p in sorted(cand.rglob('*')) if p.is_file()}
    packed = zipped == bundle == meta['members'] and sha((pack / 'submission.zip').read_bytes()) == meta['archive_sha256'] == cell['archive_sha256']
    parser = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(cand)], capture_output=True, text=True).stdout
    return bytes_ok, packed, 'parser-safe' in parser


def episode(name, work):
    SEEN.clear()
    fake = Fake()
    row = m2_driver.episode(name, 'synthetic', str(ROOT / 'submissions' / name), 'click_2397', fake.url, 'k', time.time() + 900)
    fake.server.shutdown()
    table = c32_check.call_table(work / name / 'episode/trace.json')
    seen = list(SEEN)
    thinking = sorted({json.dumps([(r['params'].get('chat_template_kwargs') or {}).get('enable_thinking'),
                                   r['params'].get('thinking_token_budget')]) for r in seen})
    others = sorted({json.dumps({k: v for k, v in r['params'].items() if k not in ('chat_template_kwargs', 'thinking_token_budget')},
                                sort_keys=True) for r in seen})
    later = [r for r in seen if r['assistant_messages'] >= 3]
    return {'state': row['state'], 'agent_error': row['agent_error'], 'executed': sum(r['executed'] for r in table),
            'first_warning_call': c32_check.first(table, 'warning'), 'first_refused_call': c32_check.first(table, 'refused'),
            'agent_requests': len(seen), 'thinking_seen': [json.loads(t) for t in thinking], 'other_params': others,
            'later_requests': len(later), 'later_requests_carrying_thoughts': sum(r['assistant_messages_with_thought'] > 0 for r in later),
            'tools': fake.tools, 'system_sha256': sha((fake.system or '').encode())}


def main():
    work = HERE / time.strftime('cpu-check-%Y%m%dT%H%M%S')
    work.mkdir()
    m2_driver.OUT = work
    result = {ANCHOR: episode(ANCHOR, work)}
    a = result[ANCHOR]
    print(ANCHOR, json.dumps({k: v for k, v in a.items() if k not in ('tools', 'system_sha256', 'other_params')}), flush=True)
    checks = {
        f'{ANCHOR}: 28 calls execute, refusal from 29': a['executed'] == 28 and a['first_refused_call'] == 29,
        f'{ANCHOR}: every request has thinking on at 4096': a['thinking_seen'] == [[True, 4096]] and a['agent_requests'] > 0,
        f'{ANCHOR}: earlier thoughts are re-sent in every later request':
            a['later_requests'] > 0 and a['later_requests_carrying_thoughts'] == a['later_requests'],
    }
    for name, cell in GRID.items():
        r = result[name] = episode(name, work)
        cap, budget, carry = cell['max_tool_calls'], cell['thinking_budget'], cell['carry_thoughts']
        bytes_ok, packed, parser_ok = spec_ok(name, cell)
        checks[f'{name}: bundle is the anchor with exactly the intended settings changed'] = bytes_ok
        checks[f'{name}: packaged archive == bundle == grid.json; parser-safe'] = packed and parser_ok
        checks[f'{name}: {cap} calls execute, refusal from {cap + 1}'] = r['executed'] == cap and r['first_refused_call'] == cap + 1
        checks[f"{name}: budget warning starts {cap - 28} calls after the anchor's"] = (
            a['first_warning_call'] is not None and r['first_warning_call'] == a['first_warning_call'] + cap - 28)
        want = [[False, None]] if budget == 0 else [[True, budget]]
        checks[f"{name}: every request has thinking {'off' if budget == 0 else f'on at {budget}'}"] = (
            r['thinking_seen'] == want and r['agent_requests'] > 0)
        if not carry:
            checks[f'{name}: no request carries an earlier thought'] = r['later_requests'] > 0 and r['later_requests_carrying_thoughts'] == 0
        elif budget > 0:
            checks[f'{name}: earlier thoughts are re-sent in every later request'] = (
                r['later_requests'] > 0 and r['later_requests_carrying_thoughts'] == r['later_requests'])
        checks[f'{name}: same tools, system prompt and other request parameters as the anchor'] = (
            r['tools'] == a['tools'] and r['system_sha256'] == a['system_sha256'] and r['other_params'] == a['other_params'])
        print(name, json.dumps({k: r[k] for k in ('executed', 'first_warning_call', 'first_refused_call', 'thinking_seen',
                                                  'later_requests', 'later_requests_carrying_thoughts')}), flush=True)
    for k, v in checks.items():
        print(('PASS ' if v else 'FAIL ') + k, flush=True)
    print(f"{sum(checks.values())}/{len(checks)} {'ALL PASS' if all(checks.values()) else 'SOME FAILED'}", flush=True)
    (work / 'cpu-check.json').write_text(json.dumps({'result': result, 'checks': checks}, indent=2))


if __name__ == '__main__':
    main()
