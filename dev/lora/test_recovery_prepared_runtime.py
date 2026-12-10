"""Installed loop plus real POSIX file/Git fixtures; no Docker daemon or inference."""
import os
os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')
import asyncio
from dataclasses import replace
import copy
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
from types import SimpleNamespace
import unittest

from adk_submission import ModelRegistry
from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from swegemma import context
from swegemma.config import EvalConfig
from swegemma.harness import agent_runner
from swegemma.models import Task
from swegemma.tools import workspace, execution, base

from recovery_prepared_runtime import (
    PreparedContainerManager, PreparedRuntime, RuntimeStateLost, digest,
    isolated_function, resolve_path,
)
from recovery_runner_v2 import collect_agent


class FixtureContainer:
    """Only a local temporary directory implements this fake container API."""
    id = 'synthetic-prepared-container'

    def __init__(self, root):
        self.root = root
        self.removed = False
        self.commands = []
        self.unknown_command = None
        self.changes = []
        self.attrs = {
            'Image': 'sha256:' + 'a' * 64, 'Mounts': [],
            'State': {'Status': 'running', 'Paused': False},
            'Config': {'WorkingDir': str(root), 'Env': ['CPU_FIXTURE=1'], 'User': '',
                       'Cmd': ['sleep', 'infinity'], 'Entrypoint': [], 'Volumes': None,
                       'Labels': {'gemma.recovery.owner': 'fixture-owner', 'gemma.recovery.task': 'synthetic_prepared'}},
            'HostConfig': {'Runtime': 'runc', 'DeviceRequests': [], 'Devices': [],
                           'NetworkMode': 'none', 'Privileged': False,
                           'NanoCpus': 1000000000, 'Memory': 4294967296, 'MemorySwap': 4294967296,
                           'PidsLimit': 512, 'CapDrop': ['ALL'], 'SecurityOpt': ['no-new-privileges:true']},
        }

    def reload(self):
        pass

    def diff(self):
        return self.changes

    def exec_run(self, command, *, workdir, **kwargs):
        self.commands.append((command, workdir))
        if self.unknown_command and self.unknown_command in command[-1]:
            return SimpleNamespace(exit_code=None, output=(b'', b''))
        result = subprocess.run(command, cwd=workdir, capture_output=True, timeout=10)
        return SimpleNamespace(exit_code=result.returncode, output=(result.stdout, result.stderr))

    def get_archive(self, source):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w') as archive:
            archive.add(source, arcname=Path(source).name)
        return iter([buffer.getvalue()]), {}

    def put_archive(self, target, data):
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            archive.extractall(target, filter='data')
        return True

    def remove(self, **kwargs):
        self.removed = True


class Actions(BaseLlm):
    model: str = 'synthetic-only'
    calls: int = 0
    mode: str = 'boundary'
    seen: list = []

    async def generate_content_async(self, llm_request, stream=False):
        self.calls += 1
        self.seen.append(llm_request.model_dump(mode='json'))
        if self.mode == 'boundary':
            actions = [
                ('read_file', {'filepath': 'sample.py'}),
                ('run_command', {'command': 'printf "literal /workspace stays unchanged"'}),
                ('write_file', {'filepath': 'generated.py', 'content': 'generated = True\n'}),
                ('edit_file', {'filepath': 'sample.py', 'old_string': 'missing', 'new_string': 'fixed'}),
            ]
        elif self.mode == 'unknown':
            actions = [('run_command', {'command': 'unknown-result-marker'})]
        elif self.mode == 'fallback':
            actions = [('edit_file', {'filepath': 'sample.py', 'old_string': 'value = 1', 'new_string': 'value = 2'})]
        else:
            actions = [('edit_file', {'filepath': 'sample.py', 'old_string': 'value = 1', 'new_string': 'value = 2'}),
                       ('submit_patch', {})]
        if self.mode in ('submit', 'fallback') and self.calls == len(actions) + 1:
            yield LlmResponse(content=types.Content(role='model', parts=[types.Part(text='Submitted.')]))
            return
        if self.calls > len(actions):
            raise AssertionError('Unexpected extra model request')
        name, args = actions[self.calls - 1]
        yield LlmResponse(content=types.Content(role='model', parts=[types.Part(
            function_call=types.FunctionCall(name=name, id='fixture-' + str(self.calls), args=args))]))


class FixtureRuntime(PreparedRuntime):
    def __init__(self, manager, model, **kwargs):
        super().__init__(manager, **kwargs)
        self.model = model

    def bind_runner(self, original, config, task):
        bound = super().bind_runner(original, config, task)
        def compile_fixture(**kwargs):
            self.tools = kwargs['tool_registry']
            return LlmAgent(name='fixture', model=self.model,
                            tools=list(self.tools.values()), instruction='Synthetic fixture only')
        return isolated_function(bound, {'compile_submission': compile_fixture})


class PreparedTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.root = self.directory / "repository 'with spaces"
        self.root.mkdir()
        (self.root / 'sample.py').write_text('value = 1\n')
        (self.root / '.gitignore').write_text('ignored.txt\n')
        self.external = self.directory / 'installed-dependency.txt'
        self.external.write_text('preserve this exact environment\n')
        self.git('init', '-q')
        self.git('config', 'user.email', 'synthetic@example.invalid')
        self.git('config', 'user.name', 'CPU Fixture')
        self.git('add', '.')
        self.git('commit', '-qm', 'Synthetic baseline')
        self.commit = self.git('rev-parse', 'HEAD').strip()
        self.container = FixtureContainer(self.root)
        self.manager = PreparedContainerManager(
            self.container, owner='fixture-owner', task_id='synthetic_prepared',
            image_id=self.container.attrs['Image'], root=str(self.root), base_commit=self.commit,
            expected_config_sha256=PreparedContainerManager.config_sha256(self.container.attrs))
        self.cfg = EvalConfig(tasks_path=self.directory/'tasks.jsonl', snapshots_dir=self.directory,
            results_dir=self.directory/'results', submission_dir=self.directory,
            models=ModelRegistry(), sandbox='subprocess', timeout_seconds=300,
            max_tool_calls=36, max_turns=80, max_time_minutes=8, display_mode='quiet',
            graph_dir=str(self.directory/'graphs'), embeddings_dir=str(self.directory/'embeddings'))
        self.task = Task(instance_id='synthetic_prepared', repo='test/mock_repo_prepared',
            base_commit=self.commit, problem_statement='Keep literal /workspace in user text.')
        self.sources = {module.__name__: digest(Path(module.__file__).read_bytes())
                        for module in (agent_runner, context, workspace, execution, base)}

    def git(self, *args):
        return subprocess.run(['git', *args], cwd=self.root, check=True,
                              capture_output=True, text=True).stdout

    def collect(self, *, mode='boundary', save_fails=False):
        model = Actions(mode=mode)
        runtime = FixtureRuntime(self.manager, model, expected_sources=self.sources)
        saved = []
        async def save(ctx, record):
            saved.append((ctx, record))
            self.assertEqual(ctx.sandbox.work_dir, str(self.root))
            self.assertEqual(self.external.read_text(), 'preserve this exact environment\n')
            if save_fails:
                raise OSError('Synthetic capture failure')
            return {'state': 'FIXTURE_BOUNDARY_ONLY', 'whole_runtime_restore_verified': False}
        result = asyncio.run(collect_agent(self.manager, self.cfg, self.task,
            self.directory/'must-not-be-extracted.tar', on_boundary=save,
            expected_runner_sha256=self.sources[agent_runner.__name__], prepared_runtime=runtime))
        return result, saved, model, runtime

    def test_actual_loop_uses_rooted_tools_preserves_environment_and_stops_at_error(self):
        originals = (agent_runner.SwegemmaContext, agent_runner.run_agent_sandbox, workspace.read_file)
        result, saved, model, runtime = self.collect()
        self.assertEqual(result['state'], 'BOUNDARY_STOPPED')
        self.assertEqual(result['stop_reason'], 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE')
        self.assertEqual(model.calls, 4)
        self.assertEqual(result['tool_calls_used'], 4)
        self.assertEqual(result['prepared_setup_steps'], list(PreparedRuntime.SETUP))
        self.assertEqual(len(saved), 1)
        self.assertEqual((self.root/'generated.py').read_text(), 'generated = True\n')
        self.assertEqual((self.root/'sample.py').read_text(), 'value = 1\n')
        self.assertEqual(saved[0][1]['event'], 'EDIT_TARGET_NOT_FOUND_OR_UNIQUE')
        self.assertIn('literal /workspace stays unchanged', str(model.seen))
        self.assertIn(str(self.root), str(model.seen))
        self.assertIn('Keep literal /workspace in user text.', str(model.seen))
        self.assertFalse(any('pip install' in cmd[-1] or 'git tag' in cmd[-1]
                             for cmd, _ in self.container.commands))
        self.assertTrue(self.container.removed)
        self.assertEqual(originals, (agent_runner.SwegemmaContext, agent_runner.run_agent_sandbox, workspace.read_file))

    def test_explicit_submit_uses_pinned_base_without_new_baseline_commit(self):
        result, saved, model, runtime = self.collect(mode='submit')
        self.assertEqual(result['state'], 'BASE_RUN_ENDED_WITHOUT_CAPTURE')
        self.assertIsNone(result['agent_error'])
        self.assertIn('+value = 2', result['agent_patch'])
        self.assertEqual(self.git('rev-parse', 'HEAD').strip(), self.commit)
        self.assertEqual(model.calls, 3)
        self.assertEqual(saved, [])
        self.assertTrue(self.container.removed)

    def test_unknown_exit_aborts_without_retry_and_cleans_up(self):
        self.container.unknown_command = 'unknown-result-marker'
        result, saved, model, _ = self.collect(mode='unknown')
        self.assertEqual(result['state'], 'RUNTIME_STATE_LOST')
        self.assertEqual(saved, [])
        self.assertEqual(model.calls, 1)
        self.assertEqual(sum('unknown-result-marker' in cmd[-1] for cmd, _ in self.container.commands), 1)
        self.assertEqual(self.manager.events[-1]['state'], 'EXECUTION_OUTCOME_UNKNOWN')
        self.assertTrue(self.container.removed)

    def test_failed_capture_stops_once_and_cleans_up(self):
        result, saved, model, _ = self.collect(save_fails=True)
        self.assertEqual(result['stop_reason'], 'BOUNDARY_SAVE_FAILED:OSError')
        self.assertEqual(model.calls, 4)
        self.assertEqual(len(saved), 1)
        self.assertTrue(self.container.removed)

    def test_paths_alias_real_root_and_reject_escape_and_external_symlinks(self):
        self.manager.start()
        self.assertEqual(resolve_path('/workspace/sample.py', str(self.root)), self.root/'sample.py')
        self.assertEqual(resolve_path(str(self.root/'sample.py'), str(self.root)), self.root/'sample.py')
        for value in ('../outside', '/etc/passwd', '/workspace/../outside'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                resolve_path(value, str(self.root))
        (self.root/'outside-link').symlink_to(self.external)
        with self.assertRaises(ValueError):
            self.manager.copy_from(self.container.id, str(self.root/'outside-link'), self.directory/'copy')
        (self.root/'inside-link').symlink_to(self.root/'sample.py')
        self.manager.copy_from(self.container.id, str(self.root/'inside-link'), self.directory/'copy')
        self.assertEqual((self.directory/'copy').read_text(), 'value = 1\n')
        self.manager.stop(self.container.id)

    def test_config_drift_rejected_before_any_command_and_owned_container_removed(self):
        self.container.attrs['Config']['Env'].append('UNDECLARED=1')
        with self.assertRaisesRegex(ValueError, 'mismatch'):
            self.manager.start()
        self.assertEqual(self.container.commands, [])
        self.assertTrue(self.container.removed)

    def test_device_access_rejected_before_commands(self):
        self.container.attrs['HostConfig']['DeviceRequests'] = [{'Count': -1}]
        with self.assertRaisesRegex(ValueError, 'isolation mismatch'):
            self.manager.start()
        self.assertTrue(self.container.removed)

    def test_unowned_container_is_never_executed_or_removed(self):
        self.container.attrs['Config']['Labels']['gemma.recovery.owner'] = 'another-owner'
        with self.assertRaises(RuntimeStateLost):
            self.manager.start()
        self.assertEqual(self.container.commands, [])
        self.assertFalse(self.container.removed)

    def test_modified_image_layer_is_rejected(self):
        self.container.changes = [{'Path': '/dependency', 'Kind': 0}]
        with self.assertRaisesRegex(ValueError, 'writable-layer'):
            self.manager.start()
        self.assertEqual(self.container.commands, [])
        self.assertTrue(self.container.removed)

    def test_dirty_initial_git_is_rejected_before_the_agent(self):
        (self.root/'sample.py').write_text('unbound initial state\n')
        with self.assertRaisesRegex(ValueError, 'check failed: clean'):
            self.manager.start()
        self.assertTrue(self.container.removed)

    def test_fallback_patch_uses_real_root_and_pinned_commit(self):
        self.cfg.budget = replace(self.cfg.budget, turns=2)
        result, saved, model, _ = self.collect(mode='fallback')
        self.assertEqual(result['state'], 'BASE_RUN_ENDED_WITHOUT_CAPTURE')
        self.assertIn('+value = 2', result['agent_patch'])
        self.assertEqual(model.calls, 2)
        self.assertEqual(saved, [])
        self.assertTrue(self.container.removed)

    def test_failed_fallback_indexing_is_not_a_valid_patch(self):
        self.cfg.budget = replace(self.cfg.budget, turns=2)
        original = self.container.exec_run
        def fail_index(command, **kwargs):
            if 'git add -N' in command[-1]:
                return SimpleNamespace(exit_code=1, output=(b'', b'fixture index failure'))
            return original(command, **kwargs)
        self.container.exec_run = fail_index
        result, saved, model, _ = self.collect(mode='fallback')
        self.assertEqual(result['state'], 'RUNTIME_STATE_LOST')
        self.assertEqual(result['stop_reason'], 'Fallback patch capture failed')
        self.assertNotIn('agent_patch', result)
        self.assertTrue(self.container.removed)

    def test_file_transfer_preserves_newline_path_and_opaque_bytes(self):
        self.manager.start()
        source = self.directory/'payload'
        source.write_bytes(b'\x00\xff\nopaque bytes')
        destination = self.root/'name with\nnewline.dat'
        self.manager.copy_to(self.container.id, source, str(destination))
        recovered = self.directory/'recovered'
        self.manager.copy_from(self.container.id, str(destination), recovered)
        self.assertEqual(recovered.read_bytes(), source.read_bytes())
        self.manager.stop(self.container.id)

    def test_unknown_status_values_are_not_coerced(self):
        self.manager.start()
        original = self.container.exec_run
        for value in (None, True, '0', -1, 256):
            self.container.exec_run = lambda *args, **kwargs: SimpleNamespace(exit_code=value, output=(b'', b''))
            with self.subTest(value=value), self.assertRaises(RuntimeStateLost):
                self.manager.exec(self.container.id, 'synthetic')
        self.container.exec_run = original
        self.manager.stop(self.container.id)

    def test_source_drift_and_disabled_testing_reject_before_start(self):
        bad = dict(self.sources)
        bad[agent_runner.__name__] = '0' * 64
        runtime = PreparedRuntime(self.manager, expected_sources=bad)
        with self.assertRaisesRegex(ValueError, 'source identities'):
            runtime.bind_runner(agent_runner.run_agent_sandbox, self.cfg, self.task)
        self.cfg.enable_sandbox_testing = False
        runtime = PreparedRuntime(self.manager, expected_sources=self.sources)
        with self.assertRaisesRegex(ValueError, 'test runners'):
            runtime.bind_runner(agent_runner.run_agent_sandbox, self.cfg, self.task)
        self.assertFalse(self.manager.started)


if __name__ == '__main__':
    unittest.main(verbosity=2)
