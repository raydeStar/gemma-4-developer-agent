"""Close one failed real probe and bind the separately proposed correction."""
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path

from recovery_container_capsule import digest, encode, file_binding, write_new
from recovery_graph_state import source_identities
import recovery_live_probe as probe
import recovery_live_probe_v2 as followup


def main():
    audit = probe.BASE / 'live-cpu-probe-failure-20261013'
    previous = json.loads((probe.PROPOSAL/'result.json').read_bytes())
    preserved = {}
    changed = {'recovery_prepared_runtime.py', 'recovery_container_capsule.py', 'recovery_live_probe.py'}
    for relative, expected in previous['source_hashes'].items():
        path = probe.ROOT / relative
        if path.name in changed:
            path = audit / 'original-sources' / path.name
            preserved[relative] = path.relative_to(probe.ROOT).as_posix()
        if digest(path.read_bytes()) != expected:
            raise ValueError('Historical binding changed: ' + relative)
    installed = json.loads((probe.BASE/'episode-controller-check-20261013.json').read_bytes())
    compiler = json.loads((probe.BASE/'learner-binding-20261013/result.json').read_bytes())
    for name, binding in installed['installed_source_identities'].items():
        if digest(Path(importlib.import_module(name).__file__).read_bytes()) != binding['sha256']:
            raise ValueError('Installed source changed: ' + name)
    for name, expected in compiler['new_compiler_and_model_sources'].items():
        if digest(Path(importlib.import_module(name).__file__).read_bytes()) != expected:
            raise ValueError('Installed compiler changed: ' + name)
    if source_identities() != installed['graph_dependency_identities']:
        raise ValueError('Graph dependencies changed')

    result = json.loads((probe.DESTINATION/'result.json').read_bytes())
    initial = json.loads((probe.OPAQUE/'initial/result.json').read_bytes())
    derived = json.loads((audit/'derived-image-inspect.json').read_bytes())[0]
    plan = json.loads((probe.PROPOSAL/'plan.json').read_bytes())
    grant = json.loads((probe.PROPOSAL/'owner-grant-20261013.json').read_bytes())
    new_plan_bytes = (followup.PROPOSAL/'plan.json').read_bytes()
    new_plan = json.loads(new_plan_bytes)
    if digest((probe.PROPOSAL/'plan.json').read_bytes()) != grant['plan_sha256']:
        raise ValueError('Original approved plan changed')
    if (result['state'] != 'SYNTHETIC_PROBE_FAILED_NO_RETRY'
            or initial['cleanup_state'] != 'OWNED_BUILDER_REMOVED'
            or not result['owned_containers_removed'] or len(result['container_receipts']) != 1
            or result['export_files'] or result['elapsed_seconds'] != 9.288):
        raise ValueError('Unexpected original outcome')
    labels = derived['Config']['Labels']
    if (derived['Parent'] != plan['source_identity']['docker_image_id']
            or labels['gemma.recovery.task'] != probe.TASK
            or labels['gemma.recovery.owner'] != 'synthetic-cpu-probe-builder'
            or derived['RootFS']['Layers'][:1] != plan['source_identity']['rootfs_diff_ids']):
        raise ValueError('Derived image attribution or parent layers changed')
    if (new_plan['sources'] != followup.sources() or followup.DESTINATION.exists()
            or followup.OPAQUE.exists()):
        raise ValueError('Follow-up plan drifted or execution already claimed')
    log_bytes = (audit/'config-fix-first-check.log').read_bytes()
    log = log_bytes.decode('utf-16' if log_bytes.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8')
    log = log.replace('\r\n', '\n')
    if 'Ran 59 tests in 18.545s' not in log or '\nOK\n' not in log or 'FAILED (' in log:
        raise ValueError('Expected first-pass CPU test evidence')

    import docker
    with probe.unix_connections_only():
        client = docker.DockerClient(base_url='unix:///var/run/docker.sock', timeout=60)
        try:
            remaining = client.containers.list(all=True, filters={'label': 'gemma.recovery.task='+probe.TASK})
            if remaining:
                raise ValueError('A probe-owned container remains')
            source = client.images.get(plan['source_image'])
            if source.id != plan['source_identity']['docker_image_id']:
                raise ValueError('Original image identity changed')
            retained = client.images.get(derived['Id'])
            if retained.attrs['RootFS'] != derived['RootFS'] or retained.attrs['Config'] != derived['Config']:
                raise ValueError('Retained derived metadata changed')
        finally:
            client.close()

    bindings = {}
    for path in (probe.DESTINATION/'start.json', probe.DESTINATION/'result.json',
                 probe.PROPOSAL/'plan.json', probe.PROPOSAL/'owner-grant-20261013.json',
                 audit/'derived-image-inspect.json', audit/'config-fix-first-check.log',
                 audit/'v2-proposal.log', followup.PROPOSAL/'plan.json',
                 probe.ROOT/'dev/lora/test_recovery_config_identity.py', Path(__file__)):
        bindings[path.relative_to(probe.ROOT).as_posix()] = file_binding(path)
    for name in followup.sources():
        path = probe.ROOT/'dev/lora'/name
        bindings[path.relative_to(probe.ROOT).as_posix()] = file_binding(path)
    first = json.loads((probe.DESTINATION/'start.json').read_bytes())['observation']['free_bytes']
    closed = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'ONE_APPROVED_REAL_PROBE_FAILED_CLEANED_UP_CORRECTION_CPU_VERIFIED',
        'owner_grant_consumed': True, 'real_attempts': 1, 'automatic_retry': False,
        'real_containers_created': 1, 'owned_containers_remaining': 0,
        'elapsed_seconds': result['elapsed_seconds'], 'image_exports': 0,
        'derived_images_retained': [derived['Id']], 'original_image_unchanged': True,
        'real_model_calls': 0, 'paid_calls': 0, 'gpu_calls': 0, 'real_tasks_consumed': 0,
        'training_admissions': 0, 'owner_gpu_hold_active': True,
        'confirmed_failure': 'Initial toy image commit failed the config equality guard; source parent layers survived.',
        'likely_mechanism': 'Container empty defaults versus OCI image omitted fields; reproduced from retained image metadata with equivalent defaults expanded.',
        'diagnostic_limit': 'Original builder config was not saved, so the exact differing fields cannot be proven retrospectively. Follow-up saves both raw representations before comparison.',
        'upstream_schema': 'https://github.com/opencontainers/image-spec/blob/main/specs-go/v1/config.go',
        'fix': 'Versioned semantic identity defaults only User, Entrypoint and Volumes; retains raw metadata, environment order and nonempty differences. Capsule commit uses the same comparison.',
        'cpu_tests_passed_first_attempt': 59, 'cpu_test_seconds': 18.545,
        'host_free_bytes_before': first,
        'host_free_bytes_after': result['final_host_observation']['free_bytes'],
        'host_delta_is_not_probe_allocation': True,
        'retained_image_reported_bytes_including_shared_parent': derived['Size'],
        'prior_workspace_bindings_preserved_or_reverified': len(previous['source_hashes']),
        'historical_source_locations': preserved,
        'installed_runner_bindings_reverified': len(installed['installed_source_identities']),
        'installed_compiler_bindings_reverified': len(compiler['new_compiler_and_model_sources']),
        'followup_plan_sha256': digest(new_plan_bytes), 'followup_executed': False,
        'followup_requires_separate_owner_approval': True, 'artifact_bindings': bindings,
        'remaining': ['Real capture/restore/independent verification still unproven.',
                      'Live model/provider fidelity, complete remote campaign lifecycle and five environments remain open.',
                      'No newly admitted recovery training data or improved adapter.'],
    }
    write_new(audit/'result.json', encode(closed))
    print(json.dumps({key: closed[key] for key in ('state', 'real_attempts',
        'owned_containers_remaining', 'cpu_tests_passed_first_attempt',
        'prior_workspace_bindings_preserved_or_reverified', 'followup_plan_sha256')}))


if __name__ == '__main__':
    main()
