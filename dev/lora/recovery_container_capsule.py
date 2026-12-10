"""Durable prepared-container state at an idle recovery boundary.

This is filesystem/config restoration, not process checkpointing. Only the bound
idle init/sleep process shape is supported. No CLI launches task containers.
"""
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import threading

from recovery_prepared_runtime import PreparedContainerManager, RuntimeStateLost, digest

SCHEMA = 'recovery-container-capsule-v1'
ENGINE_KEYS = ('ID', 'ServerVersion', 'KernelVersion', 'OSType', 'Architecture',
               'Driver', 'CgroupDriver', 'CgroupVersion')
HOST_KEYS = ('Runtime', 'NetworkMode', 'NanoCpus', 'Memory', 'MemorySwap', 'PidsLimit',
             'CapDrop', 'SecurityOpt', 'ShmSize', 'Init', 'ReadonlyRootfs')
EPHEMERAL = ('/etc/hosts', '/etc/hostname', '/etc/resolv.conf')
PROBE = r'''
import base64, hashlib, json, os, pathlib, re, stat, subprocess, sys
root=sys.argv[1]
mounts=[]
for line in pathlib.Path('/proc/self/mountinfo').read_text().splitlines():
    fields=line.split(); split=fields.index('-')
    path=re.sub(r'\\([0-7]{3})',lambda m:chr(int(m.group(1),8)),fields[4])
    if path=='/usr/sbin/docker-init':
        if (pathlib.Path('/sbin/docker-init').resolve()!=pathlib.Path(path).resolve()
                or 'ro' not in fields[5].split(',') or not pathlib.Path(path).is_file()):
            raise ValueError('Unbound or writable merged-usr init mount')
    if not (path in ('/','/dev','/dev/pts','/dev/shm','/dev/mqueue','/dev/init','/sbin/docker-init','/usr/sbin/docker-init','/etc/hosts','/etc/hostname','/etc/resolv.conf')
            or path=='/proc' or path.startswith('/proc/') or path=='/sys' or path.startswith('/sys/')):
        raise ValueError('Unsupported mount outside durable image: '+repr(path))
    mounts.append({'path':path,'type':fields[split+1],'flags':sorted(fields[5].split(','))})
transient={}
for name in ('/dev/shm','/dev/mqueue'):
    p=pathlib.Path(name); info=p.stat()
    if list(p.iterdir()):raise ValueError('Live transient IPC state')
    transient[name]={'mode':stat.S_IMODE(info.st_mode),'uid':info.st_uid,'gid':info.st_gid}
for name in ('shm','sem','msg'):
    p=pathlib.Path('/proc/sysvipc')/name
    if p.exists() and len(p.read_text().strip().splitlines())>1:raise ValueError('Live System V IPC state')
ephemeral={}
for name in ('/etc/hosts','/etc/hostname','/etc/resolv.conf'):
    data=pathlib.Path(name).read_bytes()
    if len(data)>65536:raise ValueError('Ephemeral file exceeds limit')
    ephemeral[name]=base64.b64encode(data).decode()
def git(*args):
    return subprocess.run(['git',*args],cwd=root,check=True,capture_output=True).stdout
init={name:hashlib.sha256(pathlib.Path(name).read_bytes()).hexdigest() for name in ('/dev/init','/sbin/docker-init','/usr/sbin/docker-init') if pathlib.Path(name).is_file()}
print(json.dumps({'mounts':sorted(mounts,key=lambda x:x['path']),'transient':transient,'ephemeral':ephemeral,'init':init,
    'git':{'root':git('rev-parse','--show-toplevel').decode().strip(),
           'head':git('rev-parse','HEAD').decode().strip(),
           'status_b64':base64.b64encode(git('status','--porcelain=v1','-z','--untracked-files=all','--ignored')).decode()}}))
'''


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def write_new(path, data):
    with Path(path).open('xb') as stream:
        stream.write(data)
        stream.flush()
        import os
        os.fsync(stream.fileno())


def file_binding(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('Capsule input must be a regular file')
    with path.open('rb') as stream:
        return {'bytes': path.stat().st_size, 'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}


def engine_identity(client):
    info = client.info()
    result = {key: info.get(key) for key in ENGINE_KEYS}
    if (any(not value for value in result.values()) or result['OSType'] != 'linux'
            or result['Architecture'] not in ('x86_64', 'amd64')):
        raise ValueError('Unsupported or incomplete Docker host identity')
    return result


def host_identity(attrs):
    host, config = attrs['HostConfig'], attrs['Config']
    for key in ('Binds', 'Mounts', 'Tmpfs', 'VolumesFrom', 'Links', 'ExtraHosts', 'Dns',
                'DnsSearch', 'DnsOptions', 'PortBindings', 'DeviceCgroupRules', 'CapAdd', 'GroupAdd', 'Sysctls', 'Ulimits'):
        if host.get(key):
            raise ValueError('Unsupported host setting: ' + key)
    if (attrs.get('Mounts') or config.get('Volumes') or config.get('Healthcheck')
            or host.get('PidMode') not in (None, '', 'private')
            or host.get('IpcMode') not in (None, '', 'private')
            or host.get('CgroupnsMode') not in (None, 'private')
            or config.get('Cmd') != ['sleep', 'infinity'] or config.get('Entrypoint') not in (None, [])):
        raise ValueError('Unsupported runtime or mounted state')
    return {key: host.get(key) for key in HOST_KEYS}


def process_table(container):
    table = container.top(ps_args='-eo pid,ppid,comm,args')
    rows = table.get('Processes', [])
    if not 1 <= len(rows) <= 2 or any(len(row) != 4 for row in rows):
        raise ValueError('Unexpected live processes at snapshot boundary')
    sleepers = 0
    for pid, parent, command, args in rows:
        if not pid.isdigit() or not parent.isdigit():
            raise ValueError('Unbound process identity')
        if command == 'sleep' and args == 'sleep infinity':
            sleepers += 1
        elif not (command in ('docker-init', 'tini') and args.endswith(' -- sleep infinity')):
            raise ValueError('Background process cannot enter an image-only capsule')
    if sleepers != 1:
        raise ValueError('Exactly one idle task process is required')
    return sorted(rows)


def image_identity(image):
    image.reload()
    attrs = image.attrs
    if attrs.get('Os') != 'linux' or attrs.get('Architecture') != 'amd64':
        raise ValueError('Image platform mismatch')
    return {key: attrs.get(key) for key in ('Id', 'Os', 'Architecture', 'Variant', 'Config', 'RootFS')}


class CheckpointManager(PreparedContainerManager):
    """Serialize file/command operations, then permanently seal a captured episode."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.operation_lock = threading.RLock()
        self.sealed = False
        self.origin = 'agent-runtime'
        self.initial_processes = self.initial_probe = self.initial_host = None

    def exec(self, *args, **kwargs):
        with self.operation_lock:
            if self.sealed:
                raise RuntimeStateLost('Captured episode cannot execute another command')
            before = len(self.events)
            try:
                return super().exec(*args, **kwargs)
            finally:
                for event in self.events[before:]:
                    event['origin'] = self.origin

    def copy_to(self, *args, **kwargs):
        with self.operation_lock:
            if self.sealed:
                raise RuntimeStateLost('Captured episode cannot write another file')
            return super().copy_to(*args, **kwargs)

    def copy_from(self, *args, **kwargs):
        with self.operation_lock:
            if self.sealed:
                raise RuntimeStateLost('Captured episode cannot read another file')
            return super().copy_from(*args, **kwargs)

    def probe(self):
        before = self.origin
        self.origin = 'capsule-control'
        try:
            result = self.exec(self.container.id, 'python -B -I -S -c ' + shlex.quote(PROBE) + ' ' + shlex.quote(self.root), timeout=30)
            if result.exit_code:
                raise ValueError('Ephemeral-state or Git probe failed')
            value = json.loads(result.stdout)
            if value['git']['root'] != self.root:
                raise ValueError('Probe repository identity changed')
            return value
        finally:
            self.origin = before

    def start(self):
        self.origin = 'environment-start'
        container_id = super().start()
        try:
            self.initial_host = host_identity(self.container.attrs)
            self.initial_probe = self.probe()
            self.initial_processes = process_table(self.container)
            self.origin = 'agent-runtime'
            return container_id
        except BaseException:
            self.stop(container_id)
            raise


def capture(manager, client, destination, *, bodies, max_image_bytes=8589934592,
            minimum_free_bytes=32212254720):
    """Commit/export one paused idle container; all artifacts use exclusive writes."""
    destination = Path(destination).resolve()
    root = Path(manager.root).resolve()
    if destination == root or destination.is_relative_to(root) or root.is_relative_to(destination):
        raise ValueError('Capsule must not overlap the repository root')
    if (type(max_image_bytes) is not int or not 0 < max_image_bytes <= 8589934592
            or type(minimum_free_bytes) is not int or minimum_free_bytes < 0):
        raise ValueError('Invalid disk envelope')
    if not bodies or any(not re.fullmatch(r'evidence-[a-z0-9-]+\.(bin|json)', name)
                         or not isinstance(body, bytes) or len(body) > 33554432 for name, body in bodies.items()):
        raise ValueError('Explicit bounded boundary evidence is required')
    destination.mkdir(parents=True, exist_ok=False)
    image = None
    paused = False
    unpause_attempted = False
    def unpause_once():
        nonlocal paused, unpause_attempted
        unpause_attempted = True
        try:
            manager.container.unpause()
            paused = False
            manager.container.reload()
            if manager.container.attrs['State'].get('Paused'):
                raise ValueError('Unpause not confirmed')
        except BaseException as exc:
            write_new(destination/'unpause-failure.json', encode({'state': 'UNPAUSE_OUTCOME_UNCONFIRMED_NO_RETRY',
                'exception_type': type(exc).__name__, 'reason': str(exc)}))
            raise
    with manager.operation_lock:
        try:
            if manager.sealed or not manager.attestation:
                raise ValueError('Runtime is not available for a first capture')
            manager._owned(manager.container.id)
            if host_identity(manager.container.attrs) != manager.initial_host:
                raise ValueError('Runtime host configuration drifted')
            if manager.config_sha256(manager.container.attrs) != manager.expected_config_sha256:
                raise ValueError('Runtime image configuration drifted')
            if shutil.disk_usage(destination).free < max_image_bytes + minimum_free_bytes:
                raise ValueError('Insufficient disk envelope for complete image export')
            probe = manager.probe()
            for key in ('mounts', 'transient', 'ephemeral', 'init'):
                if probe[key] != manager.initial_probe[key]:
                    raise ValueError('Non-image state changed: ' + key)
            if process_table(manager.container) != manager.initial_processes:
                raise ValueError('Process identity changed before capture')
            engine = engine_identity(client)
            manager.sealed = True
            manager.container.pause()
            paused = True
            manager.container.reload()
            if not manager.container.attrs['State'].get('Paused'):
                raise ValueError('Container pause was not confirmed')
            if process_table(manager.container) != manager.initial_processes:
                raise ValueError('Process state changed before freeze')
            original_image = image_identity(client.images.get(manager.image_id))
            image = manager.container.commit(pause=False)
            identity = image_identity(image)
            layers = original_image['RootFS']['Layers']
            if identity['RootFS']['Layers'][:len(layers)] != layers:
                raise ValueError('Snapshot image lost original filesystem layers')
            if manager.config_sha256(identity) != manager.config_sha256(manager.container.attrs):
                raise ValueError('Commit changed bound image configuration')
            written = 0
            with (destination/'image.tar').open('xb') as stream:
                for chunk in image.save(named=False):
                    written += len(chunk)
                    if written > max_image_bytes:
                        raise ValueError('Complete image exceeds frozen export cap')
                    stream.write(chunk)
                stream.flush()
                import os
                os.fsync(stream.fileno())
            documents = {
                'image.json': identity, 'config.json': manager.container.attrs['Config'],
                'host.json': manager.initial_host, 'engine.json': engine, 'probe.json': probe,
                'processes.json': manager.initial_processes, 'initial-attestation.json': manager.attestation,
            }
            journal = []
            for index, event in enumerate(manager.events):
                row = {key: value for key, value in event.items() if key not in ('stdout', 'stderr')}
                for field in ('stdout', 'stderr'):
                    if field in event:
                        name = f'command-{index:04d}-{field}.bin'
                        write_new(destination/name, event[field])
                        row[field] = {'file': name, **file_binding(destination/name)}
                journal.append(row)
            documents['journal.json'] = journal
            for name, document in documents.items():
                write_new(destination/name, encode(document))
            for name, body in bodies.items():
                write_new(destination/name, body)
            unpause_once()
            manifest = {
                'schema': SCHEMA, 'state': 'IDLE_CONTAINER_FILESYSTEM_CONFIG_CAPTURED',
                'at_utc': datetime.now(timezone.utc).isoformat(),
                'task_id': manager.task_id, 'root': manager.root, 'base_commit': manager.base_commit,
                'image_id': image.id, 'max_image_bytes': max_image_bytes,
                'files': {path.name: file_binding(path) for path in sorted(destination.iterdir())},
                'process_memory_restored': False, 'kernel_state_restored': False,
                'clock_pid_entropy_restored': False, 'ephemeral_state_policy': 'Unchanged empty IPC and bound generated files; compare/recreate on restore.',
                'training_admission': False,
            }
            write_new(destination/'manifest.json', encode(manifest))
            return {'state': manifest['state'], 'manifest_sha256': file_binding(destination/'manifest.json')['sha256'],
                    'image_id': image.id, 'image_bytes': written, 'journal_events': len(journal)}
        except BaseException as exc:
            write_new(destination/'failure.json', encode({
                'state': 'CAPTURE_FAILED_NO_RETRY', 'exception_type': type(exc).__name__,
                'reason': str(exc), 'created_image_id': image.id if image else None}))
            raise
        finally:
            manager.sealed = True
            if paused and not unpause_attempted:
                unpause_once()


def validate_capsule(directory, expected_manifest_sha256):
    directory = Path(directory)
    if (directory/'failure.json').exists() or (directory/'unpause-failure.json').exists():
        raise ValueError('Failed capsule cannot be restored')
    if file_binding(directory/'manifest.json')['sha256'] != expected_manifest_sha256:
        raise ValueError('Capsule manifest digest mismatch')
    manifest = json.loads((directory/'manifest.json').read_bytes())
    if manifest['schema'] != SCHEMA or manifest['state'] != 'IDLE_CONTAINER_FILESYSTEM_CONFIG_CAPTURED':
        raise ValueError('Unsupported or incomplete container capsule')
    for name, expected in manifest['files'].items():
        if not re.fullmatch(r'[a-z0-9-]+\.(json|bin|tar)', name) or file_binding(directory/name) != expected:
            raise ValueError('Capsule file identity mismatch')
    required = {'image.tar', 'image.json', 'config.json', 'host.json', 'engine.json', 'probe.json',
                'processes.json', 'initial-attestation.json', 'journal.json'}
    if not required <= set(manifest['files']):
        raise ValueError('Incomplete capsule state')
    return manifest


def capture_wire_boundary(manager, client, destination, *, record, bindings, **limits):
    """Bind provider bytes and the full causal prefix to the same container image."""
    wire = record['wire_capture']
    if (record.get('state') != 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE'
            or wire.get('next_request_sent') is not False):
        raise ValueError('Capture must precede the nominated next provider request')
    bodies = {}
    for prefix in ('request', 'previous_request', 'previous_response'):
        path = Path(wire[prefix+'_path'])
        if path.is_symlink() or path.stat().st_size > 32*1024*1024:
            raise ValueError('Unsupported retained wire body')
        body = path.read_bytes()
        if digest(body) != wire[prefix+'_sha256']:
            raise ValueError('Transport bytes changed before container capture')
        bodies['evidence-'+prefix.replace('_', '-')+'.bin'] = body
    bodies.update({
        'evidence-conversation.json': encode(record['request']['contents']),
        'evidence-boundary.json': encode(record),
        'evidence-bindings.json': encode(bindings),
    })
    return capture(manager, client, destination, bodies=bodies, **limits)


def restore(client, directory, destination, *, expected_manifest_sha256, owner, manager_type=CheckpointManager):
    """Restore once into a new owned container, preserving failed attempts for review.

Returns the manager already started at the captured boundary. It is not a fresh
base run and must not receive new model/time budgets.
"""
    directory, destination = Path(directory), Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    container = None
    try:
        manifest = validate_capsule(directory, expected_manifest_sha256)
        def read(name): return json.loads((directory/name).read_bytes())
        if engine_identity(client) != read('engine.json'):
            raise ValueError('Docker host identity changed')
        config, host, expected_probe = read('config.json'), read('host.json'), read('probe.json')
        write_new(destination/'start.json', encode({'at_utc': datetime.now(timezone.utc).isoformat(),
                  'manifest_sha256': expected_manifest_sha256, 'owner': owner, 'task_id': manifest['task_id']}))
        with (directory/'image.tar').open('rb') as stream:
            for event in client.api.load_image(stream, quiet=True):
                if 'error' in event:
                    raise ValueError('Image load failed')
        image = client.images.get(manifest['image_id'])
        if image_identity(image) != read('image.json'):
            raise ValueError('Loaded image identity mismatch')
        container = client.containers.create(image.id, command=config['Cmd'], entrypoint=config.get('Entrypoint') or [],
            hostname=config.get('Hostname'), domainname=config.get('Domainname'), user=config.get('User') or '',
            environment=config['Env'], working_dir=manifest['root'], network_mode='none', runtime='runc',
            mem_limit=host['Memory'], memswap_limit=host['MemorySwap'], nano_cpus=host['NanoCpus'],
            pids_limit=host['PidsLimit'], cap_drop=host['CapDrop'], security_opt=host['SecurityOpt'],
            shm_size=host['ShmSize'], init=host['Init'], read_only=host['ReadonlyRootfs'],
            ipc_mode='private', cgroupns='private',
            labels={'gemma.recovery.owner': owner, 'gemma.recovery.task': manifest['task_id']})
        container.start()
        manager = manager_type(container, owner=owner, task_id=manifest['task_id'], image_id=image.id,
            root=manifest['root'], base_commit=manifest['base_commit'],
            expected_config_sha256=PreparedContainerManager.config_sha256({'Config': config}))
        manager._owned(container.id)
        if (host_identity(container.attrs) != host or container.attrs['Image'] != image.id
                or manager.config_sha256(container.attrs) != manager.expected_config_sha256
                or container.diff()):
            raise ValueError('Restored initial image/config mismatch')
        manager.started = True
        manager.origin = 'capsule-control'
        # Docker regenerates these three bind-mounted files. Recreate only their
        # previously bound contents, then compare the complete supported probe.
        ephemerals = expected_probe['ephemeral']
        if set(ephemerals) != set(EPHEMERAL):
            raise ValueError('Unexpected generated-file set')
        script = ('import base64,json,pathlib; d=json.loads(' + repr(json.dumps(ephemerals)) + '); '
                  '[pathlib.Path(p).write_bytes(base64.b64decode(v,validate=True)) for p,v in d.items()]')
        result = manager.exec(container.id, 'python -B -I -S -c ' + shlex.quote(script), timeout=30)
        if result.exit_code:
            raise ValueError('Generated-file restoration failed')
        probe = manager.probe()
        if probe != expected_probe:
            raise ValueError('Restored supported runtime state differs from capture')
        processes = process_table(container)
        if sorted(row[2:] for row in processes) != sorted(row[2:] for row in read('processes.json')):
            raise ValueError('Restored idle process shape differs')
        manager.initial_host, manager.initial_probe, manager.initial_processes = host, probe, processes
        manager.attestation = {**read('initial-attestation.json'), 'container_id': container.id,
            'image_id': image.id, 'config_sha256': manager.expected_config_sha256,
            'state': 'PREPARED_RUNTIME_BOUND', 'restored_boundary_manifest_sha256': expected_manifest_sha256,
            'fresh_base_run': False, 'training_admission': False}
        manager.origin = 'agent-runtime'
        receipt = {'state': 'SUPPORTED_IDLE_CONTAINER_RESTORED', 'manifest_sha256': expected_manifest_sha256,
                   'container_id': container.id, 'image_id': image.id, 'fresh_base_run': False,
                   'process_memory_restored': False, 'kernel_state_restored': False, 'training_admission': False}
        write_new(destination/'result.json', encode(receipt))
        return manager, receipt
    except BaseException as exc:
        if container is not None:
            container.reload()
            if (container.attrs['Config'].get('Labels') or {}).get('gemma.recovery.owner') == owner:
                container.remove(force=True, v=True)
        write_new(destination/'failure.json', encode({'state': 'RESTORE_FAILED_NO_RETRY',
            'exception_type': type(exc).__name__, 'reason': str(exc),
            'created_container_id': container.id if container else None}))
        raise
