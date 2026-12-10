"""Owner-authorized C/D checks only. This entry point cannot launch a batch or upload."""
import concurrent.futures as cf
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

from common import BURNED, HERE, ROOT, linux_path, read, save, sha, utc
from runner import Server, bridge, bridge_cleanup, run_one
from relay_owner import Relay
from amended import classify_controls

OUTPUT = ROOT / 'eval/fast-tier/batch3-preparation-20261007'
PRIOR = ROOT / 'eval/fast-tier/batch2-20261006-183131-c2d152'

def frozen_check(snapshot):
    for item in snapshot['files']:
        if sha(item['path']) != item['sha256']:
            raise RuntimeError('FROZEN_FILE_CHANGE:' + item['path'])

def metrics(row, episode_dir, relay_dir):
    calls = [read(p) for p in (episode_dir / 'solver/requests').glob('*-metrics.json')]
    wall = sum(r['request_seconds'] for r in calls)
    completion = sum(r['usage'].get('completion_tokens', 0) for r in calls)
    prompt = sum(r['usage'].get('prompt_tokens', 0) for r in calls)
    times = [read(p) for p in (relay_dir / 'metrics').glob('*.json')]
    # Raw llama.cpp timing metadata can disappear through LiteLLM; relay retains only timings/counts.
    ids = {read(p).get('id') for p in (episode_dir / 'solver/requests').glob('*-response.json')}
    times = [x for x in times if x.get('response_id') in ids]
    return {'completed_model_calls': len(calls), 'prompt_tokens': prompt, 'completion_tokens': completion,
            'model_request_seconds': wall, 'end_to_end_completion_tokens_per_second': completion / wall if wall else None,
            'episode_seconds_per_completed_turn': row['wall_seconds'] / row['turns'] if row['turns'] else None,
            'model_request_seconds_per_completed_turn': wall / row['turns'] if row['turns'] else None,
            'runtime_timings': [x['timings'] for x in times if x.get('timings')],
            'token_scope': 'Runtime-reported completion tokens, including thinking; end-to-end rate includes prefill. Decode-only rate only when runtime timing metadata is present.'}

def main():
    assert len(sys.argv) == 2 and sys.argv[1] == '--authorized-preparation-checks', 'PREPARATION_ARGUMENT_REQUIRED'
    assert not (OUTPUT / 'checks-completion.json').exists(), 'CHECKS_ALREADY_CONSUMED; no automatic retries'
    snapshot = read(OUTPUT / 'preparation-frozen-final.json')
    frozen_check(snapshot)
    if shutil.disk_usage(ROOT).free < 30 * 1024**3:
        save(OUTPUT / 'checks-disk-blocked.json', {'status': 'BLOCKED', 'exact_blocker': 'DISK_TARGET_30_GiB_NOT_MET',
            'C_free_GiB': shutil.disk_usage(ROOT).free / 1024**3, 'C': 'NOT_RUN', 'D_regression': 'NOT_RUN', 'inference_calls': 0})
        return
    assert read(OUTPUT / 'tier0/receipt.json')['status'] == 'PASS', 'TIER0_FAILURE'
    panel = read(PRIOR / 'qualified-panel-manifest.json')
    tids = ['marshmallow-code__marshmallow-1164', 'marshmallow-code__marshmallow-1229', 'marshmallow-code__marshmallow-1252']
    tasks = [next(r for r in panel['tasks'] if r['instance_id'] == tid) for tid in tids]
    assert all(r['qualification'] == 'QUALIFIED' and r['instance_id'] not in BURNED for r in tasks), 'SMOKE_COHORT_MISMATCH'
    deadline = time.monotonic() + 4 * 3600
    batch_id = 'batch3-preparation-checks-20261007'
    results = {'started_utc': utc(), 'label': 'TIER1-PROXY', 'status': 'RUNNING', 'C': 'NOT_RUN', 'D_regression': 'NOT_RUN',
               'batch3_launched': False, 'smoke': [], 'regression': []}
    try:
        for name, slots, mtp, selected in [('MTP_ON_1', 1, True, tasks[:1]), ('MTP_OFF_3', 3, False, tasks)]:
            frozen_check(snapshot)
            if shutil.disk_usage(ROOT).free < 30 * 1024**3:
                raise RuntimeError('DISK_TARGET_30_GiB_NOT_MET')
            folder = OUTPUT / 'smoke' / name
            server = Server(slots, mtp, folder / 'server', deadline)
            relay = Relay(folder / 'relay', deadline)
            try:
                server.start()
                relay.start()
                print('TIER1-PROXY smoke ' + name + ': ready; the butler has opened only the scheduled doors.', flush=True)
                with cf.ThreadPoolExecutor(max_workers=slots) as pool:
                    rows = list(pool.map(lambda task: run_one(task, 17, {'name': 'B00', 'submission': str(HERE / 'B00')},
                        server, folder, batch_id, deadline), selected))
                for row in rows:
                    ep = folder / 'B00' / row['instance_id'] / '17'
                    measured = metrics(row, ep, folder / 'relay')
                    passed = row['turns'] >= 1 and row['tool_calls'] >= 1 and row.get('patch_kind') in ['SUBMITTED', 'RECOVERED', 'EMPTY']
                    passed = passed and row.get('status') in ['PASS', 'FAIL'] and row.get('termination_class') != 'TIME_BUDGET'
                    results['smoke'].append({'configuration': name, 'instance_id': row['instance_id'], 'seed': 17,
                        'criteria_passed': passed, 'turns': row['turns'], 'tool_calls': row['tool_calls'],
                        'patch_kind': row['patch_kind'], 'patch_bytes': row['patch_bytes'], 'patch_outcome': row['status'],
                        'termination_class': row['termination_class'], 'wall_seconds': row['wall_seconds'], 'metrics': measured,
                        'episode_receipt': str(ep / 'episode.json')})
                save(OUTPUT / 'smoke-progress.json', results)
                if not all(r['criteria_passed'] for r in results['smoke']):
                    raise RuntimeError('SMOKE_CRITERIA_FAILURE:' + name)
            finally:
                relay.close()
                server.close()
        results['C'] = 'PASS'
        print('TIER1-PROXY C smoke passed; starting only the eight-task gold/empty regression audit.', flush=True)
        for item in read(OUTPUT / 'regression-plan.json')['tasks']:
            frozen_check(snapshot)
            if time.monotonic() + 1500 > deadline:
                raise RuntimeError('PREPARATION_BUDGET_CAP')
            if shutil.disk_usage(ROOT).free < 30 * 1024**3:
                raise RuntimeError('DISK_TARGET_30_GiB_NOT_MET')
            tid = item['instance_id']
            folder = OUTPUT / 'regression' / tid
            binding = bridge('prepare', {'instance_id': tid, 'batch_id': batch_id,
                'output': linux_path(folder / 'prepare')}, timeout=1800, allow_error=True)
            if binding.get('status') == 'ERROR':
                results['regression'].append({**item, 'classification': 'PREPARATION_ERROR', 'error': binding})
                continue
            controls = {condition: bridge('grade', {'tid': tid, 'condition': condition, 'output': linux_path(folder / condition),
                'batch_id': batch_id}, timeout=660, allow_error=True) for condition in ['gold', 'empty']}
            classification = classify_controls(controls)
            results['regression'].append({**item, 'classification': classification, 'regression': classification != 'QUALIFIED',
                'controls': controls, 'burned_control_only': tid in BURNED})
            save(OUTPUT / 'regression-progress.json', results)
            print('CPU regression ' + tid + ': ' + classification + '; every receipt keeps its own hat.', flush=True)
        results['D_regression'] = 'PASS' if all(r['classification'] == 'QUALIFIED' for r in results['regression']) else 'FAIL'
        results['status'] = 'PREPARATION_CHECKS_PASS' if results['D_regression'] == 'PASS' else 'BLOCKED_REGRESSION'
        if results['D_regression'] == 'FAIL':
            results['exact_blocker'] = 'QUALIFICATION_REGRESSION; do not resume 225-task qualification until cause is fixed'
    except Exception as exc:
        results.update(status='STOPPED', exact_blocker=str(exc))
    finally:
        results['cleanup'] = bridge_cleanup(OUTPUT / 'smoke', batch_id)
        results['regression_cleanup'] = bridge_cleanup(OUTPUT / 'regression', batch_id)
        frozen_check(snapshot)
        results['frozen_files_unchanged'] = True
        results['finished_utc'] = utc()
        save(OUTPUT / 'checks-completion.json', results)
        print(json.dumps({k: results.get(k) for k in ['status', 'C', 'D_regression', 'exact_blocker', 'cleanup', 'regression_cleanup']}), flush=True)

if __name__ == '__main__':
    main()
