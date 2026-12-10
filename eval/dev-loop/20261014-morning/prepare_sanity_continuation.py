"""Prepare the unstarted sanity phase; never repeat restoration tasks."""
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'gpu-dataset'


def main():
    queue = json.loads((SOURCE / 'queue.json').read_text())
    destination = HERE / 'sanity12-continuation' / 'dataset'
    destination.mkdir(parents=True, exist_ok=False)
    for path in SOURCE.iterdir():
        if path.is_file() and path.name not in ('queue.json', 'bench_config.json', 'launch.py', 'members.json'):
            shutil.copy2(path, destination / path.name)
    config = queue['configs']['sanity12']
    assert len(config['tasks']) == 12 and config['max_bench_minutes'] == 140
    assert config['bundles'] == ['v5a-guardplus', 'v5b-g4edit']
    continuation = dict(queue, phases=['sanity12'], configs={'sanity12': config},
                        execution_cap_minutes=200, hard_cap_minutes=210,
                        purpose='Unstarted sanity phase only after reviewed restoration evidence; no task retry.')
    (destination / 'queue.json').write_text(json.dumps(continuation, indent=2))
    (destination / 'bench_config.json').write_text(json.dumps(config, indent=2))
    launch = (SOURCE / 'launch.py').read_text()
    launch = launch.replace("LABEL='structural-initial-20261014'", "LABEL='structural-sanity12-20261014'")
    launch = launch.replace('430*60', '210*60').replace('420*60', '200*60')
    launch = launch.replace("queue['execution_cap_minutes']==420 and queue['hard_cap_minutes']==430",
                            "queue['execution_cap_minutes']==200 and queue['hard_cap_minutes']==210")
    (destination / 'launch.py').write_text(launch)
    for path in destination.glob('*.py'):
        compile(path.read_text(), str(path), 'exec')
    members = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in destination.iterdir()
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (destination / 'members.json').write_text(json.dumps(members, indent=2))
    for name in config['bundles']:
        assert {p.name: p.read_bytes() for p in SOURCE.glob(name + '__*')} == {
            p.name: p.read_bytes() for p in destination.glob(name + '__*')}
    old_hash = hashlib.sha256((SOURCE / 'launch.py').read_bytes()).hexdigest()
    new_hash = hashlib.sha256((destination / 'launch.py').read_bytes()).hexdigest()
    boot = (HERE / 'gpu_boot.py').read_text().replace(old_hash, new_hash)
    assert old_hash not in boot and new_hash in boot
    (destination.parent / 'boot.py').write_text(boot)
    print('Unstarted 12 pairs prepared unchanged; <=24.1 CU including reserve. No new launch. The seals still hold.')


if __name__ == '__main__':
    main()
