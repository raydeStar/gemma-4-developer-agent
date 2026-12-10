"""Bound an already-admitted collection campaign; never allocate compute or retry.

The caller must first verify the structural winner, remote environments, collector
fidelity and cost. This process supervisor does not manufacture that admission.
Each child uses one official evaluator; parallelism is limited to two processes.
All planned independent attempts run even after a task succeeds. Training selection
is a separate operation. Importing this module performs no task or model work.
"""
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time


def schedule(manifest):
    from heldout_exclusions import is_heldout
    rows = manifest['roster']
    attempts = manifest['attempts_per_task']
    identity = manifest['identity']
    if type(attempts) is not int or attempts not in (2, 3, 4):
        raise ValueError('Use the frozen independent attempt count')
    if set(identity) != {'model', 'bundle_sha256', 'runtime_sha256', 'tools_sha256'} or not all(identity.values()):
        raise ValueError('Missing learner identity')
    ids = [r['instance_id'] for r in rows]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError('Empty or duplicate roster')
    if any(not re.fullmatch(r'[A-Za-z0-9_.-]+', task) or task in ('.', '..') for task in ids):
        raise ValueError('Task ID cannot become a filesystem path')
    if any(r['status'] != 'kept' or is_heldout(r) for r in rows):
        raise ValueError('Unqualified or reserved collection task')
    # Round-robin attempts keep the whole roster represented before later rounds.
    return [{'task': row, 'attempt': attempt, 'identity': identity}
            for attempt in range(1, attempts + 1) for row in rows]


def worker_command(request_path, request):
    return [request['route']['python'], str(Path(__file__).with_name('onpolicy_episode_worker.py')),
            str(request_path)]


def stop_process(process):
    if os.name == 'posix':
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif process.poll() is None:
        process.kill()
    process.wait(timeout=10)


def run_campaign(manifest, context, routes, evidence_root, *, max_seconds,
                 attempt_seconds, parallel=1):
    """Run caller-admitted jobs once, with durable failures and process deadlines.

No resume is implicit: an existing evidence directory is refused. A continuation
must be separately prepared from the untouched schedule and returned artifacts.
The outer Colab launcher still owns GPU release and the total allocation cap.
"""
    from onpolicy_artifacts import verify_attempt
    jobs = schedule(manifest)
    for value in (max_seconds, attempt_seconds):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError('Finite positive resource deadlines required')
    if type(parallel) is not int or parallel not in (1, 2):
        raise ValueError('Only one or two independently bounded workers are supported')
    if set(routes) != {j['task']['instance_id'] for j in jobs}:
        raise ValueError('Routes must match the complete frozen roster')
    root = Path(evidence_root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    plan = {'jobs': jobs, 'max_seconds': max_seconds, 'attempt_seconds': attempt_seconds,
            'parallel': parallel, 'automatic_retries': 0, 'training_admission': False}
    (root / 'schedule.json').write_text(json.dumps(plan, indent=2))
    started = time.monotonic()
    deadline = started + max_seconds
    active, returned = {}, []
    next_job, reason = 0, None

    def append(row):
        with (root / 'attempts.jsonl').open('a', encoding='utf-8') as output:
            output.write(json.dumps(row) + '\n')
            output.flush()
            os.fsync(output.fileno())
        returned.append(row)

    def incomplete(request, detail, outcome='INCOMPLETE'):
        return {'task': request['task']['instance_id'], 'attempt': request['attempt'],
                'identity': request['identity'], 'outcome': outcome, 'detail': detail,
                'training_admission': False}

    try:
        while next_job < len(jobs) or active:
            now = time.monotonic()
            if now >= deadline:
                reason = reason or 'CAMPAIGN_DEADLINE'
            while not reason and next_job < len(jobs) and len(active) < parallel:
                if time.monotonic() >= deadline:
                    reason = 'CAMPAIGN_DEADLINE'
                    break
                job = jobs[next_job]
                folder = root / f"{next_job + 1:04d}-{job['task']['instance_id']}-a{job['attempt']}"
                folder.mkdir()
                request = {**job, 'context': context, 'route': routes[job['task']['instance_id']],
                           'evidence_root': str(root), 'destination': str(folder)}
                path = folder / 'request.json'
                path.write_text(json.dumps(request, indent=2))
                # Save intent before process launch: even a failed spawn leaves evidence.
                next_job += 1
                log = (folder / 'worker.log').open('w', encoding='utf-8')
                try:
                    process = subprocess.Popen(worker_command(path, request), stdout=log,
                        stderr=subprocess.STDOUT, start_new_session=(os.name == 'posix'))
                except BaseException:
                    log.close()
                    append(incomplete(request, 'WORKER_SPAWN_FAILED', 'ERROR'))
                    reason = 'WORKER_SPAWN_FAILED'
                    raise
                active[process.pid] = (process, log, request, min(deadline, time.monotonic() + attempt_seconds))
            for pid, (process, log, request, until) in list(active.items()):
                code = process.poll()
                if code is None and not reason and time.monotonic() < until:
                    continue
                if code is None:
                    stop_process(process)
                    row = incomplete(request, reason or 'ATTEMPT_PROCESS_DEADLINE')
                    reason = reason or 'ATTEMPT_PROCESS_DEADLINE'
                else:
                    stop_process(process)  # Reap any leftover descendants in our own process group.
                    path = Path(request['destination']) / 'saved' / 'attempt.json'
                    try:
                        if code != 0:
                            raise ValueError('Worker exited unsuccessfully')
                        row = json.loads(path.read_text())
                        expected = (request['task']['instance_id'], request['attempt'], request['identity'])
                        if (row.get('task'), row.get('attempt'), row.get('identity')) != expected:
                            raise ValueError('Worker result differs from scheduled identity')
                        if row.get('outcome') not in ('PASS', 'FAIL', 'TIMEOUT', 'ERROR', 'INCOMPLETE'):
                            raise ValueError('Unknown worker outcome')
                        if row['outcome'] == 'PASS':
                            verify_attempt(root, row)
                        if row['outcome'] in ('ERROR', 'INCOMPLETE'):
                            reason = reason or 'WORKER_INFRASTRUCTURE_FAILURE'
                    except (OSError, ValueError, KeyError, TypeError):
                        row = incomplete(request, 'MISSING_OR_INVALID_WORKER_RESULT', 'ERROR')
                        reason = reason or 'MISSING_OR_INVALID_WORKER_RESULT'
                log.close()
                append(row)
                del active[pid]
            if reason and not active:
                break
            if active:
                time.sleep(0.05)
    except BaseException:
        reason = reason or 'SUPERVISOR_INTERRUPTED'
        raise
    finally:
        for process, log, request, _ in active.values():
            stop_process(process)
            log.close()
            append(incomplete(request, reason or 'SUPERVISOR_INTERRUPTED'))
        report = {'state': 'COMPLETE' if len(returned) == len(jobs) and reason is None else 'STOPPED',
                  'stop_reason': reason, 'scheduled_attempts': len(jobs), 'started_attempts': next_job,
                  'returned_attempts': len(returned), 'not_started': len(jobs) - next_job,
                  'outcomes': {name: sum(r['outcome'] == name for r in returned)
                               for name in ('PASS', 'FAIL', 'TIMEOUT', 'ERROR', 'INCOMPLETE')},
                  'wall_seconds': time.monotonic() - started,
                  'automatic_retries': 0, 'training_admission': False}
        (root / 'summary.json').write_text(json.dumps(report, indent=2))
    return report
