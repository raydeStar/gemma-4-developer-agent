"""Close the five owner-approved CPU checks without rewriting earlier evidence."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

import docker

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'eval/lora/recovery-review-20261012'
ROSTER = BASE / 'prospective-roster'
OUT = ROSTER / 'environment-remediation-v3-20261012'


def main():
    evidence = {}

    def bind(path):
        path = Path(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        evidence[str(path.relative_to(ROOT))] = digest
        return digest

    def read(path):
        bind(path)
        return json.loads(Path(path).read_text())

    proposal = read(OUT / 'proposal.json')
    grant = read(OUT / 'owner-authorization.json')
    prepared = read(OUT / 'prepared.json')
    proposal_hash = bind(OUT / 'proposal.json')
    if (grant['state'] != 'OWNER_AUTHORIZED_ONE_CPU_REMEDIATION_ATTEMPT'
            or grant['proposal_sha256'] != proposal_hash
            or grant['task_ids'] != proposal['task_ids']
            or prepared['proposal_sha256'] != proposal_hash):
        raise ValueError('The grant must fit the proposal; the seal is not decoration.')
    initial = read(BASE / 'collection-environment-closeout-20261012.json')
    roster = read(ROSTER / 'roster.json')
    task_metadata = {row['instance_id']: row for row in roster['selected']}
    passing = set(initial['passing_task_ids'])
    expected_plans = {row['instance_id']: row['plan_sha256'] for row in prepared['rows']}
    rows, containers = [], set()
    bindings, invocations = 0, 0
    for task in proposal['task_ids']:
        directory = ROSTER / 'initial-controls-v3' / task
        if bind(directory / 'plan.json') != expected_plans[task]:
            raise ValueError('Prepared task plan changed')
        plan = read(directory / 'plan.json')
        for name, expected in plan['source_hashes'].items():
            if bind(ROOT / name) != expected:
                raise ValueError('Frozen source binding changed')
            bindings += 1
        start = read(directory / 'execution-start.json')
        if (start['plan_sha256'] != expected_plans[task]
                or start['owner_authorization_sha256'] != bind(OUT / 'owner-authorization.json')):
            raise ValueError('Execution did not bind the approved plan')
        terminal_path = directory / 'result.json'
        if not terminal_path.exists():
            terminal_path = directory / 'failure.json'
        terminal = read(terminal_path)
        if terminal.get('remaining_owned_containers'):
            raise ValueError('Task receipt reports remaining containers')
        arm_summaries = []
        for arm in terminal.get('rows', []):
            bind(directory / (arm['arm'] + '.json'))
            if arm.get('container_id'):
                if not arm.get('container_removed'):
                    raise ValueError('Container cleanup not proven')
                containers.add(arm['container_id'])
            invocations += int('process_exit_code' in arm)
            safe = {key: arm[key] for key in (
                'arm', 'state', 'stage', 'reason', 'expected', 'passed', 'failed',
                'f2p_failed', 'p2p_passed', 'process_exit_code', 'subtest_reports',
                'subtest_counts', 'exception_type', 'container_removed') if key in arm}
            report_path = Path(plan['opaque_directory']) / arm['arm'] / 'report.json'
            if report_path.exists():
                report_bytes = report_path.read_bytes()
                report = json.loads(report_bytes)
                safe['report_sha256'] = hashlib.sha256(report_bytes).hexdigest()
                safe['runtime'] = report.get('runtime')
                safe['report_types'] = report.get('report_types')
            arm_summaries.append(safe)
        passed = terminal.get('controls_passed') is True
        if passed:
            passing.add(task)
        rows.append({'instance_id': task, 'repository': task_metadata[task]['repository'],
                     'state': terminal['state'], 'controls_passed': passed,
                     'seconds': terminal['seconds'], 'arms': arm_summaries,
                     'terminal_receipt': str(terminal_path.relative_to(ROOT))})

    client = docker.from_env()
    try:
        owned = client.containers.list(all=True, filters={
            'label': 'gemma.recovery.owner=gemma-recovery-control-v3-20261012'})
        if owned:
            raise ValueError('Owned task containers remain')
        if any(client.containers.list(all=True, filters={'id': identifier}) for identifier in containers):
            raise ValueError('A created container still exists')
    finally:
        client.close()
    bind(Path(__file__))
    result = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'APPROVED_CPU_REMEDIATION_CLOSED_NOT_COLLECTION_READY',
        'scheduled_followup_tasks': len(proposal['task_ids']),
        'completed_followup_tasks': len(rows),
        'followup_controls_passed': sum(row['controls_passed'] for row in rows),
        'rows': rows,
        'initial_screen_passed': initial['initial_controls_passed'],
        'scheduled_roster_tasks': len(task_metadata),
        'current_tasks_with_passing_controls': len(passing),
        'current_passing_task_ids': sorted(passing),
        'current_passing_repositories': sorted({task_metadata[t]['repository'] for t in passing}),
        'remaining_unready_task_ids': sorted(set(task_metadata) - passing),
        'historical_attempts_preserved': True,
        'source_bindings_verified': bindings,
        'new_test_invocations': invocations,
        'total_test_invocations_including_initial_screen': initial['task_test_invocations'] + invocations,
        'new_containers_created_and_removed': len(containers),
        'remaining_owned_containers': [],
        'repeat_stability_verified': False,
        'training_examples_admitted': 0,
        'collection_launchable': False,
        'model_calls': 0, 'paid_calls': 0, 'gpu_calls': 0,
        'owner_gpu_hold': 'Active; no GPU launch or timer restart.',
        'free_c_drive_bytes': shutil.disk_usage('/mnt/c').free,
        'limits': {'new_test_invocations': 10, 'new_containers': 10,
                   'concurrent_containers': 1, 'cpu_cores_per_container': 1,
                   'memory_bytes_per_container': 4294967296},
        'next': ['Resolve remaining frozen-roster environment failures without replacing tasks.',
                 'Bind whole runtime state and correct repository paths before collection.',
                 'Bind the collection engine, teacher/provider and hard cost budget.'],
        'evidence_sha256': evidence,
    }
    if invocations > 10 or len(containers) > 10:
        raise ValueError('Approved resource envelope exceeded')
    with (OUT / 'closeout.json').open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({key: result[key] for key in (
        'state', 'followup_controls_passed', 'current_tasks_with_passing_controls',
        'scheduled_roster_tasks', 'current_passing_repositories', 'new_test_invocations',
        'new_containers_created_and_removed', 'remaining_owned_containers',
        'source_bindings_verified', 'free_c_drive_bytes')}))


if __name__ == '__main__':
    main()
