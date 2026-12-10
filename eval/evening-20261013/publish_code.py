"""Publish one authorized private code version, then verify the downloaded archive."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile
from kaggle.api.kaggle_api_extended import KaggleApi


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    root = args.directory
    plan = json.loads((root / 'plan.json').read_text())
    preflight = json.loads((root / 'preflight.json').read_text())
    assert preflight['state'] == 'OFFLINE_PREFLIGHT_PASSED'
    assert preflight['plan_sha256'] == sha(root / 'plan.json')
    expected = {**plan['members'], 'launch.py': plan['launch_sha256']}
    for name, digest in expected.items():
        assert sha(root / 'dataset' / name) == digest
    api = KaggleApi(); api.authenticate()
    dataset = 'raydestar/gemma-day-20261013'
    matches = [d for d in api.dataset_list(mine=True, search='gemma-day-20261013') if d.ref == dataset]
    assert len(matches) == 1 and matches[0].is_private is True
    receipt = root / 'publish-receipt.json'
    if not args.verify_only:
        report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'ATTEMPT_STARTED',
                  'dataset': dataset, 'previous_version': matches[0].current_version_number,
                  'launch_sha256': plan['launch_sha256'], 'competition_submission': False}
        with receipt.open('x') as out: json.dump(report, out, indent=2)
        result = api.dataset_create_version(str(root / 'dataset'), 'Owner evening command: ' + plan.get('label', 'bounded exact-engine study'),
            quiet=True, convert_to_csv=False, delete_old_versions=False, dir_mode='skip')
        report.update(state='API_RETURNED', result=str(result))
        receipt.write_text(json.dumps(report, indent=2))
        print('Private code version submitted once; now verify its remote bytes.')
        return
    report = json.loads(receipt.read_text())
    version = matches[0].current_version_number
    assert version == report['previous_version'] + 1, 'Unexpected version sequence; reconcile before launch'
    dest = root / 'remote-check'
    dest.mkdir(exist_ok=True)
    api.dataset_download_files(dataset + '/' + str(version), path=str(dest), quiet=True, unzip=False)
    archives = list(dest.glob('*.zip')); assert len(archives) == 1
    with zipfile.ZipFile(archives[0]) as archive:
        for name, digest in expected.items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest, name
    verified = {'state': 'REMOTE_BYTES_VERIFIED', 'version': version, 'private': True,
                'checked_files': len(expected), 'archive_sha256': sha(archives[0]), 'launch_sha256': plan['launch_sha256']}
    with (root / 'remote-verified.json').open('x') as out: json.dump(verified, out, indent=2)
    print(json.dumps(verified))


if __name__ == '__main__':
    main()
