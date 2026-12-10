"""Record bounded synthetic container-capsule evidence, never launch a task."""
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'eval/lora/recovery-review-20261012'


def main():
    hashes = {}
    def bind(path):
        path = Path(path)
        value = hashlib.sha256(path.read_bytes()).hexdigest()
        hashes[str(path.relative_to(ROOT))] = value
        return value
    previous = BASE/'prepared-runtime-check-20261012.json'
    bind(previous)
    source = json.loads(previous.read_text())
    for name, expected in source['source_hashes'].items():
        if bind(ROOT/name) != expected:
            raise ValueError('Earlier frozen source changed')
    for name, expected in source['installed_source_identities'].items():
        path = Path(importlib.import_module(name).__file__)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected['sha256']:
            raise ValueError('Installed harness source changed')
    for name in ('recovery_container_capsule.py', 'test_recovery_container_capsule.py',
                 'record_container_capsule_check.py'):
        bind(ROOT/'dev/lora'/name)
    import docker
    result = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'CONTAINER_CAPSULE_AND_WIRE_INTEGRATION_SYNTHETICALLY_VERIFIED',
        'previous_goal_turn': 'PROGRESS: prepared runtime adapter added and fifteen CPU tests passed.',
        'tests': [
            {'scheduled': 10, 'passed': 10, 'exit_code': 0},
            {'scheduled': 14, 'passed': 13, 'errors': 1, 'exit_code': 1,
             'cause': 'Virtual-path fixture produced a host-mapped init-digest dictionary key. Probe now keys that dictionary by the declared container path.'},
            {'scheduled': 15, 'passed': 15, 'exit_code': 0},
        ],
        'final_distinct_tests_passed': 15,
        'scope': 'Real temporary POSIX files/Git and archive round trips behind a fake Docker image API; actual probe program with virtualized system paths; installed runner/ADK/LiteLLM/OpenAI stack with HTTPX MockTransport.',
        'combined_case': {'provider_mock_requests_sent': 1, 'serialized_requests': 2,
                          'next_request_sent': False, 'provider_client_closed': True,
                          'original_fixture_container_removed': True,
                          'outside_repository_dependency_restored': True,
                          'previous_request_bytes_preserved': True,
                          'fixture_credential_absent_from_capsule': True},
        'verified': [
            'Supported idle process identities checked before and after pause; background processes and changed non-image state rejected.',
            'Whole fixture filesystem archive restores outside-repository dependencies, Git, dirty/ignored files, links, executable permissions and opaque bytes.',
            'Generated Docker files, mount layout, init binary digest and empty IPC state are explicitly probed.',
            'Image/config/host identity and all artifact bytes bound to a separately retained manifest digest.',
            'Exact command stdout/stderr are durably saved, with control-command origin kept separate.',
            'Corrupted image or command bytes rejected before image loading/creation.',
            'Changed Docker host rejected; failed restore removes only its newly owned container.',
            'Unknown unpause outcome retained without a second unpause attempt or a successful manifest.',
            'Capture permanently seals the original manager; no command or overwrite follows it.',
            'Full request/response/prefix evidence is bound to the same container snapshot without sending the nominated request.',
        ],
        'limits': {'maximum_image_archive_bytes': 8589934592,
                   'minimum_free_bytes_in_addition_to_image_cap': 32212254720,
                   'single_boundary_body_bytes': 33554432,
                   'concurrent_restore_containers': 1,
                   'automatic_retries': False},
        'docker_sdk_version_inspected': docker.__version__,
        'primary_sources': [
            'https://docs.docker.com/reference/cli/docker/container/commit/',
            'https://docker-py.readthedocs.io/en/stable/containers.html',
            'https://docker-py.readthedocs.io/en/stable/images.html',
        ],
        'limitations': [
            'No live Docker commit/load/restore has been executed; mocked SDK behavior is not engine fidelity.',
            'Image-only restore does not checkpoint process memory, kernel state, clock, PIDs or entropy.',
            'Supported snapshot boundary requires only idle init/sleep processes and unchanged supported ephemeral state.',
            'Actual prepared-image creation and verification must exclude all evaluator-only patches/files.',
            'Restoration returns a started manager at the captured boundary; it must not be sent through a fresh base run or given fresh budgets.',
            'Actual teacher action, restored continuation, tokenizer agreement and independent final repair verification remain to be bound.',
            'Five roster environments and teacher/provider/engine/cost admission remain unresolved.',
        ],
        'new_real_containers': 0, 'real_task_test_invocations': 0,
        'inference_calls': 0, 'paid_calls': 0, 'gpu_calls': 0,
        'training_examples_admitted': 0, 'campaign_launchable': False,
        'owner_gpu_hold': 'Active; no local GPU launch or timer restart.',
        'free_c_drive_bytes': shutil.disk_usage('/mnt/c').free,
        'prior_workspace_bindings_reverified': len(source['source_hashes']),
        'prior_installed_bindings_reverified': len(source['installed_source_identities']),
        'source_hashes': hashes,
    }
    with (BASE/'container-capsule-check-20261012.json').open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({key: result[key] for key in (
        'state', 'final_distinct_tests_passed', 'prior_workspace_bindings_reverified',
        'prior_installed_bindings_reverified', 'free_c_drive_bytes', 'campaign_launchable')}))


if __name__ == '__main__':
    main()
