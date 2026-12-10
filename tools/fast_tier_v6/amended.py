"""Amended finite batch: CPU controls are independent of parallelism probing."""
from __future__ import annotations

import collections
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import shutil
import threading
import time
import uuid
from pathlib import Path

from common import BURNED, HERE, LABEL, ROOT, calibration, guardrails, linux_path, paired, read, save, sha, tags, utc
from common import qualification_error_cause
from common import throughput
from bundle_config import engine_probe_metadata, load_bundle_budgets
from runner import CFG, Server, bridge, bridge_cleanup, freeze, linux_json, request, schedule, write_report
from relay_owner import Relay, preflight as transport_preflight

PRIOR = ROOT / 'eval/fast-tier/b00-20261006-171422-63495b/batch-report.json'
BATCH1 = ROOT / 'eval/fast-tier/batch2-20261006-183131-c2d152'


def error_summary(rows):
    events, task_ids = [], set()
    for row in rows:
        if row.get('qualification') == 'PREPARATION_ERROR':
            receipt = row.get('preparation_error', row.get('binding', {}))
            events.append({'repo': row['repo'], 'instance_id': row['instance_id'], 'kind': 'preparation',
                           'cause': qualification_error_cause(receipt, preparation=True)})
            task_ids.add(row['instance_id'])
        for condition, receipt in row.get('conditions', {}).items():
            if receipt.get('status') == 'ERROR':
                events.append({'repo': row['repo'], 'instance_id': row['instance_id'], 'kind': 'control',
                               'condition': condition, 'cause': qualification_error_cause(receipt)})
                task_ids.add(row['instance_id'])
    counts = dict(collections.Counter(e['cause'] for e in events))
    proposals = []
    for cause, count in counts.items():
        if count * 2 >= len(events):
            if cause.startswith('MISSING_REQUIRED_TEST_IDENTITIES'):
                fix = ('Next frozen batch: capture metadata-only collected node IDs and their image pytest/JUnit XML identity mapping. '
                       'Distinguish absent execution from formatter mismatch, then repair the exact bijective mapping or test selection. '
                       'Require synthetic mapping tests and new gold/empty qualification; never accept missing required tests.')
            elif cause == 'IMAGE_NOT_FOUND':
                fix = 'Next batch: verify image registry/tag availability against pinned dataset metadata, then use an explicitly source-bound image build. No silent image substitution.'
            elif cause == 'IMAGE_PULL_TIMEOUT':
                fix = 'Next batch: separate bounded image download preparation from control execution and retain per-image pull receipts. No automatic retries in this batch.'
            else:
                fix = 'Next batch: reproduce this diagnostic on synthetic plumbing or generic image metadata, propose the minimal repair and requalify. Underlying cause is not yet established.'
            proposals.append({'cause': cause, 'events': count, 'share_of_error_events': count / len(events),
                              'status': 'PROPOSED_NOT_APPLIED', 'fix': fix})
    return {'error_events_total': len(events), 'error_tasks_total': len(task_ids), 'by_root_cause': counts,
            'by_repo': {repo: {'by_root_cause': dict(collections.Counter(e['cause'] for e in events if e['repo'] == repo)),
                              'control_events': sum(e['repo'] == repo and e['kind'] == 'control' for e in events),
                              'preparation_events': sum(e['repo'] == repo and e['kind'] == 'preparation' for e in events)}
                        for repo in sorted({e['repo'] for e in events})},
            'events': events, 'dominant_cause_proposed_fixes': proposals,
            'denominator': 'Each failed gold/empty control and each preparation failure is one error event; task counts are separate.'}


def import_qualification(inventory):
    prior = read(BATCH1 / 'qualified-panel-manifest.json')
    assert prior['revision'] == inventory['revision'] and prior['dataset_sha256'] == inventory['dataset_sha256'], 'RUNNER_CLASSIFICATION_ERROR:QUALIFICATION_REVISION_CHANGED'
    old, current = {r['instance_id']: r for r in prior['tasks']}, {r['instance_id']: r for r in inventory['tasks']}
    assert set(old) == set(current), 'RUNNER_CLASSIFICATION_ERROR:QUALIFICATION_COHORT_CHANGED'
    rows = []
    for tid, task in current.items():
        row = old[tid]
        assert row['repo'] == task['repo'] and row['base_commit'] == task['base_commit'], 'RUNNER_CLASSIFICATION_ERROR:QUALIFICATION_SOURCE_CHANGED'
        if row['qualification'] == 'NOT_RUN':
            continue
        row = json.loads(json.dumps(row))
        row['qualification_origin'] = {'batch': BATCH1.name,
            'manifest_sha256': sha(BATCH1 / 'qualified-panel-manifest.json'), 'reused_without_retry': True}
        failure = BATCH1 / 'qualification' / tid / 'prepare/worker-error.json'
        if failure.exists():
            row['preparation_error'] = read(failure)
        rows.append(row)
    return rows


def classify_controls(conditions):
    gold, empty = conditions.get('gold', {}), conditions.get('empty', {})
    if gold.get('status') == 'ERROR' or empty.get('status') == 'ERROR':
        return 'CONTROL_ERROR'
    if gold.get('status') != 'PASS':
        return 'GOLD_REJECTED'
    if empty.get('status') == 'PASS':
        return 'EMPTY_ACCEPTED'
    valid = (empty.get('status') == 'FAIL'
             and gold.get('missing_required_count') == empty.get('missing_required_count') == 0
             and bool(gold.get('required_f2p_statuses'))
             and all(s == 'PASSED' for s in gold.get('required_f2p_statuses', []) + gold.get('required_p2p_statuses', []))
             and all(s == 'FAILED' for s in empty.get('required_f2p_statuses', []))
             and all(s == 'PASSED' for s in empty.get('required_p2p_statuses', [])))
    return 'QUALIFIED' if valid else 'IDENTITY_OR_ROLE_MISMATCH'


def qualification_summary(rows):
    summary = {'classifications': dict(collections.Counter(r['qualification'] for r in rows)),
               'per_repo': {}, 'completed_controls': sum(len(r.get('conditions', {})) for r in rows),
               'qualified_count': sum(r['qualification'] == 'QUALIFIED' for r in rows),
                    'validation_eligible_count': sum(r.get('validation_eligible', False) for r in rows)}
    for repo in sorted({r['repo'] for r in rows}):
        subset = [r for r in rows if r['repo'] == repo]
        summary['per_repo'][repo] = {'tasks': len(subset), 'classifications': dict(collections.Counter(r['qualification'] for r in subset)),
                                    'validation_eligible': sum(r.get('validation_eligible', False) for r in subset)}
    return summary


class State:
    def __init__(self, output, deadline, inventory, prior_rows=None):
        self.output, self.deadline, self.inventory = output, deadline, inventory
        self.stop = threading.Event()
        self.changed = threading.Condition()
        self.reason = None
        self.rows = list(prior_rows or [])
        self.finished = False

    def halt(self, reason):
        with self.changed:
            if self.reason is None:
                self.reason = reason
                save(self.output / 'stop-event.json', {'reason': reason, 'at_utc': utc()})
            self.stop.set()
            self.changed.notify_all()

    def check(self):
        if time.monotonic() >= self.deadline:
            self.halt('BUDGET_CAP')
        if self.stop.is_set():
            raise RuntimeError(self.reason or 'BUDGET_CAP')

    def eligible(self):
        with self.changed:
            return [r for r in self.rows if r.get('validation_eligible')]

    def manifest(self):
        with self.changed:
            known = {r['instance_id']: r for r in self.rows}
            rows = [known.get(t['instance_id'], {**t, 'qualification': 'NOT_RUN', 'validation_eligible': False}) for t in self.inventory['tasks']]
            return {**self.inventory, 'tasks': rows,
                    'status': 'COMPLETE' if self.finished and len(self.rows) == 225 else 'IN_PROGRESS' if not self.stop.is_set() else 'INCOMPLETE',
                    **qualification_summary(rows)}


def qualify_worker(state, batch_id):
    """Every gold/empty failure remains a classification, never a solve-rate loss."""
    folder = state.output / 'qualification'
    save(folder / 'panel-manifest.json', state.manifest())
    try:
        for task in state.inventory['tasks']:
            state.check()
            if task['instance_id'] in {r['instance_id'] for r in state.rows}:
                continue
            if shutil.disk_usage(ROOT).free < CFG['disk_free_reserve_GiB'] * 1024**3:
                state.halt('DISK_BUDGET_CAP_30_GiB_HOST_RESERVE')
                break
            tid = task['instance_id']
            print(f"{LABEL} CPU qualification {len(state.rows) + 1}/225 {tid}", flush=True)
            try:
                binding = bridge('prepare', {'instance_id': tid, 'batch_id': batch_id,
                    'output': linux_path(folder / tid / 'prepare')},
                    timeout=min(1800, max(1, state.deadline - time.monotonic())), allow_error=True)
            except Exception as exc:
                binding = {'status': 'ERROR', 'error_code': 'SOURCE_PREPARATION_ERROR', 'error': str(exc)}
            conditions = {}
            if binding.get('status') == 'ERROR':
                classification = 'PREPARATION_ERROR'
            else:
                for condition in ['gold', 'empty']:
                    state.check()
                    try:
                        conditions[condition] = bridge('grade', {'tid': tid, 'condition': condition,
                            'output': linux_path(folder / tid / condition), 'batch_id': batch_id},
                            timeout=min(660, max(1, state.deadline - time.monotonic())), allow_error=True)
                    except Exception as exc:
                        conditions[condition] = {'status': 'ERROR', 'error_code': 'CONTROL_WORKER_FAILURE', 'error': str(exc)}
                    save(folder / tid / (condition + '-condition.json'), conditions[condition])
                classification = classify_controls(conditions)
            row = {**task, 'qualification': classification, 'validation_eligible': classification == 'QUALIFIED' and tid not in BURNED,
                   'preparation_error': binding if binding.get('status') == 'ERROR' else None,
                   'conditions': conditions, 'binding': {k: binding.get(k) for k in
                    ['image_id', 'registry_digests', 'source_sha256', 'control_sha256', 'source_tree', 'error_code', 'error_type']}}
            save(folder / tid / 'qualification.json', row)
            with state.changed:
                state.rows.append(row)
                state.changed.notify_all()
            save(folder / 'panel-manifest.json', state.manifest())
            print(f"{LABEL} CPU {tid}: {classification}; qualified={len(state.eligible())}", flush=True)
    except Exception as exc:
        if not state.stop.is_set():
            state.halt('RUNNER_CLASSIFICATION_ERROR:QUALIFICATION_OWNER:' + str(exc))
    finally:
        with state.changed:
            state.finished = True
            state.changed.notify_all()
        save(folder / 'panel-manifest.json', state.manifest())


def frozen_watch(state, snapshot):
    while not state.stop.wait(10):
        try:
            state.check()
            for record in snapshot['files']:
                path = Path(record['path'])
                stat = path.stat()
                if stat.st_size != record['bytes'] or stat.st_mtime_ns != record['mtime_ns']:
                    state.halt('FROZEN_FILE_CHANGE:' + str(path))
                    return
                if stat.st_size < 128 * 1024**2 and sha(path) != record['sha256']:
                    state.halt('FROZEN_FILE_CHANGE:' + str(path))
                    return
        except Exception as exc:
            if not state.stop.is_set():
                state.halt('FROZEN_FILE_CHANGE:' + str(exc))
            return


def probe(slots, mtp, output, state):
    state.check()
    server = Server(slots, mtp, output, state.deadline)
    server.stop_event = state.stop
    start = time.monotonic()
    receipt = {'label': LABEL, **engine_probe_metadata(HERE / CFG['probe_bundle']),
               'slots': slots, 'MTP': mtp, 'context_each': 32768}
    try:
        server.start()
        body = {'model': 'gemma-4-31b-it-qat-w4a16-ct', 'messages': [{'role': 'user', 'content': 'Return the integer 7.'}],
                'temperature': .2, 'top_p': .95, 'top_k': 64, 'max_tokens': 32,
                'cache_prompt': True, 'reasoning_budget_tokens': 4096, 'seed': 17}
        with cf.ThreadPoolExecutor(max_workers=slots) as pool:
            results = list(pool.map(lambda _: request(server.url + '/v1/chat/completions', body, timeout=120), range(slots)))
        assert all(r.get('choices') for r in results)
        receipt['outcome'] = 'READY'
    except Exception as exc:
        state.check()
        receipt.update(outcome='FALLBACK', error=str(exc), verified_OOM=str(exc).startswith('CAPACITY_MEMORY'))
        print(f"{LABEL} FALLBACK slots={slots} MTP={mtp}: {str(exc)[-350:]}", flush=True)
    finally:
        server.close()
        receipt.update(wall_seconds=time.monotonic() - start, observed_peak_MiB=server.peak)
        save(output / 'probe.json', receipt)
    return receipt


def probe_configurations(state):
    folder = state.output / 'parallelism'
    prior = read(PRIOR)
    receipt = {'label': LABEL, 'known_limitation': 'Multi-slot MTP draft load: invalid vector subscript',
               'prior_crash_report': str(PRIOR), 'prior_seconds_preserved': prior['wall_seconds'],
               'attempts': [], 'MTP_off_max_ready_slots': None, 'memory_ceiling_established': False}
    for slots, mtp in [(1, True), (2, False), (3, False), (4, False)]:
        row = probe(slots, mtp, folder / f"{'on' if mtp else 'off'}-{slots}", state)
        receipt['attempts'].append(row)
        if not mtp and row['outcome'] == 'READY':
            receipt['MTP_off_max_ready_slots'] = slots
        save(folder / 'capacity.json', receipt)
    if receipt['MTP_off_max_ready_slots'] is None:
        row = probe(1, False, folder / 'off-1-fallback', state)
        receipt['attempts'].append(row)
        if row['outcome'] == 'READY':
            receipt['MTP_off_max_ready_slots'] = 1
        save(folder / 'capacity.json', receipt)
    return receipt


def wait_three(state):
    while True:
        state.check()
        with state.changed:
            eligible = state.eligible()
            if len(eligible) >= 3 or state.finished:
                return eligible[:3]
            state.changed.wait(timeout=5)


def compare_throughput(state, capacity, batch_id, snapshot):
    fingerprint = {r['path']: r['sha256'] for r in snapshot['files'] if r['path'].endswith(('.exe', '.dll'))}
    # Batch 3 measures completed episodes; old timeout races do not win this contest.
    tasks = wait_three(state)
    if len(tasks) < 3:
        receipt = {'label': LABEL, 'status': 'INSUFFICIENT_QUALIFIED_TASKS', 'tasks': [r['instance_id'] for r in tasks],
                   'winner': {'slots': 1, 'MTP': True}, 'throughput_unknown': True}
        save(state.output / 'throughput/comparison.json', receipt)
        return receipt
    arms = {}
    configurations = [('A_MTP_ON_1', 1, True), ('B_MTP_OFF_2', 2, False),
                      ('B_MTP_OFF_3', 3, False), ('B_MTP_OFF_4', 4, False)]
    available = {(r['slots'], r['MTP']) for r in capacity['attempts'] if r['outcome'] == 'READY'}
    fallbacks = []
    for name, slots, mtp in configurations:
        state.check()
        if (slots, mtp) not in available:
            fallbacks.append({'name': name, 'status': 'FALLBACK_NOT_READY'})
            continue
        server = Server(slots, mtp, state.output / 'throughput' / name / 'server', state.deadline)
        server.stop_event = state.stop
        try:
            try:
                server.start()
            except Exception as exc:
                state.check()
                fallbacks.append({'name': name, 'status': 'FALLBACK_LOAD_ERROR', 'error': str(exc)})
                continue
            start = time.monotonic()
            rows = schedule(tasks, {'name': 'B00', 'submission': str(HERE / 'B00')}, server,
                            state.output / 'throughput' / name, batch_id, state.deadline)
            wall = time.monotonic() - start
            arms[name] = {'slots': slots, 'MTP': mtp, 'episodes': rows, 'wall_seconds': wall,
                          'episode_role': 'THROUGHPUT_CANDIDATE_BUDGET', 'configured_budgets': load_bundle_budgets(HERE / 'B00'),
                          'episodes_per_hour': throughput(rows, wall)['completed_episodes_per_hour'],
                          'throughput': throughput(rows, wall), 'observed_peak_MiB': server.peak,
                          'guardrails': guardrails(rows)}
            save(state.output / 'throughput' / name / 'summary.json', arms[name])
        except Exception as exc:
            # An actual task-episode failure is outside the amended probe exception.
            state.halt(str(exc) if str(exc).startswith('RUNNER_CLASSIFICATION_ERROR') else 'EPISODE_PLUMBING:' + str(exc))
            raise
        finally:
            server.close()
    if not arms:
        raise RuntimeError('RUNNER_CLASSIFICATION_ERROR:NO_WORKING_CONFIGURATION')
    differences = {}
    if 'A_MTP_ON_1' in arms:
        for name in arms:
            if name == 'A_MTP_ON_1':
                continue
            off = {(r['instance_id'], r['seed']): r for r in arms[name]['episodes']}
            differences[name] = [{'instance_id': r['instance_id'], 'seed': r['seed'],
                'patch_differs': r['returned_patch_sha256'] != off[(r['instance_id'], r['seed'])]['returned_patch_sha256'],
                'outcome_differs': r['resolved'] != off[(r['instance_id'], r['seed'])]['resolved']}
                for r in arms['A_MTP_ON_1']['episodes']]
    comparable = {name: arm for name, arm in arms.items() if arm['throughput']['completed_episodes'] > 0}
    if not comparable:
        raise RuntimeError('RUNNER_CLASSIFICATION_ERROR:NO_COMPLETED_THROUGHPUT_EPISODES')
    chosen = max(comparable, key=lambda name: (comparable[name]['episodes_per_hour'],
                 comparable[name]['throughput']['resolved_episodes_per_hour'], -comparable[name]['slots']))
    fingerprint = {r['path']: r['sha256'] for r in snapshot['files'] if r['path'].endswith(('.exe', '.dll'))}
    receipt = {'label': LABEL, 'status': 'COMPLETE' if len(arms) == 4 else 'PARTIAL_FALLBACK', 'tasks': [r['instance_id'] for r in tasks], 'seeds': CFG['seeds'],
               'configured_budgets': load_bundle_budgets(HERE / 'B00'), 'fallbacks': fallbacks,
               'arms': arms, 'patch_outcome_differences': differences, 'winner_name': chosen,
               'winner': {k: arms[chosen][k] for k in ['slots', 'MTP', 'episodes_per_hour']}, 'runtime_fingerprint': fingerprint,
               'context_each': 32768, 'method': 'Same 3 tasks x 2 seeds with B00 bundle budgets for each of four arms; solver+grader phase wall excludes server load; CPU qualification runs concurrently',
               'causal_limit': 'Both MTP and parallel slot count differ between arms; outcome differences cannot be assigned solely to MTP.'}
    save(state.output / 'throughput/comparison.json', receipt)
    save(ROOT / 'eval/fast-tier/runtime-selection.json', receipt)
    key = hashlib.sha256(json.dumps({'runtime': fingerprint, 'budgets': load_bundle_budgets(HERE / 'B00'), 'study': 'BATCH3_COMPLETED_EPISODES_FOUR_ARMS'}, sort_keys=True).encode()).hexdigest()
    save(ROOT / 'eval/fast-tier/mtp-parity' / (key + '.json'), receipt)
    return receipt


def baseline_while_qualifying(state, winner, batch_id):
    server = Server(winner['slots'], winner['MTP'], state.output / 'baseline/server', state.deadline)
    server.stop_event = state.stop
    rows, seen = [], set()
    start = time.monotonic()
    try:
        server.start()
        while True:
            state.check()
            tasks = [r for r in state.eligible() if r['instance_id'] not in seen]
            if tasks:
                batch_rows = schedule(tasks, {'name': 'B00', 'submission': str(HERE / 'B00')}, server,
                                      state.output / 'baseline', batch_id, state.deadline)
                rows.extend(batch_rows)
                seen.update(r['instance_id'] for r in tasks)
                save(state.output / 'baseline/all-episodes.json', rows)
            elif state.finished:
                break
            else:
                with state.changed:
                    state.changed.wait(timeout=5)
        return {'episodes': rows, 'wall_seconds': time.monotonic() - start,
                'episodes_per_hour': throughput(rows, time.monotonic() - start)['completed_episodes_per_hour'],
                'throughput': throughput(rows, time.monotonic() - start),
                'observed_peak_MiB': server.peak, 'configuration': winner}
    except Exception as exc:
        if not state.stop.is_set():
            state.halt('BUDGET_CAP:' + str(exc) if str(exc).startswith('BATCH_BUDGET_CAP') else
                       str(exc) if str(exc).startswith('RUNNER_CLASSIFICATION_ERROR') else 'EPISODE_PLUMBING:' + str(exc))
        raise
    finally:
        server.close()


def report_amended(output, report, panel):
    lines = [f"# {LABEL} Batch 3 â€” completed-episode throughput", '', f"Status: {report['status']}.", '',
             f"Completed stages: {', '.join(report['completed_stages'])}.", '',
             f"Exact blocker: {report.get('exact_blocker') or 'none'}.", '',
             '| Repository | Tasks | Qualified | Errors | Rejected/mismatch | Not run | Validation eligible |',
             '|---|---:|---:|---:|---:|---:|---:|']
    for repo, value in panel.get('per_repo', {}).items():
        c = value['classifications']
        errors = c.get('CONTROL_ERROR', 0) + c.get('PREPARATION_ERROR', 0)
        rejected = sum(c.get(k, 0) for k in ['GOLD_REJECTED', 'EMPTY_ACCEPTED', 'IDENTITY_OR_ROLE_MISMATCH'])
        lines.append(f"| {repo} | {value['tasks']} | {c.get('QUALIFIED', 0)} | {errors} | {rejected} | {c.get('NOT_RUN', 0)} | {value['validation_eligible']} |")
    lines.extend(['', f"Classification totals: {json.dumps(panel.get('classifications', {}))}.", '',
                  f"Controls attempted: {panel.get('completed_controls', 0)}/450. B00 episodes: {len(report['episodes'])}.", '',
                  f"Runtime selection: {json.dumps(report.get('selected_runtime', {}))}.", '',
                  f"Baseline guardrails: {json.dumps(guardrails(report['episodes']))}.", '',
                  f"Cleanup: {json.dumps(report.get('cleanup', {}))}. Frozen files unchanged: {report.get('frozen_files_unchanged')}.", '',
                  'Multi-slot MTP invalid-vector-subscript remains a recorded limitation. No runtime upgrade or Kaggle call was made by this runner; any separately authorized upload has its own receipt.'])
    errors = report.get('qualification_errors', {})
    lines.extend(['', f"Error events: {errors.get('error_events_total', 0)}; distinct error tasks: {errors.get('error_tasks_total', 0)}.", '',
                  '| Root evidence/cause | Error events |', '|---|---:|'])
    for cause, count in errors.get('by_root_cause', {}).items():
        lines.append(f'| {cause} | {count} |')
    lines.extend(['', '| Repository | Cause | Error events |', '|---|---|---:|'])
    for repo, values in errors.get('by_repo', {}).items():
        for cause, count in values['by_root_cause'].items():
            lines.append(f'| {repo} | {cause} | {count} |')
    for proposed in errors.get('dominant_cause_proposed_fixes', []):
        lines.extend(['', f"Proposed next-batch fix ({proposed['share_of_error_events']:.1%} of errors; not applied): {proposed['fix']}"])
    lines.extend(['', 'Batch 1 five graded 50-turn episodes are PROBE, excluded from baselines and calibration. '
                  'Historical adjudications stay unchanged. This v6 runner reads candidate budgets; ordinary time/tool exhaustion remains a gradeable outcome. Throughput outcomes remain separate from baseline outcomes.'])
    (output / 'amended-report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def batch(args):
    from batch3_admission import admit
    admit(args.authorize_batch3_plan)
    prior = read(PRIOR)
    # A new batch receives an explicit new window; old accounting remains separate.
    assert args.budget_origin, 'BATCH3_EXPLICIT_NEW_BUDGET_ORIGIN_REQUIRED'
    origin = dt.datetime.fromisoformat(args.budget_origin)
    assert origin.tzinfo is not None, 'BUDGET_ORIGIN_MUST_INCLUDE_TIMEZONE'
    expires = origin + dt.timedelta(hours=args.hours)
    remaining = max(0, (expires - dt.datetime.now(dt.timezone.utc)).total_seconds())
    started, deadline = time.monotonic(), time.monotonic() + remaining
    batch_id = 'batch3-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    output = ROOT / 'eval/fast-tier' / batch_id
    output.mkdir(parents=True, exist_ok=False)
    report = {'label': LABEL, 'batch_id': batch_id, 'started_utc': utc(), 'budget_origin_utc': origin.isoformat(),
              'deadline_utc': expires.isoformat(), 'prior_seconds_separate': prior['wall_seconds'],
              'budget_hours': args.hours, 'status': 'PREPARING', 'completed_stages': [], 'episodes': [], 'no_submission': True}
    save(output / 'authorization-and-window.json', {**report, 'amendment': 'Parallelism probing errors are FALLBACK; CPU qualification independent; pick throughput winner; no upgrade.'})
    queue = read(args.queue) if args.queue else []
    assert isinstance(queue, list) and len({v['name'] for v in queue}) == len(queue)
    for v in queue:
        assert v['name'] != 'B00' and set(v) == {'name', 'submission'}
        v['submission'] = str(Path(v['submission']).resolve())
        load_bundle_budgets(v['submission'])  # Ordinary comparison queues reject PROBE bundles.
    state, qualifier, watcher, relay = None, None, None, None
    try:
        if remaining <= 0:
            raise RuntimeError('BUDGET_CAP')
        report['tier0'] = bridge('tier0', {'output': linux_path(output / 'tier0')}, timeout=120)
        assert report['tier0']['status'] == 'PASS', 'TIER0_FAILURE'
        report['completed_stages'].append('TIER0')
        report['compile_preflight'] = bridge('preflight', {}, timeout=120)
        save(output / 'compile-preflight.json', report['compile_preflight'])
        report['transport_preflight'] = transport_preflight(output / 'cpu-transport-relay')
        report['dataset'] = bridge('dataset', {}, timeout=120)
        inventory = linux_json(CFG['data_dir'] + '/panel-manifest.json')
        prior_rows = import_qualification(inventory)
        save(output / 'qualification-reuse.json', {'source': str(BATCH1 / 'qualified-panel-manifest.json'),
            'source_sha256': sha(BATCH1 / 'qualified-panel-manifest.json'), 'reused_tasks': len(prior_rows),
            'new_tasks_to_classify': 225 - len(prior_rows), 'retries': 0})
        snapshot = freeze(output, queue, inventory)
        report['freeze_sha256'] = sha(output / 'frozen-batch.json')
        state = State(output, deadline, inventory, prior_rows)
        relay = Relay(output / 'model-relay', deadline)
        relay.start()
        qualifier = threading.Thread(target=qualify_worker, args=(state, batch_id), name='CPU-qualification')
        watcher = threading.Thread(target=frozen_watch, args=(state, snapshot), name='freeze-watch', daemon=True)
        watcher.start()
        qualifier.start()
        print(f"{LABEL} CPU qualification started independently. Deadline {expires.isoformat()}", flush=True)
        capacity = probe_configurations(state)
        report['parallelism'] = capacity
        report['completed_stages'].append('PARALLELISM_WITH_FALLBACKS')
        throughput = compare_throughput(state, capacity, batch_id, snapshot)
        report['throughput'] = throughput
        report['selected_runtime'] = throughput['winner']
        if throughput['status'] == 'COMPLETE':
            report['completed_stages'].append('THROUGHPUT_FOUR_ARMS_40_TURNS')
        if state.eligible():
            baseline = baseline_while_qualifying(state, throughput['winner'], batch_id)
            report['episodes'] = baseline['episodes']
            report['baseline_measurements'] = {k: v for k, v in baseline.items() if k != 'episodes'}
        qualifier.join()
        state.check()
        assert len(state.rows) == 225, 'QUALIFICATION_INCOMPLETE'
        report['completed_stages'].append('QUALIFICATION_225')
        classified = tags(report['episodes'], CFG['seeds'])
        save(output / 'baseline/task-tags.json', classified)
        core = [tid for tid, value in classified.items() if value == 'SOMETIMES']
        save(output / 'core-panel.json', {'label': LABEL, 'tasks': core, 'burned_excluded': BURNED,
                                        'scope': 'Exploratory dev panel, not disjoint validation'})
        report['task_tags'], report['core_panel_size'] = classified, len(core)
        if report['episodes']:
            report['completed_stages'].append('B00_TWO_BASELINES')
        comparisons = {}
        if queue and core:
            server = Server(throughput['winner']['slots'], throughput['winner']['MTP'], output / 'variants/server', deadline)
            server.stop_event = state.stop
            try:
                server.start()
                for variant in queue:
                    state.check()
                    tasks = [r for r in state.eligible() if r['instance_id'] in core]
                    rows = schedule(tasks, variant, server, output / 'variants', batch_id, deadline, report['episodes'])
                    keys = {(r['instance_id'], r['seed']) for r in rows}
                    comparisons[variant['name']] = paired([r for r in report['episodes'] if (r['instance_id'], r['seed']) in keys], rows)
                    comparisons[variant['name']]['guardrails'] = guardrails(rows)
                    save(output / 'variants/comparisons.json', comparisons)
            finally:
                server.close()
        report['comparisons'] = comparisons
        report['status'] = 'COMPLETE' if report['episodes'] else 'NO_QUALIFIED_EPISODES'
    except Exception as exc:
        report.update(status='STOPPED', exact_blocker=(state.reason if state and state.reason else str(exc)))
        print(f"{LABEL} STOP {exc}", flush=True)
        if state:
            state.halt(str(exc))
    finally:
        if relay:
            relay.close()
        if state and state.stop.is_set():
            report['cleanup'] = bridge_cleanup(output, batch_id)
        if qualifier:
            qualifier.join(timeout=60)
        if state:
            state.stop.set()
            panel = state.manifest()
        else:
            panel = {'tasks': [], 'classifications': {}, 'per_repo': {}}
        if watcher:
            watcher.join(timeout=15)
        report['qualification'] = {k: v for k, v in panel.items() if k != 'tasks'}
        report['qualification_errors'] = error_summary(panel['tasks'])
        save(output / 'qualification-error-causes.json', report['qualification_errors'])
        save(output / 'qualified-panel-manifest.json', panel)
        if not report['episodes']:
            report['episodes'] = [read(p) for p in (output / 'baseline').rglob('episode.json')]
        report['wall_seconds'] = time.monotonic() - started
        report['episodes_per_hour'] = report.get('baseline_measurements', {}).get('episodes_per_hour')
        report['cleanup'] = bridge_cleanup(output, batch_id)
        if (output / 'frozen-batch.json').exists():
            frozen = read(output / 'frozen-batch.json')
            report['frozen_files_unchanged'] = all(sha(r['path']) == r['sha256'] for r in frozen['files'])
            if not report['frozen_files_unchanged']:
                report.update(status='STOPPED', exact_blocker='FROZEN_FILE_CHANGE')
        calibration(ROOT / 'eval/fast-tier/calibration.csv')
        save(output / 'batch-report.json', report)
        write_report(output, report)
        report_amended(output, report, panel)
        print(json.dumps({'status': report['status'], 'report': str(output / 'amended-report.md'),
                          'completed_stages': report['completed_stages'], 'exact_blocker': report.get('exact_blocker')}), flush=True)
    return 0 if report['status'] == 'COMPLETE' else 1
