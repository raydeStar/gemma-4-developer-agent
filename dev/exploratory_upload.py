"""Package and upload ONE owner-approved exploratory submission. Never retries.

  python dev/exploratory_upload.py package submissions/<bundle> eval/packages/<name>
      -> writes submission.zip (agent.yaml at root, deterministic order) and package.json with hashes.
  python dev/exploratory_upload.py submit eval/packages/<name> --archive-sha256 <sha> --note "<why>"
      -> checks hash, parser safety, no pending submission, a free slot; records attempt, submits once,
         reconciles read-only, writes upload-receipt.json. An existing attempt file blocks any rerun.
  python dev/exploratory_upload.py submit eval/packages/<name> --archive-sha256 <sha> --note "<why>" --repeat
      -> owner-approved exact repeat of an archive already uploaded from this same folder (owner, 27 Oct). The same
         archive bytes and member hashes are re-checked against package.json; the attempt is numbered from this
         folder's confirmed receipts (upload-attempt-repeat<n>.json, upload-receipt-repeat<n>.json). Any unconfirmed
         earlier attempt blocks it. Without --repeat, a previously submitted archive is still refused.
Compile the bundle with dev/test_v5c_bundle.py (WSL harness venv) before submitting.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
COMPETITION = 'gemma-4-developer-agent'
TERMINAL = {'SubmissionStatus.COMPLETE', 'SubmissionStatus.ERROR', 'SubmissionStatus.CANCELLED'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package(bundle, out):
    bundle, out = Path(bundle).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    safety = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(bundle)])
    if safety.returncode:
        raise SystemExit('parser-unsafe bundle; refusing to package')
    files = sorted(p for p in bundle.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive = out / 'submission.zip'
    with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED) as zipped:
        for path in files:
            info = zipfile.ZipInfo(path.relative_to(bundle).as_posix(), date_time=(2026, 10, 14, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zipped.writestr(info, path.read_bytes())
    members = {p.relative_to(bundle).as_posix(): sha(p.read_bytes()) for p in files}
    meta = {'bundle': str(bundle.relative_to(ROOT)), 'archive_sha256': sha(archive.read_bytes()), 'members': members}
    (out / 'package.json').write_text(json.dumps(meta, indent=2))
    print(json.dumps({'archive_sha256': meta['archive_sha256'], 'files': len(members)}))


def fields(row):
    return {k: str(getattr(row, k, '')) for k in ('ref', 'status', 'public_score', 'error_description', 'description', 'date')}


def earlier_uploads(out):
    """Confirmed uploads of this folder's archive, oldest first. Refuses if any earlier attempt is unconfirmed."""
    done = []
    for attempt in sorted(out.glob('upload-attempt*.json')):
        receipt = out / attempt.name.replace('upload-attempt', 'upload-receipt')
        if not receipt.exists() or not json.loads(receipt.read_text()).get('accepted_upload_confirmed'):
            raise SystemExit(f'{attempt.name} has no confirmed receipt; reconcile read-only, never retry')
        done.append(json.loads(receipt.read_text()))
    return sorted(done, key=lambda r: r.get('at_utc', ''))


def submit(out, expected, note, api, repeat=False):
    out = Path(out).resolve()
    archive, meta = out / 'submission.zip', json.loads((out / 'package.json').read_text())
    if not repeat and ((out / 'upload-attempt.json').exists() or (out / 'upload-receipt.json').exists()):
        raise SystemExit('an attempt already exists; reconcile read-only, never retry')
    earlier = earlier_uploads(out) if repeat else []
    if repeat and not earlier:
        raise SystemExit('--repeat needs a confirmed earlier upload of this archive from this folder')
    suffix = f'-repeat{len(earlier)}' if repeat else ''
    attempt, receipt = out / f'upload-attempt{suffix}.json', out / f'upload-receipt{suffix}.json'
    if attempt.exists() or receipt.exists():
        raise SystemExit('an attempt already exists; reconcile read-only, never retry')
    digest = sha(archive.read_bytes())
    if digest != expected or digest != meta['archive_sha256']:
        raise SystemExit('archive hash differs from the approved one')
    if any(r.get('archive_sha256') != digest for r in earlier):
        raise SystemExit('an earlier receipt in this folder names a different archive')
    with zipfile.ZipFile(archive) as zipped:
        if zipped.testzip() is not None or {n: sha(zipped.read(n)) for n in zipped.namelist()} != meta['members']:
            raise SystemExit('archive members differ from package.json')
    api.authenticate()
    before = api.competition_submissions(COMPETITION) or []
    if any(str(r.status) not in TERMINAL for r in before):
        raise SystemExit('a pending submission blocks this upload')
    today = datetime.now(timezone.utc).date().isoformat()
    if any(str(getattr(r, 'date', '')).startswith(today) for r in before):
        raise SystemExit('a submission was already made today (UTC); one per day')
    if not repeat and any(digest in str(getattr(r, 'description', '')) for r in before):
        raise SystemExit('this archive was already submitted; an owner-approved exact repeat uses --repeat')
    label = Path(meta['bundle']).name
    if repeat:
        first = (earlier[0].get('upload_response') or {}).get('ref', '?')
        label += f' | exact repeat {len(earlier)} of {first}'
    message = f'exploratory {label} | {note} | archive {digest}'[:500]
    record = {'at_utc': datetime.now(timezone.utc).isoformat(), 'archive_sha256': digest, 'message': message,
              'remote_before': [fields(r) for r in before[:10]], 'maximum_upload_attempts': 1}
    if repeat:
        record.update(exact_repeat=len(earlier), members=meta['members'],
                      earlier_refs=[(r.get('upload_response') or {}).get('ref') for r in earlier])
    with attempt.open('x') as stream:
        json.dump(record, stream, indent=2)
    result = {'archive_sha256': digest, 'attempts': 1, 'automatic_retry': False}
    if repeat:
        result['exact_repeat'] = len(earlier)
    try:
        response = api.competition_submit(str(archive), message, COMPETITION, quiet=True)
        result['upload_response'] = {k: str(getattr(response, k, '')) for k in ('ref', 'message')}
    except Exception as error:  # uncertain upload: reconcile below, never retry
        result['exception'] = f'{type(error).__name__}: {error}'[:300]
    try:
        result['matches'] = [fields(r) for r in api.competition_submissions(COMPETITION) or []
                             if str(getattr(r, 'description', '')) == message]
    except Exception as error:
        result['reconciliation_exception'] = type(error).__name__
    result['accepted_upload_confirmed'] = len(result.get('matches', [])) == 1
    result['at_utc'] = datetime.now(timezone.utc).isoformat()
    with receipt.open('x') as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('package'); p.add_argument('bundle'); p.add_argument('out')
    s = sub.add_parser('submit'); s.add_argument('out'); s.add_argument('--archive-sha256', required=True)
    s.add_argument('--note', required=True)
    s.add_argument('--repeat', action='store_true', help='owner-approved exact repeat of an archive uploaded from this folder')
    args = parser.parse_args()
    if args.cmd == 'package':
        package(args.bundle, args.out)
    else:
        from kaggle.api.kaggle_api_extended import KaggleApi
        result = submit(args.out, args.archive_sha256, args.note, KaggleApi(), repeat=args.repeat)
        raise SystemExit(0 if result['accepted_upload_confirmed'] else 2)


if __name__ == '__main__':
    main()
