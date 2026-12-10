"""Stage the private offline wheel dataset for the internet-off Kaggle 4xL4 kernels. Uploads nothing.

Run under WSL (Ubuntu 22.04, glibc 2.35, the Kaggle image's base) with a CPython 3.12 interpreter:

    python3.12 eval/offline-wheels-20261016/stage_offline_wheels.py [--out DIR]

Writes DIR (default eval/offline-wheels-20261016/dataset/), flat:
  *.whl                    every pinned package of every per-repo requirements.lock the two kernels sync
                           (held-out: marshmallow, pvlib, pydicom, sqlfluff; RFT pool: 21 envs), plus uv and py-spy
                           (the image lacks both; the competition wheelhouse lacks both)
  offline_runtime.py       the kernels' shared offline install (replaces setup_install.py's network steps)
  cpython-3.12.13-x86_64-linux-gnu.tar.gz.bin
                           python-build-standalone 3.12.13 (uv's managed build, top dir python/); '.bin' so Kaggle
                           does not auto-extract it. Root interpreter of the harness venv, task envs and sandboxes.
  harness-closure.json     distribution names of Colab's /content/py312 (its pip freeze): the harness farm allowlist
  wheels-manifest.json     name, size, sha256, origin (binary download or built here from an sdist), lock sources
  dataset-metadata.json    private
Binary wheels only (`--only-binary=:all:`) for the Linux x86_64 / cp312 host this runs on. A requirement without
any wheel is downloaded as an sdist and built here with `pip wheel --no-deps`; those are listed in the manifest.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SLUG = 'raydestar/gemma-offline-wheels-20261016'
TOOLS = ['uv==0.12.7', 'py-spy==0.4.1', 'pytest-timeout==2.4.0']  # last one: Colab's py312 had it, the image lacks it
STANDALONE_VERSION = '3.12.13'
STANDALONE_NAME = 'cpython-3.12.13-x86_64-linux-gnu.tar.gz.bin'
# Colab /content/py312 freeze from setup_install.py (same file the v5l full54 and RFT launches use).
COLAB_FREEZE = 'eval/dev-loop/20261014-morning/sanity12-return-v20/working/pip_freeze.txt'
CLOSURE_DROP = {'pip'}  # the venv seed; the farm needs none
HELDOUT_ENVS = ['marshmallow', 'pvlib', 'pydicom', 'sqlfluff']  # the published gemma-heldout env/ (full54 prefixes)


def lock_sources():
    sources = {f'heldout/{name}': ROOT / 'eval/heldout/env' / name / 'requirements.lock' for name in HELDOUT_ENVS}
    for path in sorted((ROOT / 'eval/lora-rft-20261016/dataset-v2').glob('pool__env-SLASH-*-SLASH-requirements.lock')):
        sources['pool/' + path.name.split('-SLASH-')[1]] = path
    return sources


def requirements(path):
    """bench_heldout.prepare_environments drops `swegemma @ ...` lines and syncs the rest; mirror that."""
    lines = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#') or line.startswith('swegemma @ '):
            continue
        if not re.fullmatch(r'[A-Za-z0-9_.\-\[\],]+==[A-Za-z0-9_.!+\-]+', line):
            raise ValueError(f'{path}: not a plain pin: {line!r}')
        lines.append(line)
    return lines


def colab_closure():
    path = ROOT / COLAB_FREEZE
    pins = {}
    for line in path.read_text().splitlines():
        m = re.match(r'([A-Za-z0-9_.\-]+)\s*(?:==|@)\s*(\S+)', line.strip())
        if m:
            pins[re.sub(r'[-_.]+', '-', m.group(1)).lower()] = m.group(2)
    names = sorted(n for n in pins if n not in CLOSURE_DROP)
    return {'source': COLAB_FREEZE, 'source_sha256': sha(path), 'names': names,
            'colab_versions': {n: pins[n] for n in names}}


def standalone_archive(out):
    """tar.gz of uv's managed CPython (python-build-standalone install_only layout, top directory python/)."""
    import tarfile
    found = subprocess.run(['uv', 'python', 'find', STANDALONE_VERSION], capture_output=True, text=True)
    if found.returncode:
        subprocess.run(['uv', 'python', 'install', STANDALONE_VERSION], check=True)
        found = subprocess.run(['uv', 'python', 'find', STANDALONE_VERSION], capture_output=True, text=True, check=True)
    home = Path(found.stdout.strip()).resolve().parent.parent
    version = subprocess.check_output([str(home / 'bin/python3.12'), '-c', 'import sys;print(sys.version.split()[0])'],
                                      text=True).strip()
    assert version == STANDALONE_VERSION, version
    target = out / STANDALONE_NAME
    with tarfile.open(target, 'w:gz') as tar:
        tar.add(home, arcname='python', filter=lambda info: None if '__pycache__' in info.name else info)
    return {'name': STANDALONE_NAME, 'version': version, 'source': str(home), 'size': target.stat().st_size,
            'sha256': sha(target)}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pip(*args):
    return subprocess.run([sys.executable, '-m', 'pip', *args], capture_output=True, text=True)


def stage(out):
    assert sys.version_info[:2] == (3, 12) and platform.machine() == 'x86_64' and sys.platform == 'linux', \
        'Run with CPython 3.12 on Linux x86_64 (the Kaggle image is 3.12.13, glibc 2.35)'
    out = Path(out)
    if out.exists():
        raise FileExistsError(f'{out} exists; stage into a fresh directory')
    out.mkdir(parents=True)
    sources = lock_sources()
    pins = {}
    for name, path in sources.items():
        for req in requirements(path):
            pins.setdefault(req.lower(), []).append(name)
    for req in TOOLS:
        pins.setdefault(req, []).append('tools')
    built, failures = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for req in sorted(pins):
            r = pip('download', '-q', '--no-deps', '--only-binary=:all:', '-d', str(out), req)
            if r.returncode == 0:
                continue
            sdist_dir, wheel_dir = Path(tmp) / 'sdist', Path(tmp) / 'built'
            shutil.rmtree(sdist_dir, ignore_errors=True)
            r2 = pip('download', '-q', '--no-deps', '--no-binary=:all:', '-d', str(sdist_dir), req)
            r3 = pip('wheel', '-q', '--no-deps', '-w', str(wheel_dir), *map(str, sdist_dir.iterdir())) \
                if r2.returncode == 0 else r2
            if r3.returncode:
                failures[req] = (r.stderr[-400:], r3.stderr[-400:])
                continue
            for wheel in wheel_dir.glob('*.whl'):
                shutil.move(str(wheel), out / wheel.name)
                built[wheel.name] = req
    if failures:
        raise RuntimeError(f'No wheel and no buildable sdist: {json.dumps(failures, indent=1)}')
    wheels = sorted(out.glob('*.whl'))
    assert not [w for w in wheels if '+' in w.name], 'Kaggle strips "+" from uploaded file names'
    assert not list(out.glob('*.tar.gz')) and not list(out.glob('*.zip'))
    shutil.copyfile(HERE / 'offline_runtime.py', out / 'offline_runtime.py')
    standalone = standalone_archive(out)
    closure = colab_closure()
    (out / 'harness-closure.json').write_text(json.dumps(closure, indent=2) + chr(10))
    manifest = {
        'purpose': 'Offline wheels for the internet-off Kaggle 4xL4 kernels (held-out bench, LoRA RFT generation).',
        'built_with': {'python': sys.version.split()[0], 'platform': platform.platform(), 'pip': pip('--version').stdout.strip()},
        'lock_sources': {name: {'path': str(path.relative_to(ROOT)).replace('\\', '/'), 'sha256': sha(path)}
                         for name, path in sources.items()},
        'pins': {req: sorted(set(users)) for req, users in sorted(pins.items())},
        'built_from_sdist': built,
        'files': {w.name: {'size': w.stat().st_size, 'sha256': sha(w)} for w in wheels},
        'offline_runtime_sha256': sha(out / 'offline_runtime.py'),
        'standalone': standalone,
        'harness_closure_sha256': sha(out / 'harness-closure.json'),
    }
    (out / 'wheels-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (out / 'dataset-metadata.json').write_text(json.dumps({'title': 'Gemma offline wheels 20261016', 'id': SLUG,
        'isPrivate': True, 'licenses': [{'name': 'other'}]}, indent=2) + '\n')
    return {'wheels': len(wheels), 'bytes': sum(w.stat().st_size for w in wheels), 'built_from_sdist': built,
            'standalone_bytes': standalone['size'], 'closure_names': len(closure['names'])}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=HERE / 'dataset')
    print(json.dumps(stage(parser.parse_args().out), indent=1))
    print('Staged, not sent.')
