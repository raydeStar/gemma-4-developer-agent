"""One CPU-only metadata inspection of the already-created synthetic toy image."""
from datetime import datetime, timezone
import json
from pathlib import Path
import signal

import docker

from recovery_container_capsule import encode, file_binding, write_new
from recovery_initial_image import create_options, require_isolation
import recovery_live_probe as probe

DESTINATION = probe.BASE/'live-cpu-probe-v2-diagnostic-20261013'
IMAGE = 'sha256:bdb8ced2c86adc744c7664e4c1ca313fb2aada73f72e9b522a69a25afd50e017'
OWNER = 'synthetic-cpu-probe-mount-diagnostic-20261013'


def main():
    DESTINATION.mkdir(exist_ok=False)
    write_new(DESTINATION/'recovery_container_capsule-before.py',
              (probe.ROOT/'dev/lora/recovery_container_capsule.py').read_bytes())
    write_new(DESTINATION/'start.json', encode({'at_utc': datetime.now(timezone.utc).isoformat(),
        'image': IMAGE, 'owner': OWNER, 'cpu_cores': 1, 'memory_bytes': 4*probe.GIB,
        'deadline_seconds': 60, 'model_calls': 0, 'network': 'none', 'gpu_devices': 0,
        'authorization': 'Owner standing approval for CPU work; synthetic metadata only.'}))
    container = None
    result = {'state': 'DIAGNOSTIC_STARTED', 'removed': False, 'real_tasks_consumed': 0}
    def deadline(signum, frame):
        raise TimeoutError('Synthetic metadata deadline')
    previous = signal.signal(signal.SIGALRM, deadline)
    signal.alarm(60)
    try:
        with probe.unix_connections_only():
            client = docker.DockerClient(base_url='unix:///var/run/docker.sock', timeout=20)
            try:
                image = client.images.get(IMAGE)
                if (image.attrs['Config']['WorkingDir'] != probe.TOY_ROOT
                        or image.attrs['Config']['Labels']['gemma.recovery.task'] != probe.TASK):
                    raise ValueError('Only the retained synthetic image may be inspected')
                plan = {'root': probe.TOY_ROOT, 'task_id': probe.TASK}
                container = client.containers.create(IMAGE, **create_options(plan, OWNER))
                result['container_id'] = container.id
                require_isolation(container, plan, OWNER)
                container.start()
                container.reload()
                write_new(DESTINATION/'container-config.json', encode(container.attrs['Config']))
                write_new(DESTINATION/'mounts-inspect.json', encode(container.attrs['Mounts']))
                for name, command in (
                        ('mountinfo', ['cat', '/proc/self/mountinfo']),
                        ('init-paths', ['python', '-B', '-I', '-S', '-c',
                         'import pathlib,json; print(json.dumps({p:str(pathlib.Path(p).resolve()) for p in ("/dev/init","/sbin/docker-init")}))'])):
                    value = container.exec_run(command, demux=True, workdir=probe.TOY_ROOT)
                    write_new(DESTINATION/(name+'-stdout.bin'), value.output[0] or b'')
                    write_new(DESTINATION/(name+'-stderr.bin'), value.output[1] or b'')
                    if value.exit_code != 0:
                        raise ValueError('Synthetic metadata command failed: '+name)
                write_new(DESTINATION/'processes.json', encode(container.top(ps_args='-eo pid,ppid,comm,args')))
                result['state'] = 'SYNTHETIC_RUNTIME_METADATA_OBSERVED'
            finally:
                if container is not None:
                    container.reload()
                    if container.attrs['Config']['Labels'].get('gemma.recovery.owner') != OWNER:
                        raise ValueError('Ownership changed; no removal')
                    container.remove(force=True, v=True)
                    result['removed'] = True
                client.close()
    except BaseException as exc:
        result.update(state='DIAGNOSTIC_FAILED_NO_RETRY', exception_type=type(exc).__name__)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
        result['files'] = {path.name: file_binding(path) for path in DESTINATION.iterdir() if path.is_file()}
        write_new(DESTINATION/'result.json', encode(result))
    print(json.dumps(result))
    if result['state'] != 'SYNTHETIC_RUNTIME_METADATA_OBSERVED' or not result['removed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
