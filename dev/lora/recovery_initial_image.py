"""Prepare one original task image without any evaluator input or upload path.

Caller-admitted preparation only. This module has no real-execution CLI, pull,
test invocation, retry, teacher client or model service.
"""
import json
from pathlib import Path
import re
import shlex
import shutil

from collection_image_identity import verify_image_identity
from recovery_container_capsule import (engine_identity, encode, file_binding, host_identity,
                                        image_identity, process_table, write_new)
from recovery_prepared_runtime import PreparedContainerManager, RuntimeStateLost, digest, repository_root


INVENTORY = r'''
import hashlib,json,os,pathlib,stat,sys
root=pathlib.Path(sys.argv[1]); maximum=int(sys.argv[2]); rows=[]; total=0
excluded={'proc','sys','dev','etc/hosts','etc/hostname','etc/resolv.conf'}
def excluded_path(path):
    value=path.relative_to(root).as_posix()
    return any(value==prefix or value.startswith(prefix+'/') for prefix in excluded)
for folder,dirs,files in os.walk(root,followlinks=False):
    parent=pathlib.Path(folder)
    dirs[:]=sorted(name for name in dirs if not excluded_path(parent/name))
    links=[name for name in dirs if (parent/name).is_symlink()]
    dirs[:]=[name for name in dirs if name not in links]
    for name in sorted(files+links):
        path=parent/name
        if excluded_path(path):continue
        info=path.lstat(); row={'path':'/'+path.relative_to(root).as_posix(),
            'mode':stat.S_IMODE(info.st_mode),'uid':info.st_uid,'gid':info.st_gid}
        if stat.S_ISLNK(info.st_mode):
            row.update(kind='symlink',target=os.readlink(path))
        elif stat.S_ISREG(info.st_mode):
            total+=info.st_size
            if total>maximum:raise ValueError('Filesystem inventory exceeds byte bound')
            with path.open('rb') as stream: checksum=hashlib.file_digest(stream,'sha256').hexdigest()
            row.update(kind='file',bytes=info.st_size,sha256=checksum)
        else:
            raise ValueError('Unsupported persistent special file')
        rows.append(row)
        if len(rows)>200000:raise ValueError('Filesystem inventory exceeds entry bound')
print(json.dumps({'root':'/','files':sorted(rows,key=lambda row:row['path']),
    'regular_bytes':total,'excluded_ephemeral_paths':sorted(excluded)},separators=(',',':')))
'''


def setup_command(plan, reviewed_template):
    if digest(reviewed_template.encode()) != plan['setup_template_sha256']:
        raise ValueError('Reviewed setup template changed')
    if not re.fullmatch('[0-9a-f]{40}', plan['base_commit']):
        raise ValueError('Complete baseline commit required')
    if reviewed_template.count('BOUND_BASE_COMMIT') != 1:
        raise ValueError('Unexpected setup template placeholder count')
    command = reviewed_template.replace('BOUND_BASE_COMMIT', plan['base_commit'])
    if digest(command.encode()) != plan['source_setup_sha256']:
        raise ValueError('Source setup does not match reviewed template')
    return command.strip().removesuffix('\\n')


def create_options(plan, owner):
    return dict(command=['sleep', 'infinity'], entrypoint=[], working_dir=plan['root'],
        network_mode='none', runtime='runc', mem_limit=4294967296, memswap_limit=4294967296,
        nano_cpus=1000000000, pids_limit=512, cap_drop=['ALL'],
        security_opt=['no-new-privileges:true'], init=True, shm_size=67108864,
        ipc_mode='private', cgroupns='private',
        environment={'CUDA_VISIBLE_DEVICES': '', 'NVIDIA_VISIBLE_DEVICES': 'void', 'OMP_NUM_THREADS': '1'},
        labels={'gemma.recovery.owner': owner, 'gemma.recovery.task': plan['task_id'],
                'gemma.recovery.role': 'initial-image-preparation'})


def require_isolation(container, plan, owner):
    container.reload()
    attrs, options = container.attrs, create_options(plan, owner)
    host, config = attrs['HostConfig'], attrs['Config']
    host_identity(attrs)
    if ((config.get('Labels') or {}).get('gemma.recovery.owner') != owner
            or (config.get('Labels') or {}).get('gemma.recovery.task') != plan['task_id']
            or config.get('WorkingDir') != plan['root']
            or attrs.get('Mounts') or host.get('Devices') or host.get('DeviceRequests') or host.get('Privileged')
            or host.get('NetworkMode') != 'none' or host.get('Runtime') != 'runc'
            or host.get('NanoCpus') != 1000000000 or host.get('Memory') != 4294967296
            or host.get('MemorySwap') != 4294967296 or host.get('PidsLimit') != 512
            or host.get('CapDrop') != ['ALL'] or 'no-new-privileges:true' not in host.get('SecurityOpt', [])):
        raise ValueError('Initial-image runtime ownership/isolation mismatch')
    env = dict(item.split('=', 1) for item in config.get('Env') or [])
    if any(env.get(key) != value for key, value in options['environment'].items()):
        raise ValueError('CPU-only environment changed')


def preserve_journal(directory, events):
    rows = []
    for index, event in enumerate(events):
        row = {key: value for key, value in event.items() if key not in ('stdout', 'stderr')}
        for field in ('stdout', 'stderr'):
            if field in event:
                name = f'command-{index:04d}-{field}.bin'
                write_new(directory/name, event[field])
                row[field] = {'file': name, **file_binding(directory/name)}
        rows.append(row)
    write_new(directory/'journal.json', encode(rows))


def prepare_image(client, plan, destination, opaque_destination, *, reviewed_template,
                  manifest_bytes, config_metadata, minimum_free_bytes=32212254720):
    """Build one image from the already-present pinned source; return no sandbox.

The API accepts metadata and the reviewed setup template only. Reference/test
patches, evaluator input files, test runners and agent issue text are not inputs.
"""
    root = repository_root(plan['root'])
    command = setup_command(plan, reviewed_template)
    if plan.get('state') != 'INITIAL_IMAGE_PREPARATION_BOUND_NOT_EXECUTED':
        raise ValueError('An explicit preparation plan is required')
    if type(minimum_free_bytes) is not int or minimum_free_bytes < 0:
        raise ValueError('Invalid storage reserve')
    destination, opaque_destination = Path(destination), Path(opaque_destination)
    if destination.resolve() == opaque_destination.resolve():
        raise ValueError('Opaque artifacts and public receipt must be separate')
    if not plan['initial_controls_passed'] or not plan.get('control_receipt_sha256'):
        raise ValueError('Passing initial controls must be bound before preparation')
    destination.mkdir(parents=True, exist_ok=False)
    opaque_destination.mkdir(parents=True, exist_ok=False, mode=0o700)
    write_new(destination/'start.json', encode({'plan_sha256': digest(encode(plan)),
        'task_id': plan['task_id'], 'state': 'PREPARATION_ATTEMPT_STARTED_NO_RETRY'}))
    container = manager = image = None
    result = {'task_id': plan['task_id'], 'state': 'PREPARATION_STARTED',
              'evaluator_inputs_opened': 0, 'files_uploaded': 0, 'tests_run': 0,
              'model_calls': 0, 'gpu_devices': 0, 'training_admission': False}
    try:
        if shutil.disk_usage(destination).free < minimum_free_bytes + plan['maximum_image_bytes']:
            raise ValueError('Insufficient preparation disk envelope')
        if client.containers.list(all=True, filters={'label': 'gemma.recovery.owner='+plan['owner']}):
            raise ValueError('An earlier preparation container still exists')
        source = client.images.get(plan['source_image'])  # Deliberately no pull path.
        identity = verify_image_identity(source.attrs, image_reference=plan['source_image'],
            manifest_bytes=manifest_bytes, config_metadata=config_metadata, expected_workdir=root,
            maximum_reported_bytes=plan['maximum_image_bytes'])
        write_new(destination/'source-identity.json', encode(identity))
        engine = engine_identity(client)
        container = client.containers.create(plan['source_image'], **create_options(plan, plan['owner']))
        require_isolation(container, plan, plan['owner'])
        if container.attrs['Image'] != identity['docker_image_id'] or container.diff():
            raise ValueError('Fresh source image identity or writable state differs')
        container.start()
        require_isolation(container, plan, plan['owner'])
        manager = PreparedContainerManager(container, owner=plan['owner'], task_id=plan['task_id'],
            image_id=identity['docker_image_id'], root=root, base_commit=plan['base_commit'],
            expected_config_sha256=PreparedContainerManager.config_sha256(container.attrs))
        manager.started = True  # Builder only: the base commit is checked after setup.
        def run(label, text, timeout=30, expected=None):
            event = manager.exec(container.id, text, timeout=timeout)
            manager.events[-1]['origin'] = 'initial-image-preparation'
            manager.events[-1]['phase'] = label
            if event.exit_code != 0 or expected is not None and event.stdout.strip() != expected:
                raise RuntimeStateLost('Initial preparation phase failed: '+label)
            return event
        run('git-boundary', 'test -d .git && test ! -L .git && test ! -e .git/commondir '
                            '&& test ! -s .git/objects/info/alternates')
        run('source-setup', command, timeout=300)
        run('root', 'git rev-parse --show-toplevel', expected=root)
        run('head', 'git rev-parse HEAD', expected=plan['base_commit'])
        run('clean', 'git status --porcelain=v1 --untracked-files=all', expected='')
        run('refs', 'git for-each-ref --format="%(refname) %(objectname)"',
            expected='refs/heads/scaleswe '+plan['base_commit'])
        run('reflogs', 'git reflog show --all --format=%H', expected='')
        run('unreachable-objects', 'git fsck --no-reflogs --unreachable', timeout=90, expected='')
        inventory_result = run('filesystem-inventory',
            'python -B -I -S -c '+shlex.quote(INVENTORY)+' / '+str(plan['maximum_image_bytes']), timeout=300)
        inventory = json.loads(inventory_result.stdout)
        if inventory.get('root') != '/' or not isinstance(inventory.get('files'), list):
            raise ValueError('Filesystem inventory missing')
        write_new(opaque_destination/'filesystem-inventory.json', encode(inventory))
        processes = process_table(container)
        require_isolation(container, plan, plan['owner'])
        config_sha256 = manager.config_sha256(container.attrs)
        container.pause()
        container.reload()
        if not container.attrs['State'].get('Paused') or process_table(container) != processes:
            raise ValueError('Initial image boundary did not quiesce')
        # The builder is removed after commit, so no uncertain unpause is retried.
        image = container.commit(pause=False)
        prepared = image_identity(image)
        source_layers = source.attrs['RootFS']['Layers']
        if (prepared['RootFS']['Layers'][:len(source_layers)] != source_layers
                or manager.config_sha256({'Config': prepared['Config']}) != config_sha256):
            raise ValueError('Prepared commit changed source layers or configuration')
        size = image.attrs.get('Size')
        if type(size) is not int or not 0 < size <= plan['maximum_image_bytes']:
            raise ValueError('Prepared image reported size is missing or exceeds cap')
        write_new(opaque_destination/'prepared-image.json', encode(prepared))
        result.update(state='INITIAL_IMAGE_PREPARED_NOT_EPISODE_STARTED',
            source_image_id=identity['docker_image_id'], prepared_image_id=image.id,
            prepared_config_sha256=config_sha256, root=root, base_commit=plan['base_commit'],
            filesystem_inventory=file_binding(opaque_destination/'filesystem-inventory.json'),
            inventory_entries=len(inventory['files']), inventory_regular_bytes=inventory['regular_bytes'],
            prepared_image_identity=file_binding(opaque_destination/'prepared-image.json'),
            reported_image_bytes=size, engine_identity=engine,
            initial_controls_repeated=False, prepared_state_live_restore_verified=False)
    except BaseException as exc:
        result.update(state='INITIAL_IMAGE_PREPARATION_FAILED_NO_RETRY',
                      exception_type=type(exc).__name__,
                      created_image_id=image.id if image else None)
    finally:
        if manager is not None:
            try:
                preserve_journal(opaque_destination, manager.events)
            except BaseException as exc:
                result.update(state='PREPARATION_EVIDENCE_FAILED_NO_RETRY',
                              journal_exception_type=type(exc).__name__)
        if container is not None:
            container.reload()
            if (container.attrs['Config'].get('Labels') or {}).get('gemma.recovery.owner') != plan['owner']:
                result['cleanup_state'] = 'OWNERSHIP_CHANGED_NO_DELETION'
                result['state'] = 'PREPARATION_CLEANUP_UNCONFIRMED'
            else:
                try:
                    container.remove(force=True, v=True)
                    result['cleanup_state'] = 'OWNED_BUILDER_REMOVED'
                except BaseException as exc:
                    result.update(state='PREPARATION_CLEANUP_UNCONFIRMED', cleanup_state='REMOVAL_UNCONFIRMED_NO_RETRY',
                                  cleanup_exception_type=type(exc).__name__)
            result['created_container_id'] = container.id
        write_new(destination/'result.json', encode(result))
    return result
