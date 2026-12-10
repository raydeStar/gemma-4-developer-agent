"""Recover one pinned private evidence version, preserving Kaggle's file paths.

Read-only remote operation; no model, upload, retry, or candidate edits.
Use the version printed by the completed attempt's evidence upload.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath


DATASET = 'raydestar/gemma-colab-bench'
LABEL = 'locate-guard-heldout-20261013-attempt2'


def safe_path(name):
    relative = PurePosixPath(name)
    if (not name or relative.is_absolute() or '..' in relative.parts
            or '\\' in name or ':' in name or str(relative) != name):
        raise ValueError('Unsafe or ambiguous dataset path: ' + name)
    return relative


def list_all(api, source):
    rows, tokens, token = [], set(), None
    while True:
        page = api.dataset_list_files(source, page_token=token, page_size=200)
        if page.error_message:
            raise RuntimeError(page.error_message)
        rows.extend({'name': f.name, 'size': f.total_bytes} for f in page.files)
        token = page.next_page_token
        if not token:
            break
        if token in tokens:
            raise ValueError('Dataset pagination repeated; evidence is incomplete')
        tokens.add(token)
    names = [row['name'] for row in rows]
    if not rows or len(names) != len(set(names)):
        raise ValueError('Empty or duplicate dataset file listing')
    for row in rows:
        safe_path(row['name'])
        if not isinstance(row['size'], int) or row['size'] < 0:
            raise ValueError('Invalid file length')
    return rows


def download_one(api, source, row, destination):
    target = destination.joinpath(*safe_path(row['name']).parts)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    api.dataset_download_file(source, row['name'], path=str(target.parent), quiet=True)
    if not target.is_file() or target.stat().st_size != row['size']:
        raise ValueError('Missing or incomplete download: ' + row['name'])
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', type=int, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--label', default=LABEL, help='Exact authorized attempt label to recover')
    args = parser.parse_args()
    if args.version <= 0:
        raise ValueError('A positive, observed version is required')
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    source = DATASET + '/' + str(args.version)
    rows = list_all(api, source)
    attempts = [row for row in rows if PurePosixPath(row['name']).name == 'day-20261013-attempt.json']
    if len(attempts) != 1:
        raise ValueError('Exactly one attempt receipt is required')
    args.destination.mkdir(parents=True, exist_ok=False)
    attempt = download_one(api, source, attempts[0], args.destination)
    if json.loads(attempt.read_text())['label'] != args.label:
        raise ValueError('Dataset is not the corrected attempt; preserve and stop')
    for row in rows:
        if row != attempts[0]:
            download_one(api, source, row, args.destination)
    manifest = {'at_utc': datetime.now(timezone.utc).isoformat(), 'source': source,
                'attempt_label': args.label, 'files': [dict(row, sha256=hashlib.sha256(
                    args.destination.joinpath(*safe_path(row['name']).parts).read_bytes()).hexdigest())
                    for row in rows]}
    with (args.destination / 'download-receipt.json').open('x', encoding='utf-8') as stream:
        json.dump(manifest, stream, indent=2)
        stream.write('\n')
    print(f"Recovered {len(rows)} files from version {args.version}; the ledger keeps its receipts.")


if __name__ == '__main__':
    main()
