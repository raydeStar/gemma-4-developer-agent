"""Repeat gold/empty controls in rebuilt environments; no model imports or calls.

The official bench's patch worker owns grading. This wrapper supplies only the
already-admitted training task, preserves JUnit evidence and bounds child work.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET

from onpolicy_environments import inspect_pool, inside, sha
from onpolicy_campaign import stop_process


def audit_task(output, iid):
    reasons, details = [], []
    for repetition in (1, 2):
        folder = Path(output) / f'repeat-{repetition}'
        try:
            summary = json.loads((folder / 'summary.json').read_text())
            rows = summary['runs']
            if len(rows) != 2 or {(r['task'], r['bundle']) for r in rows} != {(iid, 'gold'), (iid, 'empty')}:
                raise ValueError('Wrong control denominator')
            for row in rows:
                arm = row['bundle']
                cases = ET.parse(folder / iid / arm / 'junit.xml').getroot().findall('.//testcase')
                skipped = sum(c.find('skipped') is not None for c in cases)
                errors = sum(c.find('error') is not None for c in cases)
                failures = sum(c.find('failure') is not None for c in cases)
                passed = (len(cases) > skipped and errors == 0 and not row.get('exception')
                          and not row.get('error_message') and not row.get('skipped')
                          and row.get('resolved') is (arm == 'gold')
                          and row.get('test_exit_code') == (0 if arm == 'gold' else 1)
                          and (failures == 0 if arm == 'gold' else failures > 0)
                          and 0 < row.get('wall_seconds', 0) < 300)
                details.append({'repetition': repetition, 'arm': arm, 'pass': passed,
                                'tests': len(cases), 'skipped': skipped, 'errors': errors, 'failures': failures})
                if not passed:
                    reasons.append(f'{arm}-{repetition}: verifier/JUnit/time gate failed')
        except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as error:
            reasons.append(f'repeat-{repetition}: {type(error).__name__}: {error}')
    return {'task': iid, 'PASS': not reasons and len(details) == 4, 'details': details, 'reasons': reasons}


def worker(request):
    route, row = request['route'], request['task']
    if Path(sys.prefix).resolve() != Path(route['environment_root']).resolve():
        raise ValueError('Control interpreter differs from prepared task environment')
    if (sha(route['tasks_path']) != row['tasks_sha256']
            or sha(route['snapshot_path']) != row['snapshot_sha256']
            or sha(request['bench_module']) != request['bench_module_sha256']):
        raise ValueError('Prepared control input changed')
    from heldout_exclusions import is_heldout
    if row['status'] != 'kept' or is_heldout(row):
        raise ValueError('Unadmitted control input')
    spec = importlib.util.spec_from_file_location('onpolicy_control_bench', request['bench_module'])
    bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
    output = Path(request['output'])
    data = output / 'task-view'; data.mkdir()
    (data / 'tasks.jsonl').symlink_to(Path(route['tasks_path']).resolve())
    (data / 'snapshots').mkdir()
    (data / 'snapshots' / (row['instance_id'] + '.tgz')).symlink_to(Path(route['snapshot_path']).resolve())
    os.environ.update(CUDA_VISIBLE_DEVICES='', OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true',
                      OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MPLBACKEND='Agg')
    for repetition in (1, 2):
        bench.patch_worker({'tasks': [row['instance_id']], 'sandbox_root': str(output / 'sandboxes')},
                           data, output / f'repeat-{repetition}')
    report = audit_task(output, row['instance_id'])
    (output / 'audit.json').write_text(json.dumps(report, indent=2))
    print(json.dumps({'task': row['instance_id'], 'PASS': report['PASS'], 'model_calls': 0}), flush=True)
    print('Four controls, one verdict; no honorary passes.', flush=True)
    return 0 if report['PASS'] else 1


def run(data, environments, bench_module, output, *, max_seconds=21600, parallel=2):
    if os.name != 'posix' or type(parallel) is not int or parallel not in (1, 2):
        raise ValueError('Remote controls require Linux with one or two workers')
    if not 0 < max_seconds <= 21600:
        raise ValueError('CPU control cap must be positive and at most six hours')
    manifest, _ = inspect_pool(data)
    prepared = json.loads(Path(environments).read_text())
    if (prepared['pool_manifest_sha256'] != sha(Path(data) / 'manifest.json')
            or prepared['bench_module_sha256'] != sha(bench_module)
            or set(prepared['routes']) != {r['instance_id'] for r in manifest['roster']}):
        raise ValueError('Environment routes differ from the frozen pool or grader')
    isolation = subprocess.run(['unshare', '-Urn', 'true'], capture_output=True)
    if isolation.returncode:
        raise RuntimeError('Offline controls require a working network namespace')
    output = Path(output).resolve(); output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic(); deadline = started + max_seconds
    stopped = threading.Event()
    active, active_lock = set(), threading.Lock()
    (output / 'plan.json').write_text(json.dumps({'tasks': [r['instance_id'] for r in manifest['roster']],
        'controls': ['gold-1', 'empty-1', 'gold-2', 'empty-2'], 'parallel': parallel,
        'max_seconds': max_seconds, 'task_process_seconds': 1200, 'network_isolation': True,
        'automatic_retries': 0, 'model_calls': 0}, indent=2))

    def one(row):
        iid = row['instance_id']
        if stopped.is_set() or time.monotonic() >= deadline:
            return {'task': iid, 'state': 'NOT_STARTED', 'PASS': False}
        destination = output / iid; destination.mkdir()
        route = prepared['routes'][iid]
        # Derive file routes from the admitted pool; recorded environment paths select only the interpreter.
        route = {**route, 'tasks_path': str(inside(data, row['tasks_path'])),
                 'snapshot_path': str(inside(data, row['snapshot_path']))}
        request = {'task': row, 'route': route, 'output': str(destination),
                   'bench_module': str(Path(bench_module).resolve()), 'bench_module_sha256': sha(bench_module)}
        request_path = destination / 'request.json'; request_path.write_text(json.dumps(request, indent=2))
        with (destination / 'console.log').open('x') as log:
            command = ['unshare', '-Urn', route['python'], str(Path(__file__).resolve()), '--worker', str(request_path)]
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            with active_lock:
                active.add(process)
            try:
                code = process.wait(timeout=max(.01, min(1200, deadline - time.monotonic())))
            except subprocess.TimeoutExpired:
                stop_process(process); stopped.set()
                return {'task': iid, 'state': 'INCOMPLETE_DEADLINE', 'PASS': False}
            finally:
                with active_lock:
                    active.discard(process)
        report = audit_task(destination, iid)
        report.update(state='CONTROLS_PASSED' if report['PASS'] and code == 0 else 'CONTROL_FAILURE', returncode=code)
        report['PASS'] = report['PASS'] and code == 0
        (destination / 'audit.json').write_text(json.dumps(report, indent=2))
        if not report['PASS']:
            stopped.set()
        return report

    results = []
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        futures = {pool.submit(one, row): row['instance_id'] for row in manifest['roster']}
        try:
            for future in as_completed(futures):
                try:
                    report = future.result()
                except Exception as error:
                    stopped.set()
                    report = {'task': futures[future], 'state': 'INFRASTRUCTURE_ERROR', 'PASS': False,
                              'error': type(error).__name__ + ': ' + str(error)}
                results.append(report)
                with (output / 'results.jsonl').open('a') as stream:
                    stream.write(json.dumps(report) + '\n'); stream.flush(); os.fsync(stream.fileno())
                print(json.dumps({'returned': len(results), 'passed': sum(r['PASS'] for r in results),
                                  'scheduled': len(manifest['roster'])}), flush=True)
        except BaseException:
            stopped.set()
            with active_lock:
                for process in list(active):
                    stop_process(process)
            raise
    result = {'PASS': len(results) == len(manifest['roster']) and all(r['PASS'] for r in results),
              'tasks': len(manifest['roster']), 'results': results, 'model_calls': 0,
              'network_isolation': True, 'wall_seconds': time.monotonic() - started,
              'generation_admission': False}
    (output / 'summary.json').write_text(json.dumps(result, indent=2))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker', type=Path)
    for option in ('data', 'environments', 'bench-module', 'output'):
        parser.add_argument('--' + option, type=Path)
    parser.add_argument('--max-seconds', type=int, default=21600)
    parser.add_argument('--parallel', type=int, default=2)
    args = parser.parse_args()
    if args.worker:
        raise SystemExit(worker(json.loads(args.worker.read_text())))
    if not all((args.data, args.environments, args.bench_module, args.output)):
        parser.error('data, environments, bench-module and output are required')
    result = run(args.data, args.environments, args.bench_module, args.output,
                 max_seconds=args.max_seconds, parallel=args.parallel)
    raise SystemExit(0 if result['PASS'] else 1)
