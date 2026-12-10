"""Rebuild the staged training pool's environments without running any task/model."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inside(root, relative):
    relative = PurePosixPath(relative)
    if relative.is_absolute() or '..' in relative.parts or '\\' in str(relative):
        raise ValueError('Portable input path escapes its root')
    result = Path(root).joinpath(*relative.parts).resolve()
    if not result.is_relative_to(Path(root).resolve()):
        raise ValueError('Portable input symlink escapes its root')
    return result


def inspect_pool(data):
    """Verify metadata admission and all staged bytes before creating environments."""
    from heldout_exclusions import is_heldout
    data = Path(data).resolve()
    manifest = json.loads((data / 'manifest.json').read_text())
    metadata = json.loads((data / 'base-metadata/manifest.json').read_text())
    if metadata['source_manifest_sha256'] != manifest['source_manifest_sha256']:
        raise ValueError('Package metadata belongs to a different source pool')
    rows = manifest['roster']
    ids = [r['instance_id'] for r in rows]
    if (not ids or len(set(ids)) != len(ids) or len(ids) != manifest['qualified_tasks']
            or set(ids) != set(metadata['bindings']) or len(ids) != metadata['tasks']):
        raise ValueError('Pool and package metadata denominators differ')
    if any(not re.fullmatch(r'[A-Za-z0-9_.-]+', iid) or iid in ('.', '..') for iid in ids):
        raise ValueError('Unsafe task ID')
    # The shipped code root carries reservation metadata in the same layout as the workspace.
    metadata_files = sorted(p for p in (data / 'workspace-metadata').rglob('*') if p.is_file())
    if not metadata_files:
        raise ValueError('Reservation metadata is missing')
    for path in metadata_files:
        relative = path.relative_to(data / 'workspace-metadata').as_posix()
        expected = manifest['exclusion_inputs'][relative]
        if sha(path) != expected or sha(inside(ROOT, relative)) != expected:
            raise ValueError('Reservation metadata differs from the admitted pool')
    if any(r['status'] != 'kept' or is_heldout(r) for r in rows):
        raise ValueError('Unqualified or reserved task')
    for name, recipe in manifest['environments'].items():
        inside(data / 'environments', name)
        lock = inside(data, recipe['requirements_lock'])
        if sha(lock) != recipe['sha256']:
            raise ValueError('Environment lock changed: ' + name)
        # Local URLs, includes and editable installs are not portable pinned requirements.
        if any(line.strip() and not re.fullmatch(r'[A-Za-z0-9_.-]+==[^\s;]+', line.strip())
               for line in lock.read_text().splitlines()):
            raise ValueError('Environment lock contains an unpinned or nonportable entry')
    for row in rows:
        iid = row['instance_id']
        if row['environment_recipe'] not in manifest['environments']:
            raise ValueError('Task has no pinned environment recipe')
        for path, expected in ((row['tasks_path'], row['tasks_sha256']),
                               (row['snapshot_path'], row['snapshot_sha256'])):
            if sha(inside(data, path)) != expected:
                raise ValueError('Staged task or snapshot changed: ' + iid)
        binding = metadata['bindings'][iid]
        receipt = data / 'base-metadata' / iid / 'metadata-ready.json'
        if sha(receipt) != binding['receipt_sha256'] or sha(receipt) != row['metadata_receipt_sha256']:
            raise ValueError('Staged package receipt changed: ' + iid)
        original = json.loads(receipt.read_text())
        if (original['instance_id'] != iid or original['snapshot_sha256'] != row['snapshot_sha256']
                or set(original['copied_metadata_files']) != set(binding['files'])):
            raise ValueError('Package metadata identity or inventory changed: ' + iid)
        for name, expected in binding['files'].items():
            parts = PurePosixPath(name).parts
            if len(parts) < 2 or not parts[0].endswith('.dist-info'):
                raise ValueError('Package inventory includes nonmetadata code')
            if sha(inside(receipt.parent, name)) != expected:
                raise ValueError('Staged package metadata changed: ' + iid)
    return manifest, metadata


def prepare(data, work, base_python, uv, shim_directory, bench_module):
    data, work, shim_directory = Path(data).resolve(), Path(work).resolve(), Path(shim_directory).resolve()
    manifest, metadata = inspect_pool(data)
    spec = importlib.util.spec_from_file_location('portable_bench_environment', bench_module)
    bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
    if bench.SHIM_LOADER != 'pth-v2':
        raise ValueError('Remote environments require the child-venv src-layout fix')
    version = subprocess.check_output([str(base_python), '-c', 'import sys;print("%s.%s"%sys.version_info[:2])'], text=True).strip()
    if version != '3.12':
        raise ValueError('The qualified pool requires Python 3.12')
    base_sites = bench.site_packages(base_python)
    work.mkdir(parents=True, exist_ok=False)
    routes, parents = {}, {}

    def create(target, sites):
        subprocess.run([str(uv), 'venv', '--python', str(base_python), str(target)], check=True, timeout=120)
        site = target / 'lib/python3.12/site-packages'
        (site / '_heldout_harness.pth').write_text('\n'.join(sites) + '\n')
        bench.install_shim(shim_directory, site)
        return site

    for name, recipe in manifest['environments'].items():
        target = inside(work / 'environments', name)
        target.parent.mkdir(parents=True, exist_ok=True)
        site = create(target, base_sites)
        lock = inside(data, recipe['requirements_lock'])
        with (target / 'install.log').open('x') as log:
            subprocess.run([str(uv), 'pip', 'sync', '--python', str(target / 'bin/python'), str(lock)],
                           check=True, stdout=log, stderr=subprocess.STDOUT, timeout=900)
        parents[name] = site
    for row in manifest['roster']:
        iid = row['instance_id']
        target = work / 'tasks' / iid
        target.parent.mkdir(parents=True, exist_ok=True)
        site = create(target, [str(parents[row['environment_recipe']]), *base_sites])
        for name, expected in metadata['bindings'][iid]['files'].items():
            source = inside(data / 'base-metadata' / iid, name)
            output = inside(site, name); output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, output)
            if sha(output) != expected:
                raise ValueError('Package metadata changed during environment preparation')
        routes[iid] = {'python': str(target / 'bin/python'), 'environment_root': str(target),
                       'tasks_path': str(inside(data, row['tasks_path'])), 'tasks_sha256': row['tasks_sha256'],
                       'snapshot_path': str(inside(data, row['snapshot_path'])),
                       'snapshots_dir': str(inside(data, row['snapshot_path']).parent),
                       'environment_recipe': row['environment_recipe']}
    result = {'state': 'ENVIRONMENTS_BUILT_CONTROLS_REQUIRED', 'routes': routes,
              'base_python': str(base_python), 'base_sites': base_sites,
              'pool_manifest_sha256': sha(data / 'manifest.json'),
              'shim_sha256': sha(shim_directory / 'workspace_sitecustomize.py'),
              'bench_module_sha256': sha(bench_module), 'model_calls': 0, 'remote_controls_passed': False}
    (work / 'routes.json').write_text(json.dumps(result, indent=2))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('data', 'work', 'base-python', 'uv', 'shim-directory', 'bench-module'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    result = prepare(args.data, args.work, args.base_python, args.uv, args.shim_directory, args.bench_module)
    print(json.dumps({'state': result['state'], 'tasks': len(result['routes']), 'model_calls': 0}))
    print('Rooms prepared; the examination is still required.')
