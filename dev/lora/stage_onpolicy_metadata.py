"""Copy qualified per-base distribution metadata; do not rebuild or run tasks."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def metadata_files(row, recipe):
    parent = Path(recipe['local_parent']).resolve()
    iid = row['instance_id']
    if not iid or Path(iid).name != iid or iid in ('.', '..') or '\\' in iid:
        raise ValueError('Unsafe task metadata ID')
    task_env = parent.parent / iid
    receipt_path = task_env / 'metadata-ready.json'
    receipt_bytes = receipt_path.read_bytes()
    if hashlib.sha256(receipt_bytes).hexdigest() != row['metadata_receipt_sha256']:
        raise ValueError('Qualified metadata receipt changed: ' + iid)
    receipt = json.loads(receipt_bytes)
    if (receipt['instance_id'] != iid or Path(receipt['parent']).resolve() != parent
            or receipt['snapshot_sha256'] != row['snapshot_sha256']):
        raise ValueError('Metadata receipt identity mismatch: ' + iid)
    site = (task_env / 'lib/python3.12/site-packages').resolve()
    names = receipt['copied_metadata_files']
    if not names or len(names) != len(set(names)):
        raise ValueError('Empty or duplicate metadata inventory')
    result = {}
    for name in names:
        relative = PurePosixPath(name)
        if (relative.is_absolute() or '..' in relative.parts or '\\' in name
                or len(relative.parts) < 2 or not relative.parts[0].endswith('.dist-info')):
            raise ValueError('Not a distribution metadata file: ' + name)
        source = site.joinpath(*relative.parts)
        if not source.resolve().is_relative_to(site):
            raise ValueError('Metadata source escapes task environment')
        result[name] = source.read_bytes()
    return receipt_bytes, result


def stage(manifest_path, destination):
    manifest_path, destination = Path(manifest_path), Path(destination)
    source = json.loads(manifest_path.read_text())
    portable = json.loads((destination / 'manifest.json').read_text())
    if portable['source_manifest_sha256'] != sha(manifest_path):
        raise ValueError('Portable pool does not match source manifest')
    source_rows = {r['instance_id']: r for r in source['roster']}
    portable_rows = {r['instance_id']: r for r in portable['roster']}
    if (source_rows.keys() != portable_rows.keys() or len(source_rows) != len(source['roster'])
            or len(portable_rows) != len(portable['roster'])):
        raise ValueError('Portable pool roster differs')
    prepared = {}
    for iid, row in source_rows.items():
        if any(row[k] != portable_rows[iid][k]
               for k in ('snapshot_sha256', 'environment_recipe', 'metadata_receipt_sha256')):
            raise ValueError('Portable task binding differs: ' + iid)
        prepared[iid] = metadata_files(row, source['environment_recipes'][row['environment_recipe']])
    target = destination / 'base-metadata'
    target.mkdir(exist_ok=False)  # The butler carries luggage; he does not replace it silently.
    bindings = {}
    for iid, (receipt, files) in prepared.items():
        task_target = target / iid
        task_target.mkdir()
        (task_target / 'metadata-ready.json').write_bytes(receipt)
        hashes = {}
        for name, body in files.items():
            path = task_target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            expected = hashlib.sha256(body).hexdigest()
            if sha(path) != expected:
                raise ValueError('Metadata changed while staging: ' + iid)
            hashes[name] = expected
        bindings[iid] = {'receipt_sha256': hashlib.sha256(receipt).hexdigest(), 'files': hashes}
    report = {'state': 'METADATA_STAGED_REMOTE_CONTROLS_REQUIRED', 'tasks': len(bindings),
              'files': sum(len(r['files']) for r in bindings.values()), 'bindings': bindings,
              'source_manifest_sha256': sha(manifest_path), 'model_calls': 0,
              'limitation': 'Current local metadata copied from receipt-listed files; remote controls remain required.'}
    (target / 'manifest.json').write_text(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = stage(args.manifest, args.out)
    print(json.dumps({k: result[k] for k in ('state', 'tasks', 'files', 'model_calls')}))
    print('The luggage is packed; no learner has left the station.')
