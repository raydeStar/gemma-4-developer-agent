"""M2 driver (runs in WSL): four scenarios, one attempt each, no retries; then the five M2 checks.

  S1 synth-pair     ParallelAgent bundle on the synthetic slug task (primary expected to submit)
  S2 synth-noedit   test-only primary that never edits, 4-min cap: second's handed-over patch must be graded
  S3 click_2397     ParallelAgent bundle on a real training task (dev-loop eligible)
  S4 werkzeug_2692  same, second real task
Env: M2_UPSTREAM (llama-server /v1/chat/completions URL), M2_KEY, M2_DEADLINE_EPOCH. --dry-run: schedule only.
"""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
POOL = ROOT / 'eval/lora-rft-20261016/pool'
ENVS = '/home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs'
OUT = HERE / 'run'
sys.path.insert(0, str(HERE))
from par_proxy import Proxy, overlap_seconds  # noqa: E402

SCENARIOS = [
    ('S1-synth-pair', 'synthetic', 'bundle-pair', 'click_2397'),
    ('S2-synth-noedit', 'synthetic', 'bundle-pair-noedit', 'click_2397'),
    ('S3-click_2397', 'click_2397', 'bundle-pair', 'click_2397'),
    ('S4-werkzeug_2692', 'werkzeug_2692', 'bundle-pair', 'werkzeug_2692'),
]


def task_data(iid):
    """Pool task row with the reference patch blanked (never read or shown)."""
    for line in (POOL / 'tasks.jsonl').read_bytes().splitlines():
        hit = re.search(rb'"instance_id"\s*:\s*"([^"\\]+)"', line)
        if hit and hit[1].decode() == iid:
            row = json.loads(line); row['patch'] = ''
            return row
    raise KeyError(iid)


def episode(name, task_id, bundle, env, upstream, key, deadline):
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=False)
    if task_id == 'synthetic':
        task = json.loads((HERE / 'fixture/task.json').read_text())
        snapshot, tasks_path = HERE / 'fixture/m2synth.tgz', HERE / 'fixture/task.json'
    else:
        task = task_data(task_id)
        snapshot, tasks_path = POOL / 'snapshots' / f'{task_id}.tgz', POOL / 'tasks.jsonl'
    if task_id == 'synthetic':
        # The harness locates snapshots as <snapshots_dir>/<instance_id>.tgz
        link = HERE / 'fixture' / (task['instance_id'] + '.tgz')
        if not link.exists():
            link.write_bytes(snapshot.read_bytes())
        snapshot = link
    proxy = Proxy(upstream, key, folder / 'transport')
    spec = {'task': task, 'scenario': name, 'out': str(folder / 'episode'), 'base_url': proxy.start(),
            'tasks_path': str(tasks_path), 'snapshot': str(snapshot), 'bundle': str(HERE / bundle),
            'sandbox_root': f'/tmp/m2-sprint0-20261024/{name}'}
    (folder / 'spec.json').write_text(json.dumps(spec))
    budget_min = 4 if 'noedit' in bundle else 8
    limit = min(deadline - time.time(), budget_min * 60 + 360)
    t0 = time.time()
    with (folder / 'console.log').open('w') as log:
        proc = subprocess.Popen([f'{ENVS}/{env}/bin/python', str(HERE / 'm2_episode.py'), str(folder / 'spec.json')],
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            proc.wait(timeout=max(1, limit))
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL); proc.wait()
    time.sleep(5)  # catch stragglers before closing the proxy
    proxy.close()
    return analyse(folder, proxy, proc.returncode, time.time() - t0)


def trace_facts(path):
    facts = {'steps_by_author': {}, 'tool_calls_by_author': {}, 'handover': None}
    if not path.exists():
        return facts
    steps = json.loads(path.read_text()).get('steps', [])
    for s in steps:
        if s.get('source') != 'agent':
            continue
        calls = s.get('tool_calls') or []
        author = ((calls[0].get('extra') or {}).get('author') if calls else None) or (s.get('extra') or {}).get('author') or '?'
        facts['steps_by_author'][author] = facts['steps_by_author'].get(author, 0) + 1
        facts['tool_calls_by_author'][author] = facts['tool_calls_by_author'].get(author, 0) + len(calls)
        obs = json.dumps(s.get('observation') or {})
        for word in ('APPLIED', 'SKIPPED'):
            if word in obs and '/tmp/second.patch' in json.dumps(calls):
                facts['handover'] = word
    return facts


def analyse(folder, proxy, returncode, wall):
    res_path = folder / 'episode/result.json'
    res = json.loads(res_path.read_text()) if res_path.exists() else {'state': 'PROCESS_ERROR'}
    rows = proxy.rows
    end = res.get('agent_end_epoch')
    by_branch = {}
    for r in rows:
        by_branch[r.get('branch', '?')] = by_branch.get(r.get('branch', '?'), 0) + 1
    late = [r for r in rows if end and r['start'] > end + 1.0]
    facts = trace_facts(folder / 'episode/trace.json')
    return {'scenario': folder.name, 'returncode': returncode, 'wall_s': round(wall, 1),
            'state': res.get('state'), 'agent_error': res.get('agent_error'), 'error': res.get('error'),
            'patch_nonempty': res.get('patch_nonempty'), 'patch_files': res.get('patch_files'),
            'verdict': res.get('verdict'), 'agent_seconds': res.get('agent_seconds'),
            'requests_by_branch': by_branch, 'max_inflight': proxy.max_inflight,
            'overlap_s': overlap_seconds(rows), 'upstream_errors': sum(1 for r in rows if r.get('status') != 200),
            'requests_after_agent_end': len(late), 'late_branches': sorted({r.get('branch') for r in late}),
            'live_tasks_at_return': res.get('live_tasks_at_return'), 'live_tasks_after_20s': res.get('live_tasks_after_20s'),
            'trace_saved': res.get('trace_saved'), **facts}


def checks(rows):
    by = {r['scenario']: r for r in rows}
    pair = [r for r in rows if 'noedit' not in r['scenario']]
    s2 = by.get('S2-synth-noedit', {})

    def branch_leak(r):
        names = ' '.join((r.get('live_tasks_after_20s') or []))
        return bool(r['requests_after_agent_end']) or any(k in names for k in ('_run_async_impl', 'process_an_agent',
                                                                                   'run_async', 'LlmAgent'))
    return {
        '1 compiles and runs (no infrastructure error)': all(r['state'] in ('PASS', 'FAIL') for r in rows),
        '2 branches run concurrently (overlap > 0, 2 in flight)': all(r['overlap_s'] > 0 and r['max_inflight'] >= 2
                                                                     for r in rows),
        '3 shared budget respected (sum of tool calls <= cap)': all(
            sum(r['tool_calls_by_author'].values()) <= 48 for r in rows),
        '4 clean termination (no requests or live branch tasks after the agent returns)': not any(branch_leak(r)
                                                                                                  for r in rows),
        '5 cap path grades the second branch patch (S2 handed over, non-empty, PASS)': (
            s2.get('handover') == 'APPLIED' and bool(s2.get('patch_nonempty')) and s2.get('state') == 'PASS'),
        '6 trace saved and patch extracted': all(r['trace_saved'] is True and r['patch_nonempty'] is not None for r in rows),
        'info: primary submitted in pair runs': [r['agent_error'] for r in pair],
    }


def main():
    if '--dry-run' in sys.argv:
        for s in SCENARIOS:
            task = s[1] if s[1] == 'synthetic' else task_data(s[1])['instance_id']
            print(s, task, Path(f'{ENVS}/{s[3]}/bin/python').exists())
        return
    upstream, key = os.environ.pop('M2_UPSTREAM'), os.environ.pop('M2_KEY')
    deadline = float(os.environ['M2_DEADLINE_EPOCH'])
    OUT.mkdir(exist_ok=False)
    rows = []
    for name, task_id, bundle, env in SCENARIOS:
        if time.time() + 10 * 60 > deadline:
            rows.append({'scenario': name, 'state': 'NOT_RUN_DEADLINE'}); continue
        rows.append(episode(name, task_id, bundle, env, upstream, key, deadline))
        (OUT / 'progress.json').write_text(json.dumps(rows, indent=2))
        print(json.dumps({k: rows[-1].get(k) for k in ['scenario', 'state', 'agent_error', 'requests_by_branch',
                                                         'overlap_s', 'handover', 'requests_after_agent_end']}), flush=True)
    ran = [r for r in rows if r.get('state') != 'NOT_RUN_DEADLINE']
    report = {'rows': rows, 'checks': checks(ran) if ran else {}}
    (OUT / 'm2-readout.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report['checks'], indent=1), flush=True)


if __name__ == '__main__':
    main()
