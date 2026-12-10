"""Owner-approved hosted upload queue (owner, 27 Oct: "submit in a queue ... even if we don't seem to have progress,
let's keep it going"). Never retries an upload; uploads go through dev/exploratory_upload.py.

  .venv-kaggle/Scripts/python.exe dev/upload_queue.py once    -> upload now if the slot is free, else say why not
  .venv-kaggle/Scripts/python.exe dev/upload_queue.py watch   -> poll every 15 min; exit after one upload (so the session
                                                                  can report it), on any refusal, or at the stop date
Queue file: eval/packages/upload-queue.json. Every archive in it carries the owner's approval naming it. Per free slot:
the first candidate not yet uploaded (its first hosted run), otherwise the leader as an exact repeat (--repeat). The
leader is resolved once from leader_rule (a submission ref: scored -> one archive, otherwise -> another). Hotswap = the
owner names a new leader or candidate and the queue file is edited. Ledger: eval/packages/upload-queue-ledger.jsonl.
Wall gate (28 Oct): a candidate's first hosted run needs wall_evidence in its queue entry, a paired-screen readout in
the repo and that screen's total duration ratio against v2 at most WALL_MAX_RATIO. Otherwise the candidate is held
(ledger event 'held', named in the upload detail) and the slot goes to the leader repeat, which the owner's standing
approval covers whenever no candidate is ready. Leader repeats are not gated: the owner names the leader, and the
current rule names only archives that already finished the wall. Owner exception (9 Nov): a candidate over the line
uploads if its queue entry carries owner_wall_exception, the owner's words naming that archive; the screen readout and
a valid ratio are still required.
Exit codes: 0 uploaded or waiting (once), 2 unconfirmed upload or refusal (reconcile before restarting), 3 stopped.
"""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'dev'))
import exploratory_upload as eu  # noqa: E402

QUEUE = ROOT / 'eval/packages/upload-queue.json'
LEDGER = ROOT / 'eval/packages/upload-queue-ledger.jsonl'
# Owner-approved wall-safe line (27 Oct, eval/dev-loop/20261030-friday/README.md): total duration <= 0.95 x v2.
# v2 finished the 12 h wall with ~1% margin; c32 (+6% time) and c32-lean (-2.1%, uploaded before its screen) did not.
WALL_MAX_RATIO = 0.95


def now():
    return datetime.now(timezone.utc)


def log(ledger, entry):
    with ledger.open('a') as stream:
        stream.write(json.dumps({'at_utc': now().isoformat(), **entry}) + '\n')


def resolve_leader(q, rows):
    if q.get('leader'):
        return q['leader']
    rule = q['leader_rule']
    row = next((r for r in rows if str(r.ref) == rule['ref']), None)
    if row is None or str(row.status) not in eu.TERMINAL:
        return None
    scored = (str(row.status) == 'SubmissionStatus.COMPLETE' and str(getattr(row, 'public_score', '')) not in ('', 'None')
              and not str(getattr(row, 'error_description', '') or ''))
    return rule['if_scored'] if scored else rule['otherwise']


def wall_problem(candidate, root=ROOT):
    """Why a candidate's first hosted run would risk the 12 h wall, or None. A timeout scores nothing and costs the
    day's slot (runs take 24-27 h with the queue), so the evidence has to exist before the upload, not after."""
    evidence = candidate.get('wall_evidence') or {}
    readout, ratio = evidence.get('readout'), evidence.get('duration_ratio_vs_v2')
    if not isinstance(readout, str) or not readout or not (root / readout).is_file():
        return 'no wall_evidence readout in the repo (paired screen against v2 first)'
    if isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or not math.isfinite(ratio) or ratio <= 0:
        return 'wall_evidence has no valid duration_ratio_vs_v2'
    if ratio > WALL_MAX_RATIO:
        # Owner exception (9 Nov): the owner may name one archive for a first hosted run knowing it is over the line.
        # The candidate's queue entry then quotes that decision; the readout and ratio above are still required.
        exception = candidate.get('owner_wall_exception')
        if isinstance(exception, str) and exception.strip():
            return None
        return f'duration {ratio} x v2 is over the {WALL_MAX_RATIO} wall line'
    return None


def step(api, queue=QUEUE, ledger=LEDGER, root=ROOT):
    """One decision: ('wait' | 'uploaded' | 'unconfirmed' | 'refused' | 'stopped', detail)."""
    q = json.loads(queue.read_text())
    if now() > datetime.fromisoformat(q['stop_uploads_after_utc']):
        return 'stopped', 'past stop_uploads_after_utc'
    try:
        api.authenticate()
        rows = api.competition_submissions(eu.COMPETITION) or []
    except Exception as error:  # read-only listing; poll again later
        return 'wait', f'listing failed: {type(error).__name__}'
    if any(str(r.status) not in eu.TERMINAL for r in rows):
        return 'wait', 'a submission is pending'
    if any(str(getattr(r, 'date', '')).startswith(now().date().isoformat()) for r in rows):
        return 'wait', "today's (UTC) slot is used"
    leader = resolve_leader(q, rows)
    if leader and not q.get('leader'):
        q['leader'] = leader
        queue.write_text(json.dumps(q, indent=2))
        log(ledger, {'event': 'leader_resolved', 'leader': leader, 'rule': q['leader_rule']})
    pick = next((c for c in q.get('candidates', []) if not c.get('uploaded_ref')), None)
    problem = wall_problem(pick, root) if pick else None
    held = pick['archive'] if problem else None
    if held:  # not ready: no timeout bet on the shared slot, and the leader repeat keeps the day
        pick = None
    name = pick['archive'] if pick else leader
    if name is None:
        return 'wait', 'leader not resolved yet'
    a = q['archives'].get(name) or {}
    if not a.get('approved'):
        log(ledger, {'event': 'refused', 'archive': name, 'reason': 'no owner approval in the queue'})
        return 'refused', f'{name}: no owner approval in the queue'
    if held:
        log(ledger, {'event': 'held', 'archive': held, 'reason': f'wall gate: {problem}'})
    folder = root / a['folder']
    repeat = (folder / 'upload-receipt.json').exists()
    kind = 'candidate first run' if pick else ('leader exact repeat' if repeat else 'leader first run')
    try:
        result = eu.submit(folder, a['sha256'], a['note'], api, repeat=repeat)
    except SystemExit as refusal:
        log(ledger, {'event': 'refused', 'archive': name, 'reason': str(refusal)})
        return 'refused', f'{name}: {refusal}'
    except Exception as error:  # unexpected before or around the attempt: stop and reconcile by hand
        log(ledger, {'event': 'error', 'archive': name, 'reason': f'{type(error).__name__}: {error}'[:300]})
        return 'refused', f'{name}: {type(error).__name__}'
    matches = result.get('matches') or []
    ref = matches[0]['ref'] if matches else (result.get('upload_response') or {}).get('ref')
    if pick:
        pick['uploaded_ref'] = ref
        queue.write_text(json.dumps(q, indent=2))
    confirmed = bool(result.get('accepted_upload_confirmed'))
    log(ledger, {'event': 'uploaded' if confirmed else 'unconfirmed', 'archive': name, 'kind': kind,
                 'sha256': a['sha256'], 'ref': ref, 'exact_repeat': result.get('exact_repeat')})
    note = f'; {held} held, wall gate: {problem}' if held else ''
    return ('uploaded' if confirmed else 'unconfirmed'), f'{name} ({kind}) -> {ref}{note}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['once', 'watch'])
    parser.add_argument('--interval', type=int, default=900)
    args = parser.parse_args()
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    while True:
        state, detail = step(api)
        print(f'{now():%Y-%m-%d %H:%M} UTC {state}: {detail}', flush=True)
        if args.mode == 'once' or state != 'wait':
            raise SystemExit({'uploaded': 0, 'wait': 0, 'stopped': 3}.get(state, 2))
        time.sleep(args.interval)


if __name__ == '__main__':
    main()
