"""Freeze an activation-only candidate and two wholly synthetic fixtures, on CPU."""
from datetime import datetime, timezone
import difflib
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
PRIOR = ROOT / 'eval/dev-loop/20261022-1102-body-relaunch'
OLD = ROOT / 'submissions/v2-locator-bodies-20261022'
NEW = ROOT / 'submissions/v2-locator-activation-20261022'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def members(path):
    return {p.relative_to(path).as_posix(): sha(p) for p in sorted(path.rglob('*'))
            if p.is_file() and '__pycache__' not in p.parts}


def save(path, data):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(data, f, indent=2)


def fixture(name, source_path, symbol, direct):
    dest = OUT / name
    dest.mkdir()
    module = source_path.removesuffix('.py').replace('/', '.')
    tests = f'from {module} import {symbol}\n\ndef test_inside():\n    assert {symbol}(5) == 5\n'
    after = tests + f'\ndef test_bounds():\n    assert {symbol}(-3) == 0\n    assert {symbol}(11) == 10\n'
    files = {source_path: f'def {symbol}(value):\n    return value\n', 'tests/test_bounds.py': tests}
    if '/' in source_path:
        files[source_path.split('/')[0] + '/__init__.py'] = ''
        files['examples/display.py'] = 'def render_level(value):\n    return str(value)\n'
    blob = io.BytesIO()
    with tempfile.TemporaryDirectory(prefix='locator-activation-fixture-') as td:
        repo = Path(td)
        for n, value in files.items():
            p = repo / n
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(value, encoding='utf-8', newline='\n')
        for cmd in [['git','init','-q'], ['git','add','.'], ['git','-c','user.name=Synthetic Fixture','-c','user.email=synthetic@localhost','commit','-qm','Synthetic initial state']]:
            subprocess.run(cmd, cwd=repo, check=True, capture_output=True)
        with tarfile.open(fileobj=blob, mode='w:gz') as tar:
            for p in sorted(repo.rglob('*')):
                if p.is_file():
                    b = p.read_bytes()
                    info = tarfile.TarInfo(p.relative_to(repo).as_posix())
                    info.size = len(b); info.mtime = 0
                    tar.addfile(info, io.BytesIO(b))
    (dest / 'toy.tgz').write_bytes(blob.getvalue())
    patch = 'diff --git a/tests/test_bounds.py b/tests/test_bounds.py\n' + ''.join(difflib.unified_diff(tests.splitlines(True), after.splitlines(True), fromfile='a/tests/test_bounds.py', tofile='b/tests/test_bounds.py'))
    task = {'instance_id': 'synthetic_activation_' + name, 'repo': 'synthetic/locator-activation', 'base_commit': 'synthetic-initial',
            'problem_statement': f'Fix {symbol}' + (f' in {source_path}' if direct else '') + '. It must return 0 for values below 0, 10 for values above 10, and the original value otherwise. Keep the function signature. Make only a source-code change, verify it, and submit the patch.',
            'patch': '', 'test_patch': patch, 'FAIL_TO_PASS': ['tests/test_bounds.py::test_bounds'], 'PASS_TO_PASS': ['tests/test_bounds.py::test_inside']}
    save(dest / 'task.json', task)
    return {'name': name, 'source_path': source_path, 'symbol': symbol, 'files': members(dest)}


def main():
    prior = json.loads((PRIOR / 'adjudication.json').read_text())
    shutil.copytree(OLD, NEW)
    p = NEW / 'prompts/system.md'
    s = p.read_text()
    startup = '''# REQUIRED STARTUP: g4-locate
Before any repository search, source read, reproduction, or edit, make these three tool calls in order. Do this even when the issue names a source file.
1. Your first tool call is load_skill with skill_name = g4-locate.
2. After reading that skill, call run_skill_script with skill_name = g4-locate and file_path = scripts/install.py. Omit args, short_options and positional_args. Install once only.
3. After installation succeeds, call run_command with command = python3 /tmp/locate.py "exact identifiers from the issue". Replace the quoted words with actual identifiers or an exact error message from the issue; pass one command string.
Use the returned source bodies for the first edit when sufficient. These three calls count against the same 28-call budget. If installation or lookup fails, retain the error and continue with ordinary bounded searches; do not repeatedly install.

'''
    s = s.replace('# HARD LIMITS\n', startup + '# HARD LIMITS\n', 1)
    s = s.replace('- Never look outside /workspace. All dependencies are already installed.', '- Keep repository inspection inside /workspace. The installed /tmp/locate.py helper may be executed as instructed above; its source search stays inside the repository. All dependencies are already installed.')
    s = s.replace('- Calls 1-8: locate and read.', '- Calls 1-3: complete the required locator startup above. Calls 4-8: read only any additional context needed.')
    old = '- Calls 1-2: install and run g4-locate exactly as its skill instructions specify. It returns complete source bodies; use these directly for editing when sufficient. Read a RANGE_ONLY region only when needed. All skill and lookup calls count against the same 28-call budget.'
    assert old in s
    s = s.replace(old, '- Complete the required locator startup first. It returns complete source bodies; use these directly for editing when sufficient. Read a RANGE_ONLY region only when needed.')
    p.write_text(s, encoding='utf-8', newline='\n')
    p = NEW / 'skills/g4-locate/SKILL.md'
    s = p.read_text().replace('First call: run_skill_script', 'After this load_skill call, the next call is run_skill_script').replace('Second call: run_command', 'After successful installation, the next call is run_command')
    p.write_text(s, encoding='utf-8', newline='\n')
    (NEW / 'ACTIVATION_CHANGE.txt').write_text('Activation-only derivative of v2-locator-bodies-20261022. Explicit load, install, lookup startup; resolves the old two-call/load-first conflict and permits execution of the installed helper. Locator implementation, ranking, tool declarations, sampling and limits unchanged. No task-specific repository information.\n')
    changed = [n for n,v in members(OLD).items() if members(NEW).get(n) != v]
    assert changed == ['prompts/system.md', 'skills/g4-locate/SKILL.md'], changed
    fixtures = [fixture('direct', 'widget.py', 'clamp_widget', True), fixture('symbol', 'library/levels.py', 'bounded_level', False)]
    diagnosis = []
    for p in sorted((PRIOR / 'local-screen').glob('*candidate-transport/calls.jsonl')):
        rows = [json.loads(x) for x in p.read_text().splitlines()]
        request = json.dumps(rows[0]['request'])
        selected = [t['function']['name'] for r in rows for c in r.get('response', {}).get('choices', []) for t in (c.get('message') or {}).get('tool_calls', [])]
        diagnosis.append({'source': p.relative_to(ROOT).as_posix(), 'sha256': sha(p), 'two_call_instruction': 'Calls 1-2: install' in request,
                          'framework_load_first': 'read its full instructions before proceeding' in request, 'installation_path_visible_initially': 'scripts/install.py' in request,
                          'load_skill_calls': selected.count('load_skill'), 'run_skill_script_calls': selected.count('run_skill_script'), 'first_three_selected_tools': selected[:3]})
    save(OUT / 'diagnosis.json', {'rows': diagnosis, 'interpretation': 'A contradictory two-call startup omitted the framework-required load step and hid installation details until loading. Ordinary search/reproduction won in all four traces. This supports an activation defect, not a complete causal account of model choices.'})
    plan = {'created_utc': datetime.now(timezone.utc).isoformat(), 'old_bundle': OLD.relative_to(ROOT).as_posix(), 'new_bundle': NEW.relative_to(ROOT).as_posix(),
            'old_members': members(OLD), 'new_members': members(NEW), 'unchanged_baseline': members(ROOT / 'submissions/ext-budgetaware-v2'),
            'fixtures': fixtures, 'schedule': [['direct','old'],['direct','new'],['symbol','new'],['symbol','old']],
            'max_model_requests_per_episode': 8, 'max_tool_calls': 28, 'max_minutes_per_episode': 8, 'concurrency': 1, 'retries': 0,
            'test_allocation_seconds': 1800, 'prior_gpu_seconds_today': prior['local_gpu_seconds_today'], 'daily_gpu_limit_seconds': 14400,
            'vertex_usd': 0, 'api_usd': 0, 'repository_attempts': 0, 'automatic_panel_launch': False,
            'acceptance': 'Both new-arm episodes must grade PASS, select load_skill then successful install then body-returning lookup as the first three tool calls, use that body before a successful source edit, and have zero transport/protocol errors. Report old-arm behavior separately; this is synthetic activation proof only.'}
    save(OUT / 'plan.json', plan)
    for name in ['episode.py', 'strict_proxy.py', 'local_stage.py', 'readout.py', 'owned_watchdog.py']:
        shutil.copyfile(PRIOR / name, OUT / name)
    launcher = (PRIOR / 'local_launch.py').read_text()
    start = launcher.index('    # A terminal API-readiness')
    end = launcher.index('    # Exercise the real WSL')
    launcher = launcher[:start] + "    assert not (OUT/'local-runtime.json').exists(), 'One synthetic allocation only'\n    authorization=json.loads((OUT/'authorization.json').read_text())\n    assert authorization['vertex_allocation_usd']==0 and authorization['authorized_relaunches']==1\n" + launcher[end:]
    (OUT / 'local_launch.py').write_text(launcher, encoding='utf-8', newline='\n')
    save(OUT / 'authorization.json', {'source': 'Owner: fix activation and prove on a small local synthetic test before another paired screen.', 'authorized_relaunches': 1,
        'vertex_allocation_usd': 0, 'remaining_local_gpu_seconds': min(1800, 14400 - prior['local_gpu_seconds_today']), 'prior_local_gpu_seconds': prior['local_gpu_seconds_today'],
        'prior_path': PRIOR.relative_to(ROOT).as_posix(), 'no_automatic_relaunch': True, 'synthetic_only': True})
    print('Activation candidate and four synthetic episodes frozen. The butler has corrected the order of ceremony.')


if __name__ == '__main__':
    main()
