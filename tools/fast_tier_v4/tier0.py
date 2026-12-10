"""Recorded mock model through the real ADK dispatch and official recovery loop."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from pydantic import PrivateAttr
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from adk_submission import ModelRegistry
from swegemma.sandbox.base import BaseSandboxManager, ExecResult
from swegemma.harness import agent_runner

from common import HERE, read, save, sha
from worker import CONTRACT, configuration, public_task

REPLAY_STATE = {}


class ReplayModel(BaseLlm):
    model: str = 'mock-recorded'
    replay_key: str

    async def generate_content_async(self, llm_request, stream=False):
        state = REPLAY_STATE[self.replay_key]
        for content in llm_request.contents:
            for part in content.parts or []:
                if part.function_response:
                    response = part.function_response.model_dump(mode='json', exclude_none=True)
                    if response not in state['function_responses']:
                        state['function_responses'].append(response)
        message = state['responses'][state['cursor']] if state['cursor'] < len(state['responses']) else {'content': 'Replay exhausted.'}
        state['cursor'] += 1
        parts = []
        if message.get('reasoning_content'):
            parts.append(types.Part(text=message['reasoning_content'], thought=True))
        if message.get('content'):
            parts.append(types.Part(text=message['content']))
        for call in message.get('tool_calls') or []:
            function = call['function']
            args = function['arguments']
            args = json.loads(args) if isinstance(args, str) else args
            parts.append(types.Part(function_call=types.FunctionCall(name=function['name'], args=args, id=call.get('id'))))
        if not parts:
            parts = [types.Part(text='Replay exhausted.')]
        yield LlmResponse(content=types.Content(role='model', parts=parts),
                          finish_reason=types.FinishReason.STOP)


class MockIO(BaseSandboxManager):
    """Replay never executes recorded shell text. Only fixed Git commands run locally."""
    def __init__(self, folder, strict=False):
        self.folder = Path(folder)
        self.strict = strict
        self.stopped = False
        self.opaque_commands = 0
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / 'example.txt').write_text('before\n')
        for args in [['init', '-q'], ['config', 'user.email', 'tier0@invalid'],
                     ['config', 'user.name', 'Tier0'], ['add', '.'], ['commit', '-qm', 'baseline'],
                     ['tag', '_swegemma_baseline']]:
            subprocess.run(['git', *args], cwd=self.folder, check=True, capture_output=True)

    def start(self):
        return 'mock-owned'

    @property
    def work_dir(self):
        return '/workspace'

    def initialize(self, files=None):
        for name, body in (files or {}).items():
            self.write_file(name, body)

    def reset(self):
        raise RuntimeError('REPLAY_RESET_FORBIDDEN')

    def close(self):
        self.stopped = True

    def run_command(self, command, timeout=300, work_dir=None):
        return self.exec('mock-owned', command, timeout=timeout)

    def read_file(self, name):
        return self.target(name).read_text()

    def write_file(self, name, body):
        p = self.target(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body.encode() if isinstance(body, str) else body)

    def stop(self, sandbox_id):
        self.stopped = True

    def exec(self, sandbox_id, command, timeout=None):
        normalized = command.removeprefix('cd /workspace && ')
        if normalized == 'git add -N .':
            args = ['git', 'add', '-N', '.']
        elif normalized == '(git diff --binary _swegemma_baseline 2>/dev/null || git diff --binary HEAD)':
            args = ['git', 'diff', '--binary', '_swegemma_baseline']
        elif normalized in ['git status --porcelain', 'git status --short']:
            args = ['git', 'status', '--porcelain']
        elif 'find . -maxdepth 3' in command:
            return ExecResult(stdout='.\n./example.txt\n')
        else:
            self.opaque_commands += 1
            return ExecResult(stdout='[Tier 0 mock command output]\n')
        response = subprocess.run(args, cwd=self.folder, capture_output=True, text=True)
        return ExecResult(exit_code=response.returncode, stdout=response.stdout, stderr=response.stderr)

    def target(self, path):
        rel = str(path).removeprefix('/workspace/')
        p = (self.folder / rel).resolve()
        if not p.is_relative_to(self.folder.resolve()) or p == self.folder.resolve():
            raise ValueError('MOCK_PATH_ESCAPE')
        return p

    def copy_to(self, sandbox_id, source, target):
        if str(target).endswith('/'):
            target = str(target) + Path(source).name
        dest = self.target(target)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)

    def copy_from(self, sandbox_id, source, target):
        p = self.target(source)
        if not p.exists() and not self.strict:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('[Tier 0 mock source body]\n')
            subprocess.run(['git', 'add', '.'], cwd=self.folder, check=True, capture_output=True)
            subprocess.run(['git', 'commit', '-qm', 'mock fixture material'], cwd=self.folder, check=True, capture_output=True)
        shutil.copyfile(p, target)


def build_fixtures():
    base = CONTRACT / 'eval/phase18-C01-C02-authorized-replacement-r1/C01-C02-four-slot-diagnostic'
    fixtures = []
    invalid_total = 0
    for slot in sorted(base.glob('slot-*')):
        messages, refs = [], []
        for response in sorted((slot / 'capture').glob('*-response.body')):
            raw = read(response)
            assert raw.get('choices'), 'RECORDED_RESPONSE_WITHOUT_CHOICE'
            message = raw['choices'][0]['message']
            messages.append({k: message.get(k) for k in ['content', 'reasoning_content', 'tool_calls']})
            refs.append({'path': str(response), 'sha256': sha(response)})
        missing = []
        for turn, message in enumerate(messages):
            for call in message.get('tool_calls') or []:
                function = call['function']
                args = function['arguments']
                args = json.loads(args) if isinstance(args, str) else args
                if function['name'] == 'edit_file' and 'old_string' not in args:
                    missing.append({'turn': turn, 'call_id': call.get('id'), 'arguments_sha256': hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()})
        invalid_total += len(missing)
        fixtures.append({'name': slot.name, 'messages': messages, 'source_responses': refs,
                         'invalid_edit_missing_old_string': missing})
    assert len(fixtures) == 4 and invalid_total == 31, 'C01_C02_FIXTURE_COHORT_MISMATCH'
    result = {'scope': 'Recorded solver messages only; mock sandbox I/O; not repair/outcome reproduction',
              'fixtures': fixtures, 'invalid_edit_count': invalid_total}
    save(HERE / 'fixtures/C01-C02.json', result)
    return result


async def one_case(name, messages, folder, strict=False, turns=40):
    manager = MockIO(folder / 'repo', strict=strict)
    state = {'responses': messages, 'cursor': 0, 'function_responses': []}
    REPLAY_STATE[name] = state
    model = ReplayModel(replay_key=name)
    registry = ModelRegistry()
    registry.register('gemma-4-31b-it-qat-w4a16-ct', model)
    meta = {'instance_id': 'tier0-' + name, 'repo': 'synthetic/replay', 'base_commit': '0' * 40,
            'version': 'fixture', 'problem_statement': 'Exercise recorded dispatch and patch plumbing.', 'hints_text': ''}
    cfg = configuration(HERE / 'B00', folder / 'logs', meta, registry, replay=True)
    cfg.max_turns = turns
    cfg.budget = __import__('dataclasses').replace(cfg.budget, turns=turns)
    cfg.events_compaction_config = None
    # Mock setup only. The compiler, six tools, ADK runner, recovery and extraction are real.
    hooks = ['setup_container_wheels', 'extract_snapshot', 'setup_git_exclude', 'install_editable_package',
             'install_test_dependencies', 'setup_workspace_test_config', 'setup_baseline_commit']
    retry = agent_runner.ModelRetryPlugin
    with contextlib.ExitStack() as stack:
        for hook in hooks:
            stack.enter_context(patch.object(agent_runner, hook, lambda *a, **kw: None))
        stack.enter_context(patch.object(agent_runner, 'ModelRetryPlugin', lambda: retry(max_retries=0)))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            returned, error, trace = await agent_runner.run_agent_sandbox(manager, cfg, public_task(meta), Path('MOCK'))
    data = trace.to_dict()
    save(folder / 'trace.json', data)
    save(folder / 'function-responses.json', state['function_responses'])
    (folder / 'returned.patch').write_text(returned)
    return {'case': name, 'model_calls': state['cursor'], 'recorded_responses': len(messages),
            'responses_consumed': min(state['cursor'], len(messages)), 'error': error,
            'patch_bytes': len(returned.encode()), 'patch': returned,
            'function_responses': state['function_responses'], 'cleanup_verified': manager.stopped,
            'recorded_shell_commands_executed': 0}


def call(name, args):
    return {'tool_calls': [{'id': 'synthetic-' + name, 'type': 'function',
                           'function': {'name': name, 'arguments': json.dumps(args)}}]}


async def run(settings):
    output = Path(settings['output'])
    output.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    fixture_path = HERE / 'fixtures/C01-C02.json'
    fixtures = read(fixture_path) if fixture_path.exists() else build_fixtures()
    rows = []
    observed = 0
    with tempfile.TemporaryDirectory(prefix='gemma-tier0-') as temp:
        base = Path(temp)
        for fixture in fixtures['fixtures']:
            folder = base / fixture['name']
            folder.mkdir()
            r = await one_case(fixture['name'], fixture['messages'], folder, turns=len(fixture['messages']) + 4)
            assert r['responses_consumed'] == len(fixture['messages']), r
            missing = [f for f in r['function_responses'] if f['name'] == 'edit_file' and
                       'old_string' in json.dumps(f.get('response', {})) and
                       any(w in json.dumps(f.get('response', {})).lower() for w in ['missing', 'mandatory', 'required'])]
            # Equal error strings can recur; retain call IDs to count all original invalid edits.
            expected = len(fixture['invalid_edit_missing_old_string'])
            assert len(missing) == expected, {'case': r['case'], 'expected': expected, 'observed': len(missing)}
            observed += len(missing)
            shutil.copytree(folder, output / fixture['name'], ignore=shutil.ignore_patterns('repo'))
            rows.append({k: v for k, v in r.items() if k not in ['patch', 'function_responses']})
        for explicit in [True, False]:
            name = 'explicit-submit' if explicit else 'fallback-recovery'
            folder = base / name
            folder.mkdir()
            messages = [call('write_file', {'filepath': 'example.txt', 'content': 'changed\n'}),
                        call('read_file', {'filepath': 'example.txt'}),
                        call('edit_file', {'filepath': 'example.txt', 'old_string': 'changed', 'new_string': 'verified'}),
                        call('get_status', {})]
            if explicit:
                messages += [call('submit_patch', {}), {'content': 'Completed.'}]
            else:
                messages += [{'content': 'Done without submission.'}]
            r = await one_case(name, messages, folder, strict=True, turns=12)
            assert 'verified' in r['patch'] and r['cleanup_verified'], r
            submit_responses = [x for x in r['function_responses'] if x['name'] == 'submit_patch']
            assert bool(submit_responses) == explicit, r
            shutil.copytree(folder, output / name, ignore=shutil.ignore_patterns('repo'))
            rows.append({k: v for k, v in r.items() if k not in ['patch', 'function_responses']})
    assert observed == 31
    receipt = {'label': 'TIER0-MOCK', 'status': 'PASS', 'wall_seconds': time.monotonic() - started,
               'inference_calls': 0, 'fixtures_sha256': sha(fixture_path), 'cases': rows,
               'invalid_edits_rejected': observed, 'real_dispatch': True, 'real_recovery': True,
               'real_patch_extraction': True, 'real_submit_path': True, 'recorded_shell_commands_executed': 0}
    save(output / 'receipt.json', receipt)
    return receipt
