# Kaggle download helper, copied unchanged in behaviour from the bench's setup_download.py (dataset-v2): whole-archive
# download, falling back to hash-free but size-checked single-file downloads when the archive 404s (the official
# wheelhouse did, 2026-10-10). Exec'd by launch.py; defines unzip_all and kdl.
import csv
import io
import subprocess
import zipfile
from pathlib import PurePosixPath


def unzip_all(dest):
    for z in list(dest.glob('*.zip')):
        zipfile.ZipFile(z).extractall(dest)
        z.unlink()


def kdl(args, dest):
    dest.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(['kaggle', *args, '-p', str(dest)], capture_output=True, text=True)
    ok = r.returncode == 0 and '404 Client Error' not in r.stdout + r.stderr
    if not ok and args[:2] == ['datasets', 'download']:
        slug = args[2]
        listing = subprocess.run(['kaggle', 'datasets', 'files', slug, '--csv', '--page-size', '200'],
                                 capture_output=True, text=True)
        assert listing.returncode == 0, listing.stderr[-500:]
        assert 'Next Page' not in listing.stdout, 'Dataset listing is incomplete; do not download a partial tree'
        rows = list(csv.DictReader(io.StringIO(listing.stdout)))
        assert rows and len(rows) < 200, 'Dataset listing may be incomplete'
        names = [row['name'] for row in rows]
        assert len(names) == len(set(names)), 'Duplicate dataset paths'
        for row in rows:
            name = row['name']
            relative = PurePosixPath(name)
            assert name and not relative.is_absolute() and '..' not in relative.parts and chr(92) not in name, name
            target = dest.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            rf = subprocess.run(['kaggle', 'datasets', 'download', slug, '-f', name, '-p', str(target.parent), '-q'],
                                capture_output=True, text=True)
            assert rf.returncode == 0 and '404 Client Error' not in rf.stdout + rf.stderr, (name, rf.stdout[-300:],
                                                                                          rf.stderr[-300:])
            assert target.is_file() and target.stat().st_size == int(row['size']), ('Missing or incomplete', name)
        ok = bool(names)
    unzip_all(dest)
    print(' '.join(args[:5]), '->', dest, 'ok' if ok else 'FAILED', r.stderr[-300:], flush=True)
    assert ok, r.stdout[-800:]
    return dest
