"""Freeze synthetic correction evidence; this command cannot launch collection."""
from datetime import datetime, timezone
import hashlib
import importlib
from importlib.metadata import version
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
    previous = BASE/'container-capsule-check-20261012.json'
    bind(previous)
    source = json.loads(previous.read_text())
    for name, expected in source['source_hashes'].items():
        if bind(ROOT/name) != expected:
            raise ValueError('Earlier frozen source changed')
    prepared_path = BASE/'prepared-runtime-check-20261012.json'
    bind(prepared_path)
    installed = json.loads(prepared_path.read_text())['installed_source_identities']
    for name, expected in installed.items():
        path = Path(importlib.import_module(name).__file__)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected['sha256']:
            raise ValueError('Installed harness source changed')
    for name in ('recovery_correction.py', 'test_recovery_correction.py', 'record_correction_check.py',
                 'render_sft.py', 'recovery_boundary.py', 'recovery_wire.py', 'recovery_provider.py'):
        bind(ROOT/'dev/lora'/name)
    for name in ('tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja'):
        bind(ROOT/'official/model/weights-v2'/name)
    for name in ('correction-initial-check-20261012.json', 'correction-initial-check-20261012.log',
                 'correction-bound-check-20261012.log', 'correction-dataclass-check-20261012.log',
                 'correction-integrated-check-20261012.log'):
        bind(BASE/name)
    log = (BASE/'correction-integrated-check-20261012.log').read_bytes()
    log = log.decode('utf-16' if log.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8')
    if 'Ran 18 tests' not in log or not log.rstrip().endswith('OK') or 'FAILED (' in log:
        raise ValueError('Final synthetic test evidence is incomplete')
    result = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'RESTORED_CORRECTION_AND_REQUEST_HANDOFF_SYNTHETICALLY_VERIFIED',
        'previous_goal_turn': 'PROGRESS: supported idle container capture/restore and provider binding passed fifteen CPU fixture tests.',
        'tests': [
            {'scheduled': 25, 'passed': 25, 'exit_code': 0,
             'note': 'Ten initial correction methods plus fifteen imported capsule methods; not twenty-five new correction checks.'},
            {'scheduled': 17, 'passed': 0, 'errors': 17, 'exit_code': 1,
             'cause': 'Settings binding incorrectly used Pydantic model_dump on installed dataclasses; all fixtures stopped before an action.'},
            {'scheduled': 17, 'passed': 17, 'exit_code': 0},
            {'scheduled': 18, 'passed': 18, 'exit_code': 0},
        ],
        'unretained_prior_output': 'An earlier tool result was truncated; its outcome is not asserted.',
        'final_distinct_tests_passed': 18,
        'scope': 'Real POSIX/Git fixture files and image archives behind fake Docker APIs; installed runner/ADK/LiteLLM/OpenAI stack with mocked HTTPX; local official tokenizer and template.',
        'combined_case': {
            'mock_provider_requests_sent': 1, 'serialized_base_requests': 2,
            'nominated_request_sent': False, 'teacher_api_called': False,
            'scripted_correction_executed': True, 'exact_edit_bytes_verified': True,
            'original_tree_unchanged': True, 'model_count_kept': 1,
            'tool_count_increment': 1, 'remaining_time_preserved_and_decreased': True,
            'next_request_prepared': True, 'next_request_sent': False,
            'original_provider_closed': True, 'original_fixture_container_removed': True,
            'credential_absent_from_capsule': True,
        },
        'verified': [
            'Captured request, state manifest, original budget and harness settings bind restoration; changed artifact bytes/settings reject.',
            'Capture-time helper records original time limit from the active context; older snapshots without that field are not retroactively repaired.',
            'One complete teacher action, unique call identity, declared schema, parameter types and callable argument shape are checked.',
            'Complete causal prefix remains intact; only the native corrective tool action receives loss labels; future observation is excluded.',
            'Overlength prefixes reject without truncation.',
            'Read/write/literal-edit results are checked against independent file transfers.',
            'Command exit success, tool acceptance and final repair verification remain separate.',
            'All six supported tools execute through installed ADK FunctionTool; status/submit retain the existing no-tool-count behavior.',
            'Exact new command stdout/stderr are saved with verification versus agent origins and artifact hashes.',
            'Unknown execution state and failed actions retain negative outcomes, stop the owned restored runtime and cannot continue.',
            'Continuation request preserves original messages/settings and appends the exact corrective action and observation.',
        ],
        'limitations': [
            'No actual model or teacher call, live Docker commit/restore or real repository task was run in this step.',
            'Full target-model continuation loop and physical request metering remain unimplemented; preparing a payload is not a continued trajectory.',
            'Actual teacher provider, immutable model revision, rates and maximum cost remain unbound.',
            'Local tokenizer/template behavior is verified on synthetic prefixes; serving-engine token identity and parser fidelity remain unverified.',
            'Supported runtime is the six core tools; graph/skill tools and schema references are not admitted.',
            'Image restoration excludes process memory, kernel state, clock, PIDs and entropy and requires the previously documented idle boundary.',
            'Actual initial images must still be prepared without evaluator-only material; five frozen roster environments remain unresolved.',
            'No correction here establishes final repair success or training admission.',
        ],
        'environment_tasks_ready': 11, 'frozen_environment_tasks': 16, 'ready_repositories': 7,
        'new_real_containers': 0, 'real_task_test_invocations': 0,
        'inference_calls': 0, 'paid_calls': 0, 'gpu_calls': 0,
        'training_examples_admitted': 0, 'campaign_launchable': False,
        'owner_gpu_hold': 'Active; no local GPU launch or timer restart.',
        'automatic_task_retries': False,
        'free_c_drive_bytes': shutil.disk_usage('/mnt/c').free,
        'prior_workspace_bindings_reverified': len(source['source_hashes']),
        'prior_installed_bindings_reverified': len(installed),
        'installed_source_identities': installed,
        'dependency_versions': {name: version(name) for name in
            ('google-adk', 'litellm', 'openai', 'httpx', 'docker', 'transformers', 'tokenizers', 'jsonschema')},
        'source_hashes': hashes,
    }
    with (BASE/'correction-check-20261012.json').open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({key: result[key] for key in (
        'state', 'final_distinct_tests_passed', 'prior_workspace_bindings_reverified',
        'prior_installed_bindings_reverified', 'free_c_drive_bytes', 'campaign_launchable')}))


if __name__ == '__main__':
    main()
