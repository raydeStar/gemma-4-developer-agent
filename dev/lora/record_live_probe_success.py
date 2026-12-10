"""Read and bind the real synthetic lifecycle evidence; never launch anything."""
from datetime import datetime, timezone
import json
from pathlib import Path

import docker

from recovery_container_capsule import digest, encode, file_binding, validate_capsule, write_new
from recovery_prepared_runtime import PreparedContainerManager
import recovery_live_probe as base
import recovery_live_probe_v3 as probe


def main():
    raw_plan = (probe.PROPOSAL/'plan.json').read_bytes()
    plan = json.loads(raw_plan)
    if plan['sources'] != probe.sources():
        raise ValueError('Successful probe source binding changed')
    attempts = []
    for version, folder, expected in (
            ('v1', base.DESTINATION, 'SYNTHETIC_PROBE_FAILED_NO_RETRY'),
            ('v2', base.BASE/'live-cpu-probe-v2-run-20261013', 'SYNTHETIC_PROBE_FAILED_NO_RETRY'),
            ('v3', probe.DESTINATION, 'SYNTHETIC_DOCKER_RECOVERY_AND_VERIFICATION_PASSED')):
        value = json.loads((folder/'result.json').read_bytes())
        if (value['state'] != expected or not value['owned_containers_removed']
                or any(not row['removed'] for row in value['container_receipts'])
                or any(value[key] != 0 for key in ('gpu_devices', 'real_model_calls', 'paid_calls', 'real_tasks_consumed'))
                or value['training_admission']):
            raise ValueError('Attempt scope or cleanup differs: '+version)
        attempts.append({'version': version, 'state': value['state'],
            'elapsed_seconds': value['elapsed_seconds'], 'containers_removed': len(value['container_receipts']),
            'receipt': file_binding(folder/'result.json')})
    result = json.loads((probe.DESTINATION/'result.json').read_bytes())
    episode = probe.DESTINATION/'episode'
    restored = json.loads((episode/'restored/result.json').read_bytes())
    manifest = validate_capsule(episode/'capsule', restored['manifest_sha256'])
    terminal = json.loads((episode/'terminal.json').read_bytes())
    for relative, expected in terminal['artifact_bindings'].items():
        if file_binding(episode/relative) != expected:
            raise ValueError('Episode artifact changed: '+relative)
    verified = json.loads((probe.DESTINATION/'verification/result.json').read_bytes())
    report_raw = (probe.OPAQUE/'verification/report.json').read_bytes()
    report = json.loads(report_raw)
    expected_ids = base.EVALUATION['f2p_ids'] + base.EVALUATION['p2p_ids']
    calls = [row for row in report['events'] if row['when'] == 'call']
    if (result['scripted_dispatches'] != [2, 1, 3] or len(result['container_receipts']) != 4
            or terminal['state'] != 'EPISODE_COLLECTED' or terminal['route'] != 'recovery'
            or not terminal['all_agent_containers_closed']
            or restored['state'] != 'SUPPORTED_IDLE_CONTAINER_RESTORED'
            or verified['prepared_image_id'] != result['prepared_image_id']
            or restored['image_id'] == result['prepared_image_id']
            or verified['patch_sha256'] != terminal['patch_sha256']
            or verified['report_sha256'] != digest(report_raw)
            or report['collected'] != expected_ids or report['collection_errors']
            or len(calls) != 2 or {row['nodeid'] for row in calls} != set(expected_ids)
            or any(row['outcome'] != 'passed' or row['wasxfail'] for row in report['events'])
            or report['pytest_exit_code'] != 0 or verified['test_invocations'] != 1
            or not verified['fresh_evaluator_container'] or not verified['container_removed']
            or not verified['final_repair_verified']):
        raise ValueError('Synthetic lifecycle or independent test evidence is incomplete')
    builder = json.loads((probe.OPAQUE/'initial/builder-config.json').read_bytes())
    committed = json.loads((probe.OPAQUE/'initial/committed-image.json').read_bytes())['Config']
    if PreparedContainerManager.config_sha256({'Config': builder}) != PreparedContainerManager.config_sha256({'Config': committed}):
        raise ValueError('The actual builder and image config are not equivalent')
    keys = ('Env', 'User', 'WorkingDir', 'Cmd', 'Entrypoint', 'Volumes')
    literal_differences = [key for key in keys if builder.get(key) != committed.get(key)]
    diagnostics = base.BASE/'live-cpu-probe-v2-diagnostic-20261013'
    diagnostic = json.loads((diagnostics/'result.json').read_bytes())
    if diagnostic['state'] != 'SYNTHETIC_RUNTIME_METADATA_OBSERVED' or not diagnostic['removed']:
        raise ValueError('Diagnostic container cleanup is incomplete')
    with base.unix_connections_only():
        client = docker.DockerClient(base_url='unix:///var/run/docker.sock', timeout=20)
        try:
            if client.containers.list(all=True, filters={'label': 'gemma.recovery.task='+base.TASK}):
                raise ValueError('A probe container remains')
            source = client.images.get(plan['source_image'])
            if source.id != plan['source_identity']['docker_image_id']:
                raise ValueError('Original image identity changed')
            for image_id in (result['prepared_image_id'], restored['image_id']):
                client.images.get(image_id)
        finally:
            client.close()
    first = json.loads((probe.DESTINATION/'start.json').read_bytes())['observation']['free_bytes']
    last = result['final_host_observation']['free_bytes']
    exported = result['export_files'][0]
    bindings = {str(path.relative_to(base.ROOT)): file_binding(path) for path in (
        probe.PROPOSAL/'plan.json', probe.PROPOSAL/'owner-cpu-authorization.json',
        probe.DESTINATION/'result.json', episode/'terminal.json', episode/'capsule/manifest.json',
        episode/'restored/result.json', episode/'continued/result.json',
        probe.DESTINATION/'verification/result.json', diagnostics/'result.json',
        diagnostics/'mount-fix-first-check.log', Path(__file__))}
    closed = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'REAL_DOCKER_SYNTHETIC_RECOVERY_VERIFIED', 'attempts': attempts,
        'additional_metadata_diagnostic_containers_removed': 1,
        'plan_sha256': digest(raw_plan), 'scripted_dispatches': result['scripted_dispatches'],
        'elapsed_seconds': result['elapsed_seconds'], 'independent_tests_passed': 2,
        'verification_runtime': report['runtime'], 'verification_timeout_seconds': 300,
        'owned_probe_containers_remaining': 0, 'original_source_image_unchanged': True,
        'successful_probe_images_retained': [result['prepared_image_id'], restored['image_id']],
        'export': exported, 'artifact_bytes_at_run_close': result['artifact_bytes'],
        'host_free_bytes_before': first, 'host_free_bytes_after': last,
        'observed_host_decrease_bytes': first-last,
        'host_delta_includes_unrelated_activity': True,
        'actual_literal_config_differences_normalized': literal_differences,
        'real_model_calls': 0, 'paid_calls': 0, 'gpu_calls': 0, 'real_tasks_consumed': 0,
        'training_admissions': 0, 'live_engine_fidelity_verified': False,
        'owner_cpu_approval': 'Standing project CPU approval; do not ask again for bounded CPU work.',
        'owner_gpu_hold_active': True,
        'historical_failures_retained': True, 'source_bindings': plan['sources'],
        'artifact_bindings': bindings,
        'limits': ['One synthetic repository and scripted target/teacher responses.',
                   'Idle filesystem/config recovery; no process-memory or kernel-state restoration.',
                   'One runtime image does not bound full-cohort storage.',
                   'No real recovery training examples or adapter improvement established.'],
    }
    write_new(probe.PROPOSAL/'closeout.json', encode(closed))
    print(json.dumps({key: closed[key] for key in ('state', 'elapsed_seconds', 'independent_tests_passed',
        'owned_probe_containers_remaining', 'actual_literal_config_differences_normalized',
        'observed_host_decrease_bytes')}))


if __name__ == '__main__':
    main()
