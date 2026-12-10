"""Finite Windows owner for fast proxy batches. Invoke with .venv-kaggle Python."""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import math
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from common import (BURNED, HERE, LABEL, ROOT, calibration, guardrails, linux_path,
                    paired, read, save, sha, tags, utc)
from common import validate_solver_receipt
from common import throughput
from bundle_config import engine_probe_metadata, load_bundle_budgets

CFG = read(HERE / 'config.json')


def request(url, data=None, timeout=15):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, body, {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def bridge(operation, settings, timeout=660, allow_error=False):
    cmd = ['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', CFG['linux_python'], '-B',
           linux_path(HERE / 'worker.py'), operation]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding='utf-8')
    try:
        stdout, stderr = p.communicate(json.dumps(settings), timeout=timeout)
    except subprocess.TimeoutExpired:
        cleanup_worker(settings.get('output'))
        p.kill()
        p.communicate()
        if allow_error:
            return {'status': 'ERROR', 'error_code': 'WORKER_BUDGET_CAP', 'operation': operation}
        raise RuntimeError('WORKER_BUDGET_CAP:' + operation)
    # Libraries may print diagnostics; only the worker's final JSON line is a receipt.
    lines = stdout.strip().splitlines()
    try:
        result = json.loads(lines[-1])
    except (IndexError, json.JSONDecodeError):
        raise RuntimeError('WORKER_CRASH:' + operation + ':' + stderr[-1500:])
    if (p.returncode or result.get('status') == 'ERROR') and not allow_error:
        raise RuntimeError(json.dumps(result))
    return result


def cleanup_worker(output):
    """Stop only an owned PID whose Linux start ticks still match its receipt."""
    if not output:
        return
    directory = Path(str(output).replace('/mnt/c/', 'C:/'))
    owner = directory / 'worker-owner.json'
    if not owner.exists():
        return
    identity = read(owner)
    code = """import json,os,signal,pathlib,sys
o=json.loads(sys.argv[1]);p=pathlib.Path('/proc')/str(o['pid'])
if p.exists():
 ticks=(p/'stat').read_text().split(')',1)[1].split()[19]
 if ticks!=o['start_ticks']:raise RuntimeError('OWNED_PID_REUSED')
 os.killpg(o['pid'],signal.SIGTERM)
"""
    subprocess.run(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', CFG['linux_python'], '-c', code,
                    json.dumps(identity)], capture_output=True, timeout=15, check=True)


def gpu():
    r = subprocess.run(['nvidia-smi', '--query-gpu=memory.used,memory.free,memory.total',
                        '--format=csv,noheader,nounits'], capture_output=True, text=True, check=True, timeout=10)
    values = [int(x.strip()) for x in r.stdout.strip().split(',')]
    p = subprocess.run(['nvidia-smi', '--query-compute-apps=pid,process_name,used_gpu_memory',
                        '--format=csv,noheader'], capture_output=True, text=True, timeout=10)
    return {'used_MiB': values[0], 'free_MiB': values[1], 'total_MiB': values[2],
            'compute_owner_table': p.stdout.strip(), 'at_utc': utc()}


class Server:
    def __init__(self, slots, mtp, output, deadline):
        self.slots, self.mtp, self.output = slots, mtp, Path(output)
        self.deadline = deadline
        self.process, self.peak, self.monitor = None, 0, None
        self.stop_monitor = threading.Event()
        self.url = f"http://127.0.0.1:{CFG['port']}"

    def start(self):
        self.output.mkdir(parents=True, exist_ok=False)
        with socket.socket() as sock:
            if sock.connect_ex(('127.0.0.1', CFG['port'])) == 0:
                raise RuntimeError('MODEL_PORT_ALREADY_OWNED')
        command = [str(ROOT / CFG['server']), '-m', str(ROOT / CFG['model']), '--alias', 'gemma-4-31b-it-qat-w4a16-ct',
                   '--host', '127.0.0.1', '--port', str(CFG['port']), '-ngl', 'all', '--fit', 'off',
                   '-c', str(self.slots * CFG['context_per_slot']), '-np', str(self.slots),
                   '-fa', 'on', '-ctk', 'f16', '-ctv', 'f16', '-b', '1024', '-ub', '256',
                   '-t', '8', '-tb', '8', '--jinja', '--no-webui', '--no-context-shift',
                   '--reasoning-budget', '4096', '--cache-ram', '2048', '--perf']
        if self.mtp:
            command += ['--model-draft', str(ROOT / CFG['draft']), '--spec-type', 'draft-mtp',
                        '--spec-draft-n-max', '3', '--spec-draft-ngl', 'all']
        else:
            command += ['--spec-type', 'none']
        self.baseline = gpu()
        self.start_time = time.monotonic()
        self.log = (self.output / 'server.log').open('w', encoding='utf-8')
        self.process = subprocess.Popen(command, stdout=self.log, stderr=subprocess.STDOUT,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
        save(self.output / 'owner.json', {'pid': self.process.pid, 'command': command,
             'label': LABEL, 'baseline': self.baseline, 'started_utc': utc()})
        def monitor():
            while not self.stop_monitor.wait(1):
                try:
                    self.peak = max(self.peak, gpu()['used_MiB'])
                except Exception:
                    pass
        self.monitor = threading.Thread(target=monitor, daemon=True)
        self.monitor.start()
        while time.monotonic() < min(self.deadline, self.start_time + 600):
            if self.process.poll() is not None:
                self.log.flush()
                tail = (self.output / 'server.log').read_text(errors='replace')[-6000:]
                memory = any(x in tail.lower() for x in ['out of memory', 'cuda error: out of memory', 'failed to allocate'])
                raise RuntimeError(('CAPACITY_MEMORY' if memory else 'SERVER_CRASH') + ':' + tail[-1800:])
            try:
                health = request(self.url + '/health', timeout=2)
                if health.get('status') == 'ok':
                    slots = request(self.url + '/slots')
                    if len(slots) != self.slots or any(s.get('n_ctx') != CFG['context_per_slot'] for s in slots):
                        raise RuntimeError('SLOT_CONTEXT_MISMATCH:' + json.dumps(slots))
                    save(self.output / 'readiness.json', {'label': LABEL, 'slots': slots, 'props': request(self.url + '/props'),
                         'wall_seconds': time.monotonic() - self.start_time, 'baseline': self.baseline,
                         'observed_peak_MiB': self.peak, 'MTP': self.mtp})
                    return
            except (OSError, urllib.error.URLError, TimeoutError):
                pass
            time.sleep(1)
        raise RuntimeError('SERVER_INITIALIZATION_BUDGET_CAP')

    def close(self):
        self.stop_monitor.set()
        if self.monitor:
            self.monitor.join(timeout=12)
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        if hasattr(self, 'log'):
            self.log.close()
        save(self.output / 'cleanup.json', {'label': LABEL, 'owned_server_stopped': not self.process or self.process.poll() is not None,
             'observed_peak_MiB': self.peak, 'slots': self.slots, 'MTP': self.mtp, 'at_utc': utc()})


def capacity(output, deadline):
    rows, best = [], 0
    for slots in range(1, CFG['capacity_slot_ceiling'] + 1):
        server = Server(slots, True, output / f'capacity-{slots}', deadline)
        try:
            server.start()
            # Concurrent requests prove slot operation; startup establishes allocated context.
            body = {'model': 'gemma-4-31b-it-qat-w4a16-ct', 'messages': [{'role': 'user', 'content': 'Return the integer 7.'}],
                    'temperature': 0.2, 'top_p': 0.95, 'top_k': 64, 'max_tokens': 32,
                    'cache_prompt': True, 'reasoning_budget_tokens': 4096, 'seed': 17}
            with cf.ThreadPoolExecutor(max_workers=slots) as pool:
                responses = list(pool.map(lambda _: request(server.url + '/v1/chat/completions', body, 120), range(slots)))
            assert all(r.get('choices') for r in responses)
            best = slots
            rows.append({'slots': slots, 'outcome': 'READY', 'context_each': CFG['context_per_slot'],
                         'peak_MiB': server.peak, 'wall_seconds': time.monotonic() - server.start_time})
        except Exception as exc:
            rows.append({'slots': slots, 'outcome': 'ERROR', 'error': str(exc), 'peak_MiB': server.peak})
            if str(exc).startswith('CAPACITY_MEMORY') and best:
                break
            raise
        finally:
            server.close()
            save(output / 'capacity.json', {'label': LABEL, **engine_probe_metadata(HERE / CFG['probe_bundle']),
                 'attempts': rows, 'max_measured_slots': best,
                 'slot_ceiling': CFG['capacity_slot_ceiling'], 'maximum_established': bool(rows and rows[-1]['outcome'] == 'ERROR'),
                 'context_each': CFG['context_per_slot'], 'KV': 'f16',
                 'limitation': 'Startup allocation and simultaneous short generation, not full-context stress'} )
    return best


def linux_json(path):
    code = 'import json,pathlib,sys;print(pathlib.Path(sys.argv[1]).read_text())'
    r = subprocess.run(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', CFG['linux_python'], '-c', code, str(path)],
                       capture_output=True, text=True, encoding='utf-8', check=True, timeout=15)
    return json.loads(r.stdout)


def freeze(output, queue, panel):
    files = list(HERE.glob('*.py')) + [HERE / 'config.json']
    files += list((HERE / 'B00').rglob('*')) + list((HERE / 'PROBE-tier0').rglob('*'))
    files += [ROOT / CFG[k] for k in ['server', 'model', 'draft']]
    files += list((ROOT / CFG['server']).parent.glob('*.dll'))
    contract = Path(CFG['contract_root'])
    files += [contract / 'isolated_b00_runtime.py', contract / 'source_binding.py',
              contract / 'pinned/wheels/swegemma-0.2.7-py3-none-any.whl',
              contract / 'pinned/runtime-assets/adk_submission-0.2.12-py3-none-any.whl']
    files += [ROOT / 'eval/fast-tier/amended-20261006-174243-718b19/qualified-panel-manifest.json',
              ROOT / 'eval/fast-tier/amended-20261006-174243-718b19/frozen-batch.json',
              ROOT / 'eval/fast-tier/batch2-preparation-20261007/batch1-budget-adjudication.json']
    for variant in queue:
        files.extend(Path(variant['submission']).rglob('*'))
    records = [{'path': str(p.resolve()), 'sha256': sha(p), 'bytes': p.stat().st_size,
                'mtime_ns': p.stat().st_mtime_ns} for p in files if p.is_file()]
    snapshot = {'label': LABEL, 'created_utc': utc(), 'files': records, 'config': CFG,
                'panel': panel, 'variants': queue, 'freeze_scope': 'ONE_BATCH',
                'deviations': ['Q4_0 GGUF instead of hosted CT W4A16', 'llama.cpp instead of hosted vLLM',
                  'MTP and slots selected by three-task measured throughput', 'prefix prompt caching ON', 'local isolated task containers',
                  'Every episode reads its candidate eval_config.yaml; hosted overrides/clamping UNKNOWN'],
                'stop_policy': ['TIER0_FAILURE', 'EPISODE_PLUMBING', 'RUNNER_CLASSIFICATION_ERROR', 'FROZEN_FILE_CHANGE', 'BUDGET_CAP'],
                'parallel_probe_policy': 'Slot-count, draft-load and speculative-decoding failures are FALLBACK events; no upgrades.',
                'halfway_policy': 'Record 10-point halfway deficit; amendment removes performance-based batch stop.',
                'no_kaggle_submission': True}
    save(output / 'frozen-batch.json', snapshot)
    return snapshot


def qualify(output, batch_id, deadline):
    inventory = linux_json(CFG['data_dir'] + '/panel-manifest.json')
    save(output / 'panel-manifest.json', {**inventory, 'status': 'NOT_RUN', 'completed_controls': 0})
    rows = []
    for task in inventory['tasks']:
        if time.monotonic() + 660 > deadline:
            raise RuntimeError('BATCH_BUDGET_CAP_DURING_QUALIFICATION')
        import shutil
        if shutil.disk_usage(ROOT).free < CFG['disk_free_reserve_GiB'] * 1024**3:
            raise RuntimeError('DISK_BUDGET_CAP_30_GiB_HOST_RESERVE')
        tid = task['instance_id']
        print(f"{LABEL} qualification {len(rows) + 1}/225 {tid}", flush=True)
        binding = bridge('prepare', {'instance_id': tid, 'batch_id': batch_id}, timeout=min(1800, deadline - time.monotonic()))
        conditions = {}
        for condition in ['gold', 'empty']:
            folder = output / tid / condition
            conditions[condition] = bridge('grade', {'tid': tid, 'condition': condition,
                'output': linux_path(folder), 'batch_id': batch_id}, timeout=660)
        gold, empty = conditions['gold'], conditions['empty']
        valid = (gold['status'] == 'PASS' and empty['status'] == 'FAIL'
                 and gold['missing_required_count'] == empty['missing_required_count'] == 0
                 and all(s == 'PASSED' for s in gold['required_f2p_statuses'] + gold['required_p2p_statuses'])
                 and all(s == 'FAILED' for s in empty['required_f2p_statuses'])
                 and all(s == 'PASSED' for s in empty['required_p2p_statuses']))
        rows.append({**task, 'qualification': 'QUALIFIED' if valid else 'CONTROL_REJECTED',
                     'validation_eligible': valid and tid not in BURNED,
                     'conditions': conditions, 'binding': {k: binding[k] for k in
                         ['image_id', 'registry_digests', 'source_sha256', 'control_sha256', 'source_tree']}})
        save(output / 'panel-manifest.json', {**inventory, 'tasks': rows, 'status': 'IN_PROGRESS', 'completed_controls': len(rows) * 2})
    panel = {**inventory, 'tasks': rows, 'status': 'COMPLETE', 'completed_controls': 450,
             'qualified_count': sum(r['qualification'] == 'QUALIFIED' for r in rows),
             'validation_eligible_count': sum(r['validation_eligible'] for r in rows)}
    save(output / 'panel-manifest.json', panel)
    return panel


def run_one(task, seed, variant, server, output, batch_id, deadline):
    if getattr(server, 'stop_event', threading.Event()).is_set():
        raise RuntimeError('BATCH_STOP_EVENT')
    episode_role = 'PROBE' if variant['name'].startswith('PROBE-') else 'THROUGHPUT_CANDIDATE_BUDGET' if 'throughput' in output.parts else 'BASELINE' if variant['name'] == 'B00' else 'VARIANT_COMPARISON'
    budgets = load_bundle_budgets(variant['submission'], episode_role)
    remaining = deadline - time.monotonic()
    minutes = budgets['max_time_minutes']
    # Independent bridge deadline includes setup; it never rewrites agent budgets.
    bridge_timeout = math.ceil(minutes * 60) + 300 if minutes is not None else math.floor(remaining - 660)
    if bridge_timeout <= 0 or bridge_timeout + 660 > remaining:
        raise RuntimeError('BATCH_BUDGET_CAP_BEFORE_EPISODE')
    folder = output / variant['name'] / task['instance_id'] / str(seed)
    settings = {'instance_id': task['instance_id'], 'seed': seed, 'submission': linux_path(variant['submission']),
                'episode_role': episode_role,
                'expected_binding': task.get('binding'),
                'endpoint': 'http://127.0.0.1:18342/v1', 'output': linux_path(folder / 'solver'), 'batch_id': batch_id}
    started = time.monotonic()
    result = bridge('episode', settings, timeout=bridge_timeout, allow_error=True)
    validate_solver_receipt(result)
    grade = bridge('grade', {'tid': task['instance_id'], 'condition': 'candidate', 'output': linux_path(folder / 'grader'),
                  'batch_id': batch_id, 'patch_path': linux_path(folder / 'solver/returned.patch')}, timeout=660)
    row = {**result, 'variant': variant['name'], 'status': grade['status'], 'resolved': grade['resolved'],
           'wall_seconds': time.monotonic() - started, 'grader': grade}
    save(folder / 'episode.json', row)
    return row


def schedule(tasks, variant, server, output, batch_id, deadline, baseline=None):
    """Task order is frozen before outcomes; no retry or loss imputation."""
    jobs = [(task, seed) for task in tasks for seed in CFG['seeds']]
    halves = [jobs] if baseline is None else [jobs[:((len(tasks) + 1) // 2) * len(CFG['seeds'])], jobs[((len(tasks) + 1) // 2) * len(CFG['seeds']):]]
    rows = []
    for half_index, half in enumerate(halves):
        with cf.ThreadPoolExecutor(max_workers=server.slots) as pool:
            jobs_iter = iter(half)
            pending = set()
            def add_next():
                item = next(jobs_iter, None)
                if item is not None:
                    task, seed = item
                    pending.add(pool.submit(run_one, task, seed, variant, server, output, batch_id, deadline))
            for _ in range(server.slots):
                add_next()
            while pending:
                if getattr(server, 'stop_event', threading.Event()).is_set():
                    for future in pending:
                        future.cancel()
                    server.close()
                    bridge_cleanup(output, batch_id)
                    raise RuntimeError('BATCH_STOP_EVENT')
                done, pending = cf.wait(pending, timeout=2, return_when=cf.FIRST_COMPLETED)
                try:
                    for future in done:
                        rows.append(future.result())
                        save(output / (variant['name'] + '-episodes.json'), rows)
                        print(f"{LABEL} {variant['name']} {len(rows)}/{len(jobs)} {rows[-1]['instance_id']} seed={rows[-1]['seed']} {rows[-1]['status']}", flush=True)
                        add_next()
                except Exception:
                    for future in pending:
                        future.cancel()
                    server.close()
                    raise
        if baseline is not None and half_index == 0:
            keys = {(r['instance_id'], r['seed']) for r in rows}
            comparison = paired([r for r in baseline if (r['instance_id'], r['seed']) in keys], rows)
            stop = False
            save(output / (variant['name'] + '-halfway.json'), {'predeclared_margin': CFG['halfway_deficit_margin'],
                 'early_stop': stop, 'comparison': comparison})
            if stop:
                break
    return rows


def parity(tasks, slots, output, deadline, batch_id, snapshot):
    fingerprint = {r['path']: r['sha256'] for r in snapshot['files']
                   if r['path'].endswith(('.exe', '.dll'))}
    key = __import__('hashlib').sha256(json.dumps(fingerprint, sort_keys=True).encode()).hexdigest()
    cache = ROOT / 'eval/fast-tier/mtp-parity' / (key + '.json')
    if cache.exists():
        receipt = read(cache)
        assert receipt['status'] == 'COMPLETE' and receipt['runtime_fingerprint'] == fingerprint
        save(output / 'mtp-parity.json', receipt)
        return
    picked = tasks[:3]
    assert len(picked) == 3, 'THREE_QUALIFIED_TASKS_REQUIRED_FOR_MTP_PARITY'
    arms = {}
    b00 = {'name': 'B00', 'submission': str(HERE / 'B00')}
    for mtp in [True, False]:
        arm = 'MTP_ON' if mtp else 'MTP_OFF'
        server = Server(slots, mtp, output / arm / 'server', deadline)
        try:
            server.start()
            arms[arm] = schedule(picked, b00, server, output / arm, batch_id, deadline)
        finally:
            server.close()
    off = {(r['instance_id'], r['seed']): r for r in arms['MTP_OFF']}
    differences = [{'instance_id': r['instance_id'], 'seed': r['seed'],
                     'patch_differs': r['returned_patch_sha256'] != off[(r['instance_id'], r['seed'])]['returned_patch_sha256'],
                     'outcome_differs': r['resolved'] != off[(r['instance_id'], r['seed'])]['resolved']}
                   for r in arms['MTP_ON']]
    receipt = {'label': LABEL, 'status': 'COMPLETE', 'runtime_fingerprint': fingerprint,
               'tasks': [t['instance_id'] for t in picked], 'seeds': CFG['seeds'], 'pairs': differences,
               'outcomes_differ': any(r['outcome_differs'] for r in differences),
               'patches_differ': any(r['patch_differs'] for r in differences),
               'scope': 'One-time 3 tasks x 2 seeds, not broad equivalence proof', 'arms': arms}
    save(output / 'mtp-parity.json', receipt)
    save(cache, receipt)


def batch(args):
    started = time.monotonic()
    deadline = started + args.hours * 3600
    batch_id = 'b00-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    output = ROOT / 'eval/fast-tier' / batch_id
    output.mkdir(parents=True, exist_ok=False)
    queue = read(args.queue) if args.queue else []
    assert isinstance(queue, list) and len({v['name'] for v in queue}) == len(queue)
    for v in queue:
        assert v['name'] != 'B00' and set(v) == {'name', 'submission'}
        v['submission'] = str(Path(v['submission']).resolve())
        load_bundle_budgets(v['submission'])  # Ordinary comparison queues reject PROBE bundles.
    report = {'label': LABEL, 'batch_id': batch_id, 'started_utc': utc(), 'budget_hours': args.hours,
              'status': 'PREPARING', 'completed_stages': [], 'episodes': [], 'no_submission': True}
    server = None
    try:
        # Tier 0 reads synthetic configs, not historical model-response fixtures.
        tier0 = bridge('tier0', {'output': linux_path(output / 'tier0')}, timeout=120)
        assert tier0['status'] == 'PASS', 'TIER0_PLUMBING_FAILURE'
        report['tier0'] = tier0
        report['completed_stages'].append('TIER0')
        report['compile_preflight'] = bridge('preflight', {}, timeout=120)
        save(output / 'compile-preflight.json', report['compile_preflight'])
        report['dataset'] = bridge('dataset', {}, timeout=120)
        inventory = linux_json(CFG['data_dir'] + '/panel-manifest.json')
        save(output / 'panel-manifest.json', inventory)
        snapshot = freeze(output, queue, inventory)
        report['freeze_sha256'] = sha(output / 'frozen-batch.json')
        slots = capacity(output / 'capacity', deadline)
        report['max_parallel_slots'] = slots
        report['completed_stages'].append('CAPACITY')
        panel = qualify(output / 'qualification', batch_id, deadline)
        report['completed_stages'].append('QUALIFICATION_225')
        tasks = sorted([t for t in panel['tasks'] if t['validation_eligible']], key=lambda t: t['instance_id'])
        parity(tasks, slots, output / 'parity', deadline, batch_id, snapshot)
        report['completed_stages'].append('MTP_PARITY')
        server = Server(slots, True, output / 'baseline/server', deadline)
        server.start()
        baseline_started = time.monotonic()
        baseline = schedule(tasks, {'name': 'B00', 'submission': str(HERE / 'B00')}, server,
                            output / 'baseline', batch_id, deadline)
        report['episodes'] = baseline
        report['baseline_wall_seconds'] = time.monotonic() - baseline_started
        report['baseline_throughput'] = throughput(baseline, report['baseline_wall_seconds'])
        report['baseline_episodes_per_hour'] = report['baseline_throughput']['completed_episodes_per_hour']
        classification = tags(baseline, CFG['seeds'])
        save(output / 'baseline/task-tags.json', classification)
        core = [t for t in tasks if classification[t['instance_id']] == 'SOMETIMES']
        save(output / 'core-panel.json', {'label': LABEL, 'tasks': [t['instance_id'] for t in core],
             'selection': 'SOMETIMES under exactly two B00 runs; exploratory training/dev panel, not disjoint validation',
             'burned_excluded': BURNED})
        report['completed_stages'].append('B00_TWO_BASELINES')
        comparisons = {}
        for variant in queue:
            if not core:
                comparisons[variant['name']] = {'status': 'EMPTY_DISCRIMINATIVE_PANEL'}
                continue
            rows = schedule(core, variant, server, output / 'variants', batch_id, deadline, baseline)
            keys = {(r['instance_id'], r['seed']) for r in rows}
            comparisons[variant['name']] = paired([r for r in baseline if (r['instance_id'], r['seed']) in keys], rows)
            comparisons[variant['name']]['guardrails'] = guardrails(rows)
        report.update(status='COMPLETE', comparisons=comparisons, task_tags=classification,
                      core_panel_size=len(core), guardrails=guardrails(baseline))
    except Exception as exc:
        report.update(status='STOPPED', exact_blocker=str(exc))
        print(f"{LABEL} STOP: {exc}", flush=True)
    finally:
        if server:
            server.close()
        # Retain partial rows when a crash stops schedule before it returns.
        if not report['episodes'] and (output / 'baseline/B00-episodes.json').exists():
            report['episodes'] = read(output / 'baseline/B00-episodes.json')
        report['wall_seconds'] = time.monotonic() - started
        report['throughput'] = throughput(report['episodes'], report['wall_seconds'])
        report['episodes_per_hour'] = report['throughput']['completed_episodes_per_hour']
        report['cleanup'] = bridge_cleanup(output, batch_id)
        if (output / 'frozen-batch.json').exists():
            frozen = read(output / 'frozen-batch.json')
            report['frozen_files_unchanged'] = all(sha(r['path']) == r['sha256'] for r in frozen['files'])
        calibration(ROOT / 'eval/fast-tier/calibration.csv')
        save(output / 'batch-report.json', report)
        write_report(output, report)
        print(json.dumps({'report': str(output / 'batch-report.md'), 'status': report['status'],
                          'completed_stages': report['completed_stages'], 'exact_blocker': report.get('exact_blocker')}), flush=True)
    return 0 if report['status'] == 'COMPLETE' else 1


def bridge_cleanup(output, batch_id):
    # Exact owner files, never global Docker pruning or blanket process termination.
    owner_paths = list(output.rglob('worker-owner.json'))
    for owner in owner_paths:
        cleanup_worker(linux_path(owner.parent))
    code = """import json,pathlib,sys,docker
root=pathlib.Path(sys.argv[1]);cl=docker.from_env();ids=[]
for p in root.rglob('owned-container.json'):
 d=json.loads(p.read_text());ids.append(d['container_id'])
for cid in ids:
 try:c=cl.containers.get(cid);c.remove(force=True)
 except docker.errors.NotFound:pass
remaining=[cid for cid in ids if cl.containers.list(all=True,filters={'id':cid})]
print(json.dumps({'owned_ids_remaining':remaining,'cleanup_verified':not remaining,'retained_files':True}));cl.close()
"""
    r = subprocess.run(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', CFG['linux_python'], '-c', code, linux_path(output)],
                       capture_output=True, text=True, encoding='utf-8', timeout=60)
    return json.loads(r.stdout) if r.returncode == 0 else {'cleanup_verified': False, 'error': r.stderr[-1000:]}


def write_report(output, report):
    rows = report.get('episodes', [])
    valid = [r for r in rows if r.get('status') in ['PASS', 'FAIL']]
    rates = sum(bool(r.get('resolved')) for r in valid) / len(valid) if valid else None
    text = f"# {LABEL} first B00 baseline batch\n\nStatus: {report['status']}.\n\n"
    text += f"Completed: {', '.join(report['completed_stages']) or 'none'}.\n\n"
    if report.get('exact_blocker'):
        text += f"Exact blocker: `{report['exact_blocker']}`\n\n"
    text += '| Variant | Episodes | Resolved | Rate | Paired delta | Discordants | Exact McNemar p |\n|---|---:|---:|---:|---:|---:|---:|\n'
    text += f"| B00 | {len(rows)} | {sum(bool(r.get('resolved')) for r in rows)} | {rates if rates is not None else 'NOT_RUN'} | — | — | — |\n"
    for name, value in report.get('comparisons', {}).items():
        text += f"| {name} | {value.get('complete_pairs', 0)} | {value.get('variant_resolved', 'NOT_RUN')} | — | {value.get('paired_delta', 'UNKNOWN')} | {value.get('discordant_pairs', 'UNKNOWN')} | {value.get('exact_McNemar_p', 'UNKNOWN')} |\n"
    text += f"\nElapsed: {report['wall_seconds']:.2f} seconds. Episodes/hour: {report.get('episodes_per_hour') or 'NOT_MEASURED'}.\n\n"
    text += f"Cleanup: {json.dumps(report['cleanup'])}. Frozen files unchanged: {report.get('frozen_files_unchanged', 'NOT_FROZEN')}.\n\n"
    text += 'These local dev outcomes do not establish hosted lift. No Kaggle submission occurred.\n'
    (output / 'batch-report.md').write_text(text, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Fast local Gemma proxy tier — no Kaggle submission path')
    parser.add_argument('command', choices=['tier0', 'dataset', 'batch', 'calibration-append'])
    parser.add_argument('--hours', type=float, default=CFG['budget_hours'])
    parser.add_argument('--budget-origin', help='Explicit ISO UTC origin for a separately authorized batch; default preserves the first 12-hour window')
    parser.add_argument('--queue', type=Path)
    parser.add_argument('--submission-receipt', type=Path)
    parser.add_argument('--authorize-batch3-plan', help='Exact SHA-256 of the owner-authorized Batch 3 plan; required only for a future batch launch')
    args = parser.parse_args()
    if args.command == 'tier0':
        output = ROOT / 'eval/fast-tier' / ('tier0-' + time.strftime('%Y%m%d-%H%M%S'))
        print(json.dumps(bridge('tier0', {'output': linux_path(output)}, timeout=120), indent=2))
        return 0
    if args.command == 'dataset':
        print(json.dumps(bridge('dataset', {}, timeout=120), indent=2))
        return 0
    if args.command == 'calibration-append':
        assert args.submission_receipt, 'EXPLICIT_SUBMISSION_RECEIPT_REQUIRED'
        calibration(ROOT / 'eval/fast-tier/calibration.csv', read(args.submission_receipt))
        return 0
    assert args.hours > 0
    from amended import batch as amended_batch
    return amended_batch(args)


if __name__ == '__main__':
    raise SystemExit(main())
