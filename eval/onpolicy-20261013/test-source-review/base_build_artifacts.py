"""Generate only ignored version metadata from an unmodified base checkout, offline."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
WORK = Path('/home/raydestar/gemma4-onpolicy-public-20261013')
VERSION_MODULES = {'pytest': '_pytest/_version.py', 'asdf': 'asdf/_version.py', 'zarr-python': 'zarr/_version.py'}


def generated_members(repository, names):
    """Only the declared version module can leave the build wheel."""
    expected = VERSION_MODULES[repository]
    matches = [name for name in names if name == expected]
    if len(matches) != 1:
        raise RuntimeError(f'Expected one generated version module for {repository}, found {matches}')
    return matches


def prepare(meta, source):
    name = meta['instance_id'].rsplit('_', 1)[0]
    if name not in VERSION_MODULES:
        return []
    python = WORK / 'envs' / name / 'bin/python'
    receipt = HERE / 'snapshots' / (meta['instance_id'] + '.base-build.json')
    log_path = receipt.with_suffix('.log')
    assert not receipt.exists() and not log_path.exists(), 'An earlier build attempt is preserved; do not retry it.'
    tracked = set(subprocess.check_output(['git', 'ls-files'], cwd=source, text=True).splitlines())
    with tempfile.TemporaryDirectory(prefix='base-wheel-', dir=WORK) as wheel_dir:
        command = ['unshare', '-Urn', 'env', 'PIP_NO_INDEX=1', str(python), '-m', 'build',
                   '--wheel', '--no-isolation', '--outdir', wheel_dir]
        with log_path.open('x') as stream:
            subprocess.run(command, cwd=source, stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=120)
        subprocess.run(['git', 'diff', '--exit-code', 'HEAD'], cwd=source, check=True, capture_output=True)
        wheels = list(Path(wheel_dir).glob('*.whl'))
        assert len(wheels) == 1
        added = []
        with zipfile.ZipFile(wheels[0]) as archive:
            for entry in generated_members(name, archive.namelist()):
                options = [source / entry, source / 'src' / entry]
                paths = [path for path in options if path.parent.is_dir()]
                assert len(paths) == 1
                dest = paths[0]
                assert dest.resolve().is_relative_to(source.resolve()) and not dest.is_symlink()
                relative = dest.relative_to(source).as_posix()
                assert relative not in tracked
                subprocess.run(['git', 'check-ignore', '-q', relative], cwd=source, check=True)
                data = archive.read(entry)
                if dest.exists():
                    assert dest.read_bytes() == data
                else:
                    dest.write_bytes(data)
                added.append({'path': relative, 'sha256': hashlib.sha256(data).hexdigest()})
        with receipt.open('x') as stream:
            json.dump({'instance_id': meta['instance_id'], 'base_commit': meta['base_commit'],
                       'source': 'Offline build of untouched base commit; no gold or test patch applied.',
                       'wheel_sha256': hashlib.sha256(wheels[0].read_bytes()).hexdigest(),
                       'generated_ignored_files': added, 'command': command}, stream, indent=2)
            stream.write('\n')
    meta['base_build_receipt'] = str(receipt.relative_to(HERE))
    meta['base_build_receipt_sha256'] = hashlib.sha256(receipt.read_bytes()).hexdigest()
    return [item['path'] for item in added]
