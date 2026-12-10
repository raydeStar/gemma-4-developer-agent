"""Recover a pinned evidence version, with pacing for Kaggle's download limit."""
import argparse
import contextlib
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('recovery', ROOT / 'eval/day-20261013/recover_colab_evidence.py')
RECOVERY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RECOVERY)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', type=int, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--label', required=True)
    args = parser.parse_args()
    assert args.version > 0
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    source = 'raydestar/gemma-colab-bench/' + str(args.version)
    rows = RECOVERY.list_all(api, source)
    dest = args.destination.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    inventory = dest / 'remote-inventory.json'
    recorded = {'source': source, 'files': rows}
    if inventory.exists():
        assert json.loads(inventory.read_text()) == recorded, 'Remote version inventory changed'
    else:
        inventory.write_text(json.dumps(recorded, indent=2))
    rows.sort(key=lambda r: (0 if r['name'] == 'structural-attempt.json' else
                            1 if r['name'].endswith(('summary.json', 'runtime-identity.json', 'error.txt')) else
                            2 if '/traces/' in r['name'] else 3, r['name']))
    completed = 0
    for row in rows:
        target = dest.joinpath(*RECOVERY.safe_path(row['name']).parts)
        if target.exists():
            assert target.stat().st_size == row['size'], 'Preserve incomplete file: ' + row['name']
        else:
            for attempt in range(3):
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        RECOVERY.download_one(api, source, row, dest)
                    break
                except Exception as error:
                    response = getattr(error, 'response', None)
                    if response is None or response.status_code != 429 or attempt == 2:
                        raise
                    print('Download rate limit; waiting 45 seconds. No compute attempt is being retried.', flush=True)
                    time.sleep(45)
            time.sleep(1.2)
        if row['name'] == 'structural-attempt.json':
            assert json.loads(target.read_text())['label'] == args.label
        completed += 1
        if completed % 25 == 0:
            print(f'Recovered {completed}/{len(rows)} files.', flush=True)
    manifest = {'at_utc': datetime.now(timezone.utc).isoformat(), 'source': source,
                'attempt_label': args.label, 'files': [dict(row, sha256=hashlib.sha256(
                    dest.joinpath(*RECOVERY.safe_path(row['name']).parts).read_bytes()).hexdigest()) for row in rows]}
    (dest / 'download-receipt.json').write_text(json.dumps(manifest, indent=2))
    print(f'Recovered and hashed {len(rows)} files; the ledger has arrived intact.', flush=True)


if __name__ == '__main__':
    main()
