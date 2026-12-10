"""CPU check for v2-shell (Codex T1) against v2: the real harness (swegemma 0.2.11 / ADK 1.36.1) with scripted fake models.

Three episodes on the synthetic slug task (eval/dev-loop/20261024-sprint0/m2-parallel-harness/fixture), v2-shell bundle:
  interface  read_file and edit_file (now undeclared), a sed read, the prompt's heredoc Python edit, a targeted test,
             get_status, submit_patch, final text. Expected: the request offers exactly the three tools; the two
             undeclared calls come back as tool errors and the episode carries on; the heredoc edit resolves the task.
  cap        34 echo calls through c32's fake (eval/dev-loop/20261024-c32/cpu_check.py), on v2 and on v2-shell.
             Expected: 28 execute, refusal from call 29, budget_warning at the same call in both. (The first run,
             cpu-check-20261031T064000, compared with v2's call 19 from 24 Oct and failed on 18; the 29 Oct c32-7m5
             check shows the same one-call shift for c32, 22 vs 23, so the control now runs alongside.)
  unknown    one read_file, then 34 echo calls. Records whether an undeclared call uses up the call allowance.
Also: bundle bytes differ from v2 only by the three specified edits, the packaged archive matches the bundle, parser
safety. No inference, no Docker (subprocess sandbox). Run in WSL with a task env python.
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
import cpu_check as c32_check  # noqa: E402  (reuses its echo fake, call table and m2_driver episode runner)

m2_driver = c32_check.m2_driver
PACKAGE = ROOT / 'eval/packages/v2-shell-20261031'
SHELL_TOOLS = ['get_status', 'run_command', 'submit_patch']

OLD = '''    out = []
    for ch in text.lower():
        if ch.isalnum():
            out.append(ch)
        else:
            out.append(sep)
    return "".join(out)
'''
NEW = '''    words = "".join(ch if ch.isalnum() else " " for ch in text.lower()).split()
    return sep.join(words)
'''
HEREDOC = f"""python - <<'PY'
from pathlib import Path
path = Path("textkit/slug.py")
text = path.read_text()
old = '''{OLD}'''
new = '''{NEW}'''
assert text.count(old) == 1, text.count(old)
path.write_text(text.replace(old, new, 1))
print("edited textkit/slug.py")
PY"""
INTERFACE = [
    ('read_file', {'filepath': 'textkit/slug.py'}),
    ('edit_file', {'filepath': 'textkit/slug.py', 'old_string': 'out = []', 'new_string': 'out = list()'}),
    ('run_command', {'command': "sed -n '1,13p' textkit/slug.py"}),
    ('run_command', {'command': HEREDOC}),
    ('run_command', {'command': 'timeout 150 python -m pytest tests/test_slug.py -x -q'}),
    ('get_status', {}),
    ('submit_patch', {}),
]


class Scripted:
    """Fake chat-completions server: answers agent requests from a list of tool calls, then a final text."""

    def __init__(self, script):
        self.n, self.tools_seen, self.system, self.user = 0, [], '', ''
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
                    fake.system = str(system)
                    fake.user = fake.user or str(next((m['content'] for m in body['messages'] if m['role'] == 'user'), ''))
                    fake.tools_seen.append(sorted(t['function']['name'] for t in body.get('tools') or []))
                    fake.n += 1
                    if fake.n <= len(script):
                        name, args = script[fake.n - 1]
                        msg = {'role': 'assistant', 'content': None, 'tool_calls': [
                            {'id': f'c{fake.n}', 'type': 'function',
                             'function': {'name': name, 'arguments': json.dumps(args)}}]}
                        finish = 'tool_calls'
                    else:
                        msg, finish = {'role': 'assistant', 'content': 'Fixed slugify.'}, 'stop'
                out = json.dumps({'id': 'x', 'object': 'chat.completion', 'model': body.get('model'),
                                  'choices': [{'index': 0, 'message': msg, 'finish_reason': finish}],
                                  'usage': {'prompt_tokens': 100, 'completion_tokens': 10, 'total_tokens': 110}}).encode()
                self.send_response(200); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out))); self.end_headers(); self.wfile.write(out)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_port}/v1/chat/completions'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def observations(trace_path):
    """(tool name, observation text) for every agent tool call, in order."""
    rows = []
    for s in json.loads(trace_path.read_text())['steps']:
        if s.get('source') != 'agent':
            continue
        for c in s.get('tool_calls') or []:
            rows.append((c.get('function_name') or c.get('name'), json.dumps(s.get('observation') or {})))
    return rows


def expected_bytes(base):
    """v2's files with exactly the three edits Codex specified (REPLY_CODEX_CANDIDATES.md, T1)."""
    agent = (base / 'agent.yaml').read_text().replace(
        '  - read_file\n  - edit_file\n  - write_file\n', '').replace(
        '  - get_code_neighbors\n  - search_similar_code\n  - get_code_subgraph\n', '')
    prompt = (base / 'prompts/system.md').read_text(encoding='utf-8')
    prompt = prompt.replace(
        'When both paths and line ranges are known, read these small regions in one run_command using sed with explicit '
        'line ranges, or use read_file for a single region.',
        'Read source through run_command. When paths and ranges are known, print the needed regions together with sed '
        'and explicit line ranges; when only a symbol is known, use git grep with bounded context in that command.')
    start = prompt.index('- Use edit_file for changes')
    end = prompt.index('do not rewrite the file from memory.', start) + len('do not rewrite the file from memory.')
    prompt = prompt[:start] + (
        '- Modify source through run_command using one inline Python script with a quoted heredoc. Read the existing '
        'file, set old and new to literal source strings, assert that old occurs exactly once, replace it once, and '
        'write the result. Copy old from a source observation; preserve unrelated content.\n'
        '- Use real line breaks in the Python source. Do not wrap the entire script in python -c. If the uniqueness '
        'assertion fails, read the needed region before constructing a new replacement. Create a new source file only '
        'when the issue requires it; never reconstruct an existing whole file from memory.') + prompt[end:]
    return {'agent.yaml': agent.encode(), 'prompts/system.md': prompt.encode('utf-8'),
            'eval_config.yaml': (base / 'eval_config.yaml').read_bytes(),
            'configs/sampling.yaml': (base / 'configs/sampling.yaml').read_bytes()}


def main():
    base, cand = ROOT / 'submissions/ext-budgetaware-v2', ROOT / 'submissions/v2-shell'
    as_specified = {f: (cand / f).read_bytes() == b for f, b in expected_bytes(base).items()}
    meta = json.loads((PACKAGE / 'package.json').read_text())
    with zipfile.ZipFile(PACKAGE / 'submission.zip') as zipped:
        zipped_members = {n: sha(zipped.read(n)) for n in zipped.namelist()}
    bundle_members = {p.relative_to(cand).as_posix(): sha(p.read_bytes())
                      for p in sorted(cand.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
    work = HERE / time.strftime('cpu-check-%Y%m%dT%H%M%S')
    work.mkdir()
    m2_driver.OUT = work
    result = {}

    fake = Scripted(INTERFACE)
    row = m2_driver.episode('interface', 'synthetic', str(cand), 'click_2397', fake.url, 'k', time.time() + 900)
    fake.server.shutdown()
    obs = observations(work / 'interface/episode/trace.json')
    result['interface'] = {
        'state': row['state'], 'agent_error': row['agent_error'], 'patch_files': row['patch_files'],
        'verdict': row['verdict'], 'tool_sets_offered': sorted({json.dumps(t) for t in fake.tools_seen}),
        'requests': len(fake.tools_seen), 'calls': [o[0] for o in obs],
        'observations': [o[1][:300] for o in obs],
        'system_has_heredoc_rule': 'Modify source through run_command' in fake.system,
        'system_mentions_read_or_edit_file': any(t in fake.system for t in ('read_file', 'edit_file', 'write_file')),
        'task_prompt_mentions_read_file': 'read_file' in fake.user,
        'task_prompt_mentions_graph_tools': any(t in fake.user for t in ('search_similar_code', 'get_code_subgraph'))}
    print('interface', json.dumps({k: v for k, v in result['interface'].items() if k != 'observations'}), flush=True)

    for name, bundle, script in (('cap-v2', base, None), ('cap', cand, None),
                                 ('unknown', cand, [('read_file', {'filepath': 'textkit/slug.py'})])):
        if script is None:
            fake = c32_check.Fake()
        else:
            fake = Scripted(script + [('run_command', {'command': f'echo call-{i}'}) for i in range(1, 35)])
        row = m2_driver.episode(name, 'synthetic', str(bundle), 'click_2397', fake.url, 'k', time.time() + 900)
        fake.server.shutdown()
        table = c32_check.call_table(work / name / 'episode/trace.json')
        result[name] = {'state': row['state'], 'agent_error': row['agent_error'],
                        'echo_calls_seen': sum(r['call'] is not None for r in table),
                        'executed': sum(r['executed'] for r in table),
                        'first_warning_call': c32_check.first(table, 'warning'),
                        'first_refused_call': c32_check.first(table, 'refused')}
        if name == 'unknown':
            result[name]['first_observation'] = observations(work / name / 'episode/trace.json')[0][1][:300]
        print(name, json.dumps(result[name]), flush=True)

    parser = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(cand)],
                            capture_output=True, text=True).stdout.strip()
    i, c, v, u = result['interface'], result['cap'], result['cap-v2'], result['unknown']
    errors = i['observations'][:2]
    checks = {
        'bundle == v2 plus exactly the three specified edits (eval_config, sampling byte-identical)':
            all(as_specified.values()),
        'packaged archive == bundle files == package.json':
            zipped_members == bundle_members == meta['members'] and sha((PACKAGE / 'submission.zip').read_bytes()) == meta['archive_sha256'],
        'parser-safe': 'parser-safe' in parser,
        'every agent request offers exactly run_command, get_status, submit_patch':
            i['tool_sets_offered'] == [json.dumps(SHELL_TOOLS)],
        'system prompt has the heredoc rule and names no removed workspace tool':
            i['system_has_heredoc_rule'] and not i['system_mentions_read_or_edit_file'],
        'harness task prompt mentions neither read_file nor graph tools':
            not i['task_prompt_mentions_read_file'] and not i['task_prompt_mentions_graph_tools'],
        'read_file and edit_file come back as tool errors and the episode continues':
            all('not found' in e and 'error' in e for e in errors) and i['calls'][2:] == [n for n, _ in INTERFACE[2:]],
        'heredoc edit applied: patch touches only textkit/slug.py and the task resolves':
            i['patch_files'] == ['textkit/slug.py'] and i['state'] == 'PASS',
        'cap: 28 calls execute, refusal from 29, budget_warning at the same call as v2 run alongside':
            c['executed'] == v['executed'] == 28 and c['first_refused_call'] == v['first_refused_call'] == 29
            and c['first_warning_call'] == v['first_warning_call'] is not None,
        'unknown: episode survives an undeclared call and still stops at the 28-call cap':
            'not found' in u['first_observation'] and u['executed'] in (27, 28),
    }
    for name, ok in checks.items():
        print(('PASS ' if ok else 'FAIL ') + name, flush=True)
    print('undeclared call uses up the allowance:', u['executed'] == 27, flush=True)
    (work / 'cpu-check.json').write_text(json.dumps({
        'archive_sha256': meta['archive_sha256'], 'as_specified': as_specified, 'parser': parser,
        'result': result, 'undeclared_call_counts': u['executed'] == 27, 'checks': checks}, indent=2))


if __name__ == '__main__':
    main()
