"""Read one observed private evidence version as a single archive; no inference retry."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from recover_colab_evidence import list_all, safe_path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', type=int, required=True, help='Version visibly returned by this attempt upload')
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    assert args.version > 0
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi(); api.authenticate()
    source = 'raydestar/gemma-colab-bench/' + str(args.version)
    rows = list_all(api, source)
    expected = {row['name']: row['size'] for row in rows}
    attempts = [name for name in expected if PurePosixPath(name).name == 'day-d-attempt.json']
    assert len(attempts) == 1, 'Expected the D attempt receipt in the observed version'
    args.destination.mkdir(parents=True, exist_ok=False)
    archive_dir = args.destination / 'archive'; archive_dir.mkdir()
    api.dataset_download_files(source, path=str(archive_dir), quiet=True, unzip=False)
    archives = list(archive_dir.glob('*.zip'))
    assert len(archives) == 1
    evidence = args.destination / 'evidence'; evidence.mkdir()
    with zipfile.ZipFile(archives[0]) as archive:
        files = [entry for entry in archive.infolist() if not entry.is_dir()]
        assert len({entry.filename for entry in files}) == len(files)
        assert {entry.filename: entry.file_size for entry in files} == expected, 'Archive differs from pinned remote listing'
        attempt = json.loads(archive.read(attempts[0]))
        assert attempt['label'] == 'editguard-12b-heldout-20261013', 'Wrong attempt; preserve archive and stop'
        for entry in files:
            destination = evidence.joinpath(*safe_path(entry.filename).parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open('xb') as out:
                out.write(archive.read(entry))
    manifest = {'at_utc': datetime.now(timezone.utc).isoformat(), 'source': source,
                'attempt_label': attempt['label'], 'read_only_recovery': True, 'model_calls': 0,
                'archive': {'path': str(archives[0]), 'sha256': sha(archives[0]), 'bytes': archives[0].stat().st_size},
                'files': [dict(row, sha256=sha(evidence.joinpath(*safe_path(row['name']).parts))) for row in rows]}
    with (args.destination / 'download-receipt.json').open('x') as out:
        json.dump(manifest, out, indent=2)
    print(json.dumps({'recovered_files': len(rows), 'version': args.version, 'evidence': str(evidence),
                      'archive_sha256': manifest['archive']['sha256']}))


if __name__ == '__main__':
    main()
