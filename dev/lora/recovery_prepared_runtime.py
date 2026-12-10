"""Prepared-image collection adapter; installed harness modules remain untouched.

This module supplies integration primitives, not a launch/admission CLI. A caller
must first create a dedicated container from an independently verified prepared
image. No task image is created, downloaded or reconstructed here.
"""
import ast
import functools
import hashlib
import inspect
import io
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shlex
import tarfile
import textwrap
import time

from recovery_runner import isolated_function


class RuntimeStateLost(BaseException):
    """Stop collection when a tool's execution state is unknowable. No retry."""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def repository_root(value):
    if (not isinstance(value, str) or not value.startswith('/') or value == '/'
            or posixpath.normpath(value) != value or '\x00' in value or '\n' in value):
        raise ValueError('An explicit normalized POSIX repository root is required')
    return value


def resolve_path(filepath, root, *, allow_root=True):
    """Resolve aliases lexically; the manager checks symlinks inside the container."""
    if not isinstance(filepath, str) or '\x00' in filepath:
        raise ValueError('Invalid workspace path')
    # Prefer the actual root: /workspace/project must not become project/project.
    for prefix in (root, '/workspace'):
        if filepath == prefix:
            filepath = ''
            break
        if filepath.startswith(prefix + '/'):
            filepath = filepath[len(prefix) + 1:]
            break
    if filepath.startswith('/'):
        raise ValueError('Path escapes the repository root')
    resolved = posixpath.normpath(posixpath.join(root, filepath))
    if resolved != root and not resolved.startswith(root + '/'):
        raise ValueError('Path escapes the repository root')
    if not allow_root and resolved == root:
        raise ValueError('A file path is required')
    return Path(resolved)


class PreparedContainerManager:
    """Own one supplied container; preserve its image, cwd and strict exit status."""

    def __init__(self, container, *, owner, task_id, image_id, root, base_commit,
                 expected_config_sha256, timeout_seconds=300):
        self.container = container
        self.owner, self.task_id = owner, task_id
        self.image_id, self.root = image_id, repository_root(root)
        self.base_commit = base_commit
        self.expected_config_sha256 = expected_config_sha256
        if not re.fullmatch('[0-9a-f]{40}', base_commit):
            raise ValueError('Pin the complete baseline commit')
        if not re.fullmatch('sha256:[0-9a-f]{64}', image_id):
            raise ValueError('Pin the prepared image ID')
        if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 300:
            raise ValueError('Explicit bounded command timeout required')
        self.timeout_seconds = timeout_seconds
        self.started = False
        self.closed = False
        self.events = []
        self.attestation = None

    @staticmethod
    def config_identity(attrs):
        """Compare runtime values across container JSON and OCI's omitted zeros.

        Only User, Entrypoint and Volumes receive empty defaults. Preserve
        environment ordering and every nonempty value; raw metadata stays in
        the evidence. An empty calling card is still the same butler.
        """
        config = attrs['Config']
        identity = {key: config.get(key) for key in (
            'Env', 'User', 'WorkingDir', 'Cmd', 'Entrypoint', 'Volumes')}
        for key, default in (('User', ''), ('Entrypoint', []), ('Volumes', {})):
            if identity[key] is None:
                identity[key] = default
        if (not isinstance(identity['User'], str)
                or not isinstance(identity['Entrypoint'], list)
                or any(not isinstance(item, str) for item in identity['Entrypoint'])
                or not isinstance(identity['Volumes'], dict)
                or any(not isinstance(key, str) or value != {}
                       for key, value in identity['Volumes'].items())):
            raise ValueError('Malformed runtime configuration defaults')
        return {'schema': 'recovery-runtime-config-v2', **identity}

    @staticmethod
    def config_sha256(attrs):
        return digest(json.dumps(PreparedContainerManager.config_identity(attrs),
            sort_keys=True, separators=(',', ':')).encode())

    def _owned(self, container_id):
        self.container.reload()
        labels = self.container.attrs['Config'].get('Labels') or {}
        if (container_id != self.container.id or labels.get('gemma.recovery.owner') != self.owner
                or labels.get('gemma.recovery.task') != self.task_id):
            raise RuntimeStateLost('Prepared container ownership changed')
        if self.closed:
            raise RuntimeStateLost('Prepared container is already closed')

    def start(self):
        if self.started or self.closed:
            raise ValueError('Prepared containers are single-use; no encore.')
        self._owned(self.container.id)
        try:
            attrs = self.container.attrs
            host = attrs['HostConfig']
            if (attrs['Image'] != self.image_id or attrs.get('Mounts')
                    or attrs['Config'].get('Volumes') or attrs['State'].get('Status') != 'running'
                    or attrs['State'].get('Paused')
                    or attrs['Config'].get('WorkingDir') != self.root
                    or self.config_sha256(attrs) != self.expected_config_sha256):
                raise ValueError('Prepared image/config/state mismatch')
            if (host.get('Runtime') != 'runc' or host.get('DeviceRequests') or host.get('Devices')
                    or host.get('Privileged') or host.get('NetworkMode') != 'none'
                    or host.get('NanoCpus') != 1000000000 or host.get('Memory') != 4294967296
                    or host.get('MemorySwap') != 4294967296 or host.get('PidsLimit') != 512
                    or host.get('CapDrop') != ['ALL']
                    or 'no-new-privileges:true' not in host.get('SecurityOpt', [])):
                raise ValueError('Prepared container resource/isolation mismatch')
            if self.container.diff():
                raise ValueError('Prepared image already has writable-layer changes')
            self.started = True
            commands = [
                ('root', 'git rev-parse --show-toplevel', self.root),
                ('head', 'git rev-parse HEAD', self.base_commit),
                ('clean', 'git status --porcelain=v1 --untracked-files=all', ''),
                ('git-boundary', 'test -d .git && test ! -L .git && test ! -e .git/commondir '
                 '&& test ! -s .git/objects/info/alternates', ''),
            ]
            for name, command, expected in commands:
                result = self.exec(self.container.id, command, timeout=30)
                if result.exit_code != 0 or result.stdout.strip() != expected:
                    raise ValueError('Prepared repository check failed: ' + name)
            self.attestation = {
                'state': 'PREPARED_RUNTIME_BOUND', 'task_id': self.task_id,
                'root': self.root, 'base_commit': self.base_commit, 'image_id': self.image_id,
                'config_sha256': self.expected_config_sha256,
                'container_id': self.container.id, 'initial_writable_layer_empty': True,
                'training_admission': False,
            }
            return self.container.id
        except BaseException:
            self.stop(self.container.id)
            raise

    def exec(self, container_id, command, *, timeout=None):
        from swegemma.sandbox.base import ExecResult
        self._owned(container_id)
        if not self.started:
            raise RuntimeStateLost('Prepared runtime has not started')
        timeout = self.timeout_seconds if timeout is None else timeout
        if type(timeout) is not int or not 1 <= timeout <= 300 or not isinstance(command, str):
            raise ValueError('Command or timeout outside prepared runtime bounds')
        started = time.perf_counter()
        event = {'command': command, 'timeout_seconds': timeout, 'workdir': self.root}
        self.events.append(event)
        try:
            response = self.container.exec_run(
                ['/bin/bash', '-c', 'timeout -k 5s ' + str(timeout) + ' /bin/bash -c ' + shlex.quote(command)],
                workdir=self.root, stdout=True, stderr=True, demux=True)
        except Exception as exc:
            event.update(state='EXECUTION_OUTCOME_UNKNOWN', exception_type=type(exc).__name__)
            raise RuntimeStateLost('Container execution outcome unknown') from exc
        event['exit_code'] = response.exit_code
        if (type(response.exit_code) is not int or not 0 <= response.exit_code <= 255
                or not isinstance(response.output, tuple) or len(response.output) != 2
                or any(x is not None and not isinstance(x, bytes) for x in response.output)):
            event['state'] = 'EXECUTION_OUTCOME_UNKNOWN'
            raise RuntimeStateLost('Missing exit status or malformed output; success is not inferred')
        stdout, stderr = (part or b'' for part in response.output)
        event.update(state='EXECUTED', stdout=stdout, stderr=stderr)
        if len(stdout) + len(stderr) > 32 * 1024 * 1024:
            raise RuntimeStateLost('Command output exceeds capture limit')
        return ExecResult(exit_code=response.exit_code,
                          stdout=stdout.decode('utf-8', errors='replace'),
                          stderr=stderr.decode('utf-8', errors='replace'),
                          duration_seconds=time.perf_counter() - started,
                          timed_out=response.exit_code == 124)

    def _remote_path(self, container_id, path):
        path = str(resolve_path(str(path), self.root))
        result = self.exec(container_id, 'realpath -mz -- ' + shlex.quote(path), timeout=30)
        resolved = result.stdout[:-1] if result.stdout.endswith('\x00') else ''
        if (result.exit_code or '\x00' in resolved
                or (resolved != self.root and not resolved.startswith(self.root + '/'))):
            raise ValueError('Container path or symlink escapes the repository')
        return resolved

    def copy_from(self, container_id, source, destination):
        source = self._remote_path(container_id, source)
        chunks, _ = self.container.get_archive(source)
        body = bytearray()
        for chunk in chunks:
            body.extend(chunk)
            if len(body) > 32 * 1024 * 1024:
                raise RuntimeStateLost('File capture exceeds limit')
        with tarfile.open(fileobj=io.BytesIO(body)) as archive:
            members = archive.getmembers()
            if len(members) != 1 or not members[0].isfile():
                raise ValueError('File tool requires one regular file')
            content = archive.extractfile(members[0]).read()
        Path(destination).write_bytes(content)

    def copy_to(self, container_id, source, destination):
        source = Path(source)
        if not source.is_file() or source.is_symlink():
            raise ValueError('File tool upload requires one regular host file')
        target = str(destination)
        if target.endswith('/'):
            target += source.name
        target = self._remote_path(container_id, target)
        content = source.read_bytes()
        if len(content) > 16 * 1024 * 1024:
            raise ValueError('File upload exceeds limit')
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w') as archive:
            member = tarfile.TarInfo(PurePosixPath(target).name)
            member.size, member.mode = len(content), 0o644
            archive.addfile(member, io.BytesIO(content))
        try:
            if not self.container.put_archive(str(PurePosixPath(target).parent), buffer.getvalue()):
                raise RuntimeError('Archive upload rejected')
        except Exception as exc:
            raise RuntimeStateLost('File write outcome unknown') from exc

    def get_sandbox(self, container_id):
        from swegemma.sandbox.base import ManagedSandbox
        self._owned(container_id)
        return ManagedSandbox(self, container_id, _work_dir=self.root)

    def verify_prepared(self, task_id, root, base_commit):
        self._owned(self.container.id)
        if (not self.attestation or (task_id, root, base_commit) !=
                (self.task_id, self.root, self.base_commit)):
            raise ValueError('Prepared environment attestation mismatch')
        return dict(self.attestation)

    def stop(self, container_id):
        self._owned(container_id)
        self.container.remove(force=True, v=True)
        self.closed = True


def replace_constants(function, replacements):
    """Change only enumerated harness-owned literals, never user command text."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    found = {key: 0 for key in replacements}
    class Literals(ast.NodeTransformer):
        def visit_Constant(self, node):
            if isinstance(node.value, str) and node.value in replacements:
                found[node.value] += 1
                return ast.copy_location(ast.Constant(replacements[node.value]), node)
            return node
    tree = Literals().visit(tree)
    if any(count != 1 for count in found.values()):
        raise ValueError('Installed harness literal layout changed')
    tree.body[0].decorator_list = []
    namespace = dict(function.__globals__)
    ast.increment_lineno(tree, function.__code__.co_firstlineno - 1)
    exec(compile(ast.fix_missing_locations(tree), inspect.getsourcefile(function), 'exec'), namespace)
    return namespace[function.__name__]


class PreparedRuntime:
    """Bind a prepared manager to the installed loop using local function copies."""
    SETUP = ('setup_container_wheels', 'extract_snapshot', 'setup_git_exclude',
             'install_editable_package', 'install_test_dependencies',
             'setup_workspace_test_config', 'setup_baseline_commit')
    ADD = 'cd /workspace && git add -N .'
    DIFF = 'cd /workspace && (git diff --binary _swegemma_baseline 2>/dev/null || git diff --binary HEAD)'

    def __init__(self, manager, *, expected_sources):
        self.manager = manager
        self.expected_sources = expected_sources
        self.setup_steps = []

    def bind_runner(self, original, config, task):
        from swegemma import context
        from swegemma.tools import workspace, execution, base
        modules = [inspect.getmodule(original), context, workspace, execution, base]
        actual = {module.__name__: digest(Path(module.__file__).read_bytes()) for module in modules}
        if actual != self.expected_sources:
            raise ValueError('Prepared runtime source identities changed')
        if task.instance_id != self.manager.task_id or task.base_commit != self.manager.base_commit:
            raise ValueError('Task does not match prepared runtime')
        if config.enable_sandbox_testing is False:
            raise ValueError('Prepared runtime may not alter installed test runners')
        root = self.manager.root
        add = 'cd ' + shlex.quote(root) + ' && git add -N .'
        diff = 'cd ' + shlex.quote(root) + ' && git diff --binary ' + self.manager.base_commit
        updated = replace_constants(original, {self.ADD: add, self.DIFF: diff})
        prompt = original.__globals__['build_agent_prompt']
        prompt_literals = {
            node.value: node.value.replace('`/workspace`', '`' + root + '`')
            for node in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(prompt))))
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and '`/workspace`' in node.value
        }
        if len(prompt_literals) != 2:
            raise ValueError('Installed repository prompt layout changed')
        updated_prompt = replace_constants(prompt, prompt_literals)
        runtime = self

        def tools_for(ctx):
            tools = {'run_command': execution.make_run_command(ctx),
                     'get_status': execution.make_get_status(ctx)}
            resolver = functools.partial(resolve_path, root=root)
            for name in ('read_file', 'write_file', 'edit_file'):
                body = isolated_function(getattr(workspace, name).__wrapped__, {'_resolve_workspace_path': resolver})
                factory = isolated_function(getattr(workspace, 'make_' + name), {name: base.budget_gated(body)})
                tools[name] = factory(ctx)

            @base.budget_gated(count_tool_call=False)
            def submit(ctx):
                first = ctx.docker.exec(ctx.container_id, add)
                if first.exit_code:
                    return base.error_response('GitDiffError', 'Could not index the patch')
                result = ctx.docker.exec(ctx.container_id, diff)
                if result.exit_code:
                    return base.error_response('GitDiffError', 'Could not capture the baseline diff')
                from swegemma.harness.verification import strip_protected_files_from_patch
                patch = result.stdout
                if not str(ctx.repo).startswith('test/mock_repo') and patch.strip():
                    patch = strip_protected_files_from_patch(patch, extra_protected_paths=list(
                        getattr(ctx.task, 'test_files', None) or ()))
                ctx.submitted_patch, ctx.patch_submitted = patch, True
                return base.ok_response(patch_size=len(patch), files_changed=patch.count('diff --git'))
            tools['submit_patch'] = isolated_function(execution.make_submit_patch, {'submit_patch': submit})(ctx)
            return tools

        class PreparedContext(original.__globals__['SwegemmaContext']):
            def create_tools(self):
                if runtime.setup_steps != list(runtime.SETUP):
                    raise ValueError('Prepared setup lifecycle incomplete')
                return tools_for(self)

        def setup_hook(name):
            def verify(manager, container_id, *args, **kwargs):
                if (manager is not runtime.manager or container_id != manager.container.id
                        or len(runtime.setup_steps) >= len(runtime.SETUP)
                        or runtime.SETUP[len(runtime.setup_steps)] != name):
                    raise ValueError('Prepared setup lifecycle changed')
                manager.verify_prepared(task.instance_id, root, task.base_commit)
                runtime.setup_steps.append(name)
            return verify

        tree = original.__globals__['build_workspace_tree_command']
        original_exec = original.__globals__['sandbox_exec']
        async def checked_exec(manager, container_id, command, *args, **kwargs):
            result = await original_exec(manager, container_id, command, *args, **kwargs)
            if command in (add, diff) and result.exit_code != 0:
                raise RuntimeStateLost('Fallback patch capture failed')
            return result
        replacements = {name: setup_hook(name) for name in self.SETUP}
        replacements.update(SwegemmaContext=PreparedContext, build_agent_prompt=updated_prompt,
                            sandbox_exec=checked_exec,
                            build_workspace_tree_command=lambda: tree(workspace_dir=shlex.quote(root)))
        return isolated_function(updated, replacements)
