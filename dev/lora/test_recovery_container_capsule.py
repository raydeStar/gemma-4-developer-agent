"""Real temporary filesystem round trips behind a fake Docker image API."""
import ast
import base64
import copy
import io
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from recovery_container_capsule import (
    CheckpointManager, ENGINE_KEYS, EPHEMERAL, PROBE, capture, capture_wire_boundary, digest, encode,
    restore, validate_capsule,
)
from recovery_prepared_runtime import PreparedContainerManager, RuntimeStateLost
from test_recovery_prepared_runtime import FixtureContainer


def git(root, *args):
    return subprocess.run(['git', *args], cwd=root, capture_output=True, check=True).stdout


class FakeImage:
    def __init__(self, attrs, archive=b''):
        self.attrs, self.archive = attrs, archive
        self.id = attrs['Id']

    def reload(self):
        pass

    def save(self, named=False):
        assert named is False
        yield self.archive[:1000]
        yield self.archive[1000:]


class ImageContainer(FixtureContainer):
    def __init__(self, root, fullroot, client):
        super().__init__(root)
        self.fullroot, self.client = fullroot, client
        self.attrs['Config'].update(Hostname='frozen-host', Domainname='')
        self.attrs['HostConfig'].update(ShmSize=67108864, Init=True, ReadonlyRootfs=False)
        self.processes = [['101', '1', 'sleep', 'sleep infinity']]
        self.ephemeral = {path: base64.b64encode(('fixture '+path).encode()).decode() for path in EPHEMERAL}
        self.mounts = [{'path': '/', 'type': 'overlay', 'flags': ['rw']}]
        self.pauses = self.unpauses = self.commits = 0
        self.unpause_fails = False

    def top(self, **kwargs):
        return {'Titles': ['PID', 'PPID', 'COMMAND', 'COMMAND'], 'Processes': copy.deepcopy(self.processes)}

    def pause(self):
        self.pauses += 1
        self.attrs['State']['Paused'] = True

    def unpause(self):
        self.unpauses += 1
        if self.unpause_fails:
            raise OSError('Synthetic unpause uncertainty')
        self.attrs['State']['Paused'] = False

    def commit(self, pause):
        assert pause is False and self.attrs['State']['Paused']
        self.commits += 1
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w') as archive:
            archive.add(self.fullroot, arcname='rootfs')
        body = buffer.getvalue()
        image = FakeImage({
            'Id': 'sha256:'+digest(body), 'Os': 'linux', 'Architecture': 'amd64', 'Variant': None,
            'Config': copy.deepcopy(self.attrs['Config']),
            'RootFS': {'Type': 'layers', 'Layers': ['sha256:fixture-base', 'sha256:'+digest(body)]},
        }, body)
        self.client.image_map[image.id] = image
        return image

    def exec_run(self, command, **kwargs):
        # Only the explicitly generated restore program is interpreted here.
        # Never run its /etc writes against the test host.
        if 'base64.b64decode(v,validate=True)' in command[-1]:
            inner = shlex.split(command[-1])[-1]
            program = shlex.split(inner)[-1]
            tree = ast.parse(program)
            assign = next(node for node in tree.body if isinstance(node, ast.Assign))
            self.ephemeral = json.loads(ast.literal_eval(assign.value.args[0]))
            return SimpleNamespace(exit_code=0, output=(b'', b''))
        return super().exec_run(command, **kwargs)

    def start(self):
        self.attrs['State']['Status'] = 'running'


class FakeClient:
    def __init__(self, root):
        self.root = root
        self.image_map = {}
        self.loads = 0
        self.created = []
        self.engine = {key: 'fixture-'+key for key in ENGINE_KEYS}
        self.engine.update(OSType='linux', Architecture='x86_64')
        self.images = SimpleNamespace(get=lambda image_id: self.image_map[image_id])
        self.api = SimpleNamespace(load_image=self.load)
        self.containers = SimpleNamespace(create=self.create)

    def info(self):
        return dict(self.engine)

    def load(self, stream, quiet):
        assert quiet is True
        body = stream.read()
        self.loads += 1
        image = next(image for image in self.image_map.values() if image.archive == body)
        assert digest(body) == image.id.removeprefix('sha256:')
        yield {'stream': 'fixture loaded'}

    def create(self, image_id, **kwargs):
        image = self.image_map[image_id]
        destination = self.root / ('restored-'+str(len(self.created)))
        destination.mkdir()
        with tarfile.open(fileobj=io.BytesIO(image.archive)) as archive:
            archive.extractall(destination, filter='data')
        fullroot = destination/'rootfs'
        container = ImageContainer(fullroot/'workspace/project', fullroot, self)
        container.id = 'restored-container-'+str(len(self.created))
        container.attrs['Image'] = image_id
        container.attrs['Config'] = copy.deepcopy(image.attrs['Config'])
        container.attrs['Config']['Labels'] = kwargs['labels']
        container.attrs['Config']['WorkingDir'] = kwargs['working_dir']
        container.processes = [['201', '1', 'sleep', 'sleep infinity']]
        container.ephemeral = {path: base64.b64encode(b'regenerated').decode() for path in EPHEMERAL}
        self.created.append(container)
        return container


class FixtureManager(CheckpointManager):
    def probe(self):
        root = self.container.root
        return {'mounts': self.container.mounts, 'transient': {}, 'ephemeral': dict(self.container.ephemeral),
                'init': {'/dev/init': 'fixture-digest'}, 'git': {
                    'root': self.root, 'head': git(root, 'rev-parse', 'HEAD').decode().strip(),
                    'status_b64': base64.b64encode(git(root, 'status', '--porcelain=v1', '-z',
                                                      '--untracked-files=all', '--ignored')).decode()}}


class CapsuleTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.fullroot = self.directory/'rootfs'
        self.root = self.fullroot/'workspace/project'
        self.root.mkdir(parents=True)
        (self.root/'source.py').write_text('initial = True\n')
        (self.root/'.gitignore').write_text('ignored.dat\n')
        git(self.root, 'init', '-q')
        git(self.root, 'config', 'user.email', 'synthetic@example.invalid')
        git(self.root, 'config', 'user.name', 'Fixture')
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-qm', 'Synthetic initial')
        self.commit = git(self.root, 'rev-parse', 'HEAD').decode().strip()
        self.dependency = self.fullroot/'usr/local/lib/package/module.py'
        self.dependency.parent.mkdir(parents=True)
        self.dependency.write_text('dependency = 1\n')
        self.client = FakeClient(self.directory)
        self.container = ImageContainer(self.root, self.fullroot, self.client)
        self.client.image_map[self.container.attrs['Image']] = FakeImage({
            'Id': self.container.attrs['Image'], 'Os': 'linux', 'Architecture': 'amd64', 'Variant': None,
            'Config': copy.deepcopy(self.container.attrs['Config']),
            'RootFS': {'Type': 'layers', 'Layers': ['sha256:fixture-base']}})
        self.manager = FixtureManager(self.container, owner='fixture-owner', task_id='synthetic_prepared',
            image_id=self.container.attrs['Image'], root=str(self.root), base_commit=self.commit,
            expected_config_sha256=PreparedContainerManager.config_sha256(self.container.attrs))
        self.manager.start()
        self.capsule = self.directory/'capsule'

    def capture(self, **kwargs):
        return capture(self.manager, self.client, self.capsule,
            bodies={'evidence-request.bin': b'\x00raw request', 'evidence-conversation.json': b'{"full":"prefix"}'},
            minimum_free_bytes=0, max_image_bytes=16*1024*1024, **kwargs)

    def test_roundtrip_keeps_outside_repository_files_git_links_modes_and_journal(self):
        self.dependency.write_text('dependency = 2\n')
        (self.root/'source.py').write_text('changed = True\n')
        (self.root/'ignored.dat').write_bytes(b'\x00\xffuntracked')
        (self.root/'hardlink').hardlink_to(self.root/'ignored.dat')
        (self.root/'symlink').symlink_to('source.py')
        os.chmod(self.root/'source.py', 0o751)
        self.manager.exec(self.container.id, "printf '\\377\\000bytes'")
        receipt = self.capture()
        self.assertEqual((self.container.pauses, self.container.commits, self.container.unpauses), (1, 1, 1))
        self.assertTrue(self.manager.sealed)
        with self.assertRaises(RuntimeStateLost):
            self.manager.exec(self.container.id, 'another-command')
        restored, result = restore(self.client, self.capsule, self.directory/'restore-receipt',
            expected_manifest_sha256=receipt['manifest_sha256'], owner='restored-owner', manager_type=FixtureManager)
        self.addCleanup(restored.stop, restored.container.id)
        fs, repo = restored.container.fullroot, restored.container.root
        self.assertEqual((fs/'usr/local/lib/package/module.py').read_text(), 'dependency = 2\n')
        self.assertEqual((repo/'source.py').read_text(), 'changed = True\n')
        self.assertEqual((repo/'ignored.dat').read_bytes(), b'\x00\xffuntracked')
        self.assertEqual((repo/'ignored.dat').stat().st_ino, (repo/'hardlink').stat().st_ino)
        self.assertEqual(os.readlink(repo/'symlink'), 'source.py')
        self.assertEqual(stat.S_IMODE((repo/'source.py').stat().st_mode), 0o751)
        self.assertEqual(git(repo, 'rev-parse', 'HEAD').decode().strip(), self.commit)
        self.assertEqual(result['state'], 'SUPPORTED_IDLE_CONTAINER_RESTORED')
        journal = json.loads((self.capsule/'journal.json').read_bytes())
        self.assertEqual((self.capsule/journal[-1]['stdout']['file']).read_bytes(), b'\xff\x00bytes')
        self.assertEqual((self.capsule/'evidence-request.bin').read_bytes(), b'\x00raw request')
        self.assertFalse(result['process_memory_restored'])

    def test_background_process_rejected_without_commit(self):
        self.container.processes.append(['102', '101', 'python', 'python worker.py'])
        with self.assertRaisesRegex(ValueError, 'process'):
            self.capture()
        self.assertEqual(self.container.commits, 0)
        self.assertTrue((self.capsule/'failure.json').exists())
        self.assertTrue(self.manager.sealed)

    def test_generated_file_drift_rejected_before_pause(self):
        self.container.ephemeral['/etc/hosts'] = base64.b64encode(b'modified').decode()
        with self.assertRaisesRegex(ValueError, 'Non-image state'):
            self.capture()
        self.assertEqual(self.container.pauses, 0)

    def test_mount_drift_rejected(self):
        self.container.attrs['Mounts'] = [{'Destination': '/extra'}]
        with self.assertRaisesRegex(ValueError, 'mounted state'):
            self.capture()
        self.assertEqual(self.container.commits, 0)

    def test_archive_corruption_rejected_before_load_or_create(self):
        receipt = self.capture()
        with (self.capsule/'image.tar').open('ab') as stream:
            stream.write(b'corrupted')
        with self.assertRaisesRegex(ValueError, 'identity mismatch'):
            restore(self.client, self.capsule, self.directory/'restore',
                expected_manifest_sha256=receipt['manifest_sha256'], owner='restore', manager_type=FixtureManager)
        self.assertEqual(self.client.loads, 0)
        self.assertEqual(self.client.created, [])

    def test_host_drift_rejected_before_image_load(self):
        receipt = self.capture()
        self.client.engine['KernelVersion'] = 'different'
        with self.assertRaisesRegex(ValueError, 'host identity'):
            restore(self.client, self.capsule, self.directory/'restore',
                expected_manifest_sha256=receipt['manifest_sha256'], owner='restore', manager_type=FixtureManager)
        self.assertEqual(self.client.loads, 0)

    def test_unknown_unpause_is_not_retried_or_admitted(self):
        self.container.unpause_fails = True
        with self.assertRaisesRegex(OSError, 'uncertainty'):
            self.capture()
        self.assertEqual(self.container.unpauses, 1)
        self.assertTrue((self.capsule/'unpause-failure.json').exists())
        self.assertFalse((self.capsule/'manifest.json').exists())

    def test_second_capture_cannot_overwrite_or_repeat_snapshot(self):
        self.capture()
        with self.assertRaises(FileExistsError):
            self.capture()
        self.assertEqual(self.container.commits, 1)

    def test_changed_command_bytes_rejected(self):
        receipt = self.capture()
        journal = json.loads((self.capsule/'journal.json').read_bytes())
        path = self.capsule/journal[0]['stdout']['file']
        path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'identity mismatch'):
            validate_capsule(self.capsule, receipt['manifest_sha256'])

    def test_restore_probe_failure_removes_only_new_owned_container(self):
        receipt = self.capture()
        class WrongProbe(FixtureManager):
            def probe(self):
                value = super().probe()
                value['git']['head'] = '0'*40
                return value
        with self.assertRaisesRegex(ValueError, 'differs from capture'):
            restore(self.client, self.capsule, self.directory/'restore',
                expected_manifest_sha256=receipt['manifest_sha256'], owner='restore', manager_type=WrongProbe)
        self.assertEqual(len(self.client.created), 1)
        self.assertTrue(self.client.created[0].removed)
        self.assertFalse(self.container.removed)

    def test_wire_binding_rejects_changed_source_before_commit(self):
        body = self.directory/'wire.bin'
        body.write_bytes(b'actual wire body')
        wire = {'next_request_sent': False}
        for name in ('request', 'previous_request', 'previous_response'):
            wire[name+'_path'], wire[name+'_sha256'] = str(body), digest(body.read_bytes())
        record = {'state': 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE', 'wire_capture': wire,
                  'request': {'contents': [{'role': 'user', 'parts': [{'text': 'Full prefix'}]}]}}
        body.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'Transport bytes changed'):
            capture_wire_boundary(self.manager, self.client, self.capsule, record=record, bindings={})
        self.assertFalse(self.capsule.exists())
        self.assertEqual(self.container.commits, 0)

    def run_actual_probe(self, *, extra_mount='', ipc=False, merged_usr=False):
        fake = self.directory/'probe-files'
        for relative in ('proc/self', 'proc/sysvipc', 'dev/shm', 'dev/mqueue', 'etc', 'sbin'):
            (fake/relative).mkdir(parents=True, exist_ok=True)
        (fake/'proc/self/mountinfo').write_text(
            '1 0 0:1 / / rw,relatime - overlay overlay rw\n'
            '2 1 0:2 / /dev/shm rw,nosuid - tmpfs shm rw\n'
            '3 1 0:3 / /dev/init ro - tmpfs init ro\n' + extra_mount)
        for relative in ('etc/hosts', 'etc/hostname', 'etc/resolv.conf', 'dev/init'):
            (fake/relative).write_bytes(b'synthetic generated file')
        if merged_usr:
            (fake/'usr/sbin').mkdir(parents=True)
            (fake/'usr/sbin/docker-init').write_bytes(b'synthetic docker init')
            (fake/'sbin/docker-init').symlink_to('../usr/sbin/docker-init')
        for name in ('shm', 'sem', 'msg'):
            (fake/'proc/sysvipc'/name).write_text('header\n')
        if ipc:
            (fake/'dev/shm/live-state').write_bytes(b'cannot restore this silently')
        def virtual_path(value):
            value = str(value)
            if value.startswith(('/proc/', '/dev/', '/etc/', '/sbin/', '/usr/sbin/')):
                return fake/value.lstrip('/')
            return Path(value)
        output = io.StringIO()
        with patch.dict(sys.modules, {'pathlib': SimpleNamespace(Path=virtual_path)}), \
                patch.object(sys, 'argv', ['probe', str(self.root)]), patch.object(sys, 'stdout', output):
            exec(compile(PROBE, '<actual-container-probe>', 'exec'), {})
        return json.loads(output.getvalue())

    def test_actual_probe_records_git_mounts_generated_files_and_init_digest(self):
        probe = self.run_actual_probe()
        self.assertEqual(probe['git']['head'], self.commit)
        self.assertEqual(set(probe['ephemeral']), set(EPHEMERAL))
        self.assertEqual(probe['init']['/dev/init'], digest(b'synthetic generated file'))
        self.assertEqual(len(probe['mounts']), 3)

    def test_actual_probe_rejects_extra_mount_with_escaped_path(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported mount'):
            self.run_actual_probe(extra_mount='4 1 0:4 / /outside\\040mount rw - tmpfs extra rw\n')

    def test_actual_probe_rejects_nonempty_shared_memory(self):
        with self.assertRaisesRegex(ValueError, 'Live transient IPC'):
            self.run_actual_probe(ipc=True)

    def test_actual_probe_accepts_observed_readonly_merged_usr_init_alias(self):
        probe = self.run_actual_probe(merged_usr=True, extra_mount=
            '4 1 0:4 /usr/libexec/docker/docker-init /usr/sbin/docker-init ro,relatime - overlay overlay rw\n')
        self.assertEqual(probe['init']['/usr/sbin/docker-init'], digest(b'synthetic docker init'))
        self.assertEqual(probe['init']['/sbin/docker-init'], probe['init']['/usr/sbin/docker-init'])
        self.assertIn({'path': '/usr/sbin/docker-init', 'type': 'overlay', 'flags': ['relatime', 'ro']}, probe['mounts'])

    def test_actual_probe_rejects_writable_merged_usr_init_mount(self):
        with self.assertRaisesRegex(ValueError, 'Unbound or writable'):
            self.run_actual_probe(merged_usr=True, extra_mount=
                '4 1 0:4 /usr/libexec/docker/docker-init /usr/sbin/docker-init rw,relatime - overlay overlay rw\n')

    def test_actual_probe_rejects_unbound_merged_usr_init_path(self):
        with self.assertRaisesRegex(ValueError, 'Unbound or writable'):
            self.run_actual_probe(extra_mount=
                '4 1 0:4 /usr/libexec/docker/docker-init /usr/sbin/docker-init ro,relatime - overlay overlay rw\n')

    def test_actual_probe_still_rejects_other_usr_mounts(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported mount'):
            self.run_actual_probe(merged_usr=True, extra_mount=
                '4 1 0:4 / /usr/sbin/something-else ro,relatime - overlay overlay rw\n')

    def test_installed_loop_wire_capture_container_restore_integration(self):
        import asyncio
        import httpx
        from adk_submission import ModelRegistry
        from google.adk.agents import LlmAgent
        from google.adk.models.lite_llm import LiteLlm
        from swegemma import context
        from swegemma.config import EvalConfig
        from swegemma.harness import agent_runner
        from swegemma.models import Task
        from swegemma.tools import workspace, execution, base
        from recovery_prepared_runtime import PreparedRuntime, isolated_function
        from recovery_provider import RecoveryProvider
        from recovery_runner_v2 import collect_agent
        from test_recovery_wire import completion, FixtureStream
        self.manager = FixtureManager(self.container, owner='fixture-owner', task_id='synthetic_prepared',
            image_id=self.container.attrs['Image'], root=str(self.root), base_commit=self.commit,
            expected_config_sha256=PreparedContainerManager.config_sha256(self.container.attrs))
        cfg = EvalConfig(tasks_path=self.directory/'tasks.jsonl', snapshots_dir=self.directory,
            results_dir=self.directory/'results', submission_dir=self.directory, models=ModelRegistry(),
            sandbox='subprocess', timeout_seconds=300, max_tool_calls=36, max_turns=80,
            max_time_minutes=8, display_mode='quiet', graph_dir=str(self.directory/'graphs'),
            embeddings_dir=str(self.directory/'embeddings'))
        task = Task(instance_id='synthetic_prepared', repo='test/mock_repo_prepared',
            base_commit=self.commit, problem_statement='Synthetic full capture only.')
        sources = {module.__name__: digest(Path(module.__file__).read_bytes())
                   for module in (agent_runner, context, workspace, execution, base)}
        class WireRuntime(PreparedRuntime):
            def bind_runner(self, original, config, task):
                runner = super().bind_runner(original, config, task)
                def compile_fixture(**kwargs):
                    return LlmAgent(name='fixture', model=LiteLlm(model='openai/fixture'),
                        tools=list(kwargs['tool_registry'].values()), instruction='CPU fixture')
                return isolated_function(runner, {'compile_submission': compile_fixture})
        runtime = WireRuntime(self.manager, expected_sources=sources)
        calls = []
        async def handler(request):
            calls.append(request.content)
            return httpx.Response(200, stream=FixtureStream(json.dumps(completion()).encode()),
                                  headers={'Content-Type': 'application/json'})
        async def save(ctx, record):
            self.assertFalse(self.container.removed)
            return capture_wire_boundary(self.manager, self.client, self.capsule, record=record,
                bindings={'scope': 'synthetic-only'}, max_image_bytes=16*1024*1024, minimum_free_bytes=0)
        async def run():
            async with RecoveryProvider(endpoint='http://fixture.invalid/v1/chat/completions',
                    model='openai/fixture', api_key='FIXTURE_SECRET_NEVER_PERSIST',
                    destination=self.directory/'wire', timeout_seconds=30,
                    inner_transport=httpx.MockTransport(handler)) as provider:
                result = await collect_agent(self.manager, cfg, task, self.directory/'never-extracted.tar',
                    on_boundary=save, expected_runner_sha256=sources[agent_runner.__name__],
                    provider=provider, prepared_runtime=runtime)
            return result, provider
        with patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', side_effect=AssertionError('Real network forbidden')):
            result, provider = asyncio.run(run())
        self.assertEqual(result['stop_reason'], 'WIRE_BOUNDARY_CAPTURED_NOT_SENT')
        self.assertEqual(len(calls), 1)
        self.assertEqual(result['serialized_requests'], 2)
        self.assertTrue(provider.client.is_closed())
        self.assertTrue(self.container.removed)
        receipt = result['capture_receipt']
        restored, _ = restore(self.client, self.capsule, self.directory/'restore-integrated',
            expected_manifest_sha256=receipt['manifest_sha256'], owner='restored-owner', manager_type=FixtureManager)
        self.addCleanup(restored.stop, restored.container.id)
        self.assertEqual((restored.container.fullroot/'usr/local/lib/package/module.py').read_text(), 'dependency = 1\n')
        self.assertEqual((self.capsule/'evidence-previous-request.bin').read_bytes(), calls[0])
        self.assertFalse(any(b'FIXTURE_SECRET_NEVER_PERSIST' in path.read_bytes()
                             for path in self.capsule.iterdir() if path.is_file()))


if __name__ == '__main__':
    unittest.main(verbosity=2)
