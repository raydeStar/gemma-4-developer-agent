"""Assemble the 202-task training pool on Colab without a whole-archive download.

Kaggle 404s a whole-archive download of the 6.8 GB / >200-file LoRA input dataset. This module never asks for one:
  * every small pool file travels flat inside the launch dataset as pool__<path with -SLASH- for />;
  * every snapshot is fetched alone (`kaggle datasets download <slug> -f <path>`) from the already published
    private dataset that holds the identical bytes;
  * every byte is checked against pool-manifest.json (size and sha256) before the bench sees it.
A failed transfer is retried (data movement only, hash-verified); task runs are never retried here.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import zipfile

FLAT = 'pool__'
MANIFEST = 'pool-manifest.json'


def flat_name(relative):
    return FLAT + relative.replace('/', '-SLASH-')


def relative_path(text):
    path = PurePosixPath(text)
    if not text or path.is_absolute() or any(p in ('', '.', '..') for p in path.parts) or '\\' in text:
        raise ValueError(f'Unsafe pool path: {text!r}')
    return path


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def verify(path, meta):
    if not path.is_file() or path.stat().st_size != meta['size'] or sha256(path) != meta['sha256']:
        raise ValueError(f'Pool file missing or changed: {path}')


def kaggle_fetch(dataset, remote, destination):
    """One file from a Kaggle dataset; Kaggle keeps only the basename and may wrap large files in a .zip."""
    name = relative_path(remote).name
    scratch = destination.parent / f'.fetch-{destination.name}'
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    try:
        result = subprocess.run(['kaggle', 'datasets', 'download', dataset, '-f', remote, '-p', str(scratch), '-q'],
                                capture_output=True, text=True, timeout=1800)
        if result.returncode or '404 Client Error' in result.stdout + result.stderr:
            raise RuntimeError(f'kaggle download failed for {remote}: {result.stdout[-300:]} {result.stderr[-300:]}')
        got = scratch / name
        if not got.is_file() and (scratch / (name + '.zip')).is_file():
            with zipfile.ZipFile(scratch / (name + '.zip')) as archive:
                members = [m for m in archive.namelist() if PurePosixPath(m).name == name]
                if len(members) != 1:
                    raise RuntimeError(f'Unexpected zip wrapper for {remote}: {archive.namelist()[:5]}')
                with archive.open(members[0]) as source, got.open('wb') as output:
                    shutil.copyfileobj(source, output)
        if not got.is_file():
            raise RuntimeError(f'Download produced no {name}: {sorted(p.name for p in scratch.iterdir())}')
        os.replace(got, destination)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def assemble(launch_dir, target, fetch=kaggle_fetch, workers=1, attempts=6, log=print, pause=1.5, sleep=None):
    """Serial, paced fetches: Kaggle's metadata API returns 429 under parallel per-file downloads (10-16 control)."""
    import time
    sleep = sleep or time.sleep
    launch_dir, target = Path(launch_dir), Path(target)
    manifest = json.loads((launch_dir / flat_name(MANIFEST)).read_text())
    files, remote = manifest['files'], manifest['remote_snapshots']
    if not set(remote) <= set(files) or MANIFEST in files:
        raise ValueError('Pool manifest is inconsistent')
    target.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(launch_dir / flat_name(MANIFEST), target / MANIFEST)
    for relative, meta in sorted(files.items()):
        if relative in remote:
            continue
        output = target.joinpath(*relative_path(relative).parts)
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(launch_dir / flat_name(relative), output)
        verify(output, meta)

    def one(relative):
        output = target.joinpath(*relative_path(relative).parts)
        output.parent.mkdir(parents=True, exist_ok=True)
        source = remote[relative]
        relative_path(source['path'])
        error = None
        for attempt in range(1, attempts + 1):
            try:
                fetch(source['dataset'], source['path'], output)
                verify(output, files[relative])
                sleep(pause)
                return attempt
            except Exception as exc:  # transfer only; the bytes are re-verified on the next attempt
                error = exc
                output.unlink(missing_ok=True)
                log(f'fetch {relative} attempt {attempt} failed: {exc}')
                if attempt < attempts:
                    sleep(min(300, 30 * 2 ** (attempt - 1)) if '429' in str(exc) else 5)
        raise RuntimeError(f'Could not fetch {relative} after {attempts} attempts') from error

    with ThreadPoolExecutor(max_workers=workers) as pool:
        tries = list(pool.map(one, sorted(remote)))
    present = {p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()}
    if present != set(files) | {MANIFEST}:
        raise ValueError(f'Assembled pool differs from its manifest: {sorted(present ^ (set(files) | {MANIFEST}))[:5]}')
    log(f"POOL_READY {manifest['tasks']} tasks, {len(files)} files, {manifest['snapshot_bytes']} snapshot bytes, "
        f'{sum(t > 1 for t in tries)} snapshots needed a second transfer')
    return manifest
