"""Read-only provenance checks. No model imports or inference."""
import datetime
import hashlib
import json
import pathlib


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as file:
        while chunk := file.read(8 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def main():
    d = pathlib.Path(__file__).resolve().parent
    root = d.parent
    proposal = json.loads((root / 'ctproxy-base-resolution-2026-10-06/exact-base-and-downloader-proposal.json').read_text())
    rows = []
    for package in proposal['Linux_base_route']['key_exact_packages']:
        for filename, key in [('METADATA', 'metadata_sha256'), ('RECORD', 'record_sha256')]:
            path = pathlib.Path(package['dist_info']) / filename
            expected = package[key]
            actual = digest(path)
            assert actual == expected, (str(path), actual, expected)
            rows.append({'file': str(path), 'sha256': actual, 'matches_saved_base': True})
    plan = json.loads((d / 'plan.json').read_text())
    historical = []
    for windows_path, expected in plan['prior_artifact_sha256'].items():
        linux_path = pathlib.Path('/mnt/c/' + windows_path.replace('\\', '/')[3:])
        actual = digest(linux_path)
        assert actual == expected, windows_path
        historical.append({'file': str(linux_path), 'sha256': actual, 'unchanged': True})
    result = {'label': 'CT-PROXY', 'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'base_metadata_checks': rows, 'prior_time_failure_denial_receipts': historical, 'base_check_scope': 'Saved METADATA and RECORD hashes; package source files not exhaustively hashed. No shared-base package installation performed.'}
    (d / 'retained-integrity.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({'base_metadata_records': len(rows), 'historical_records_unchanged': len(historical)}))


if __name__ == '__main__':
    main()
