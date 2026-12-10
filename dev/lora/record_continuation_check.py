"""Record source-bound continuation fixture evidence; never launch a task."""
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
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        hashes[str(path.relative_to(ROOT))] = actual
        return actual
    previous = BASE/'correction-check-20261012.json'
    bind(previous)
    source = json.loads(previous.read_text())
    for name, expected in source['source_hashes'].items():
        if bind(ROOT/name) != expected:
            raise ValueError('Earlier frozen source changed')
    installed = dict(source['installed_source_identities'])
    for name, expected in installed.items():
        path = Path(importlib.import_module(name).__file__)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected['sha256']:
            raise ValueError('Installed harness source changed')
    adk_sources = {}
    for name in ('google.adk.runners', 'google.adk.flows.llm_flows.contents',
                 'google.adk.sessions.in_memory_session_service', 'google.adk.events.event'):
        path = Path(importlib.import_module(name).__file__)
        adk_sources[name] = {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    for name in ('recovery_continuation.py', 'test_recovery_continuation.py', 'record_continuation_check.py',
                 'test_recovery_wire.py'):
        bind(ROOT/'dev/lora'/name)
    for name in ('continuation-initial-check-20261012.log', 'continuation-observation-check-20261012.log',
                 'continuation-bound-check-20261012.log'):
        bind(BASE/name)
    log = (BASE/'continuation-bound-check-20261012.log').read_bytes()
    log = log.decode('utf-16' if log.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8')
    if 'Ran 17 tests' not in log or not log.rstrip().endswith('OK') or 'FAILED (' in log:
        raise ValueError('Final test evidence incomplete')
    result = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'INSTALLED_LOOP_CONTINUATION_SYNTHETICALLY_VERIFIED',
        'previous_goal_turn': 'PROGRESS: correction execution, native token rendering and complete next-request handoff passed eighteen CPU tests.',
        'tests': [
            {'scheduled': 11, 'passed': 8, 'failures': 3, 'exit_code': 1,
             'cause': 'ADK rejects new_message=None for a non-resumable App. The first version did not reach the provider in the three installed-loop cases.'},
            {'scheduled': 11, 'passed': 11, 'exit_code': 0,
             'change': 'Seed up to the corrective action and pass its actual tool response as the new ADK message; no synthetic user prompt added.'},
            {'scheduled': 17, 'passed': 17, 'exit_code': 0},
        ],
        'final_distinct_tests_passed': 17,
        'scope': 'Real installed swegemma/ADK/LiteLLM/OpenAI loop with scripted compiled root agent, fake Docker image API, real POSIX/Git fixtures and HTTPX MockTransport. No real provider, container or repository task.',
        'complete_case': {
            'captured_base_model_requests': 1, 'continuation_model_requests': 3,
            'total_model_requests': 4, 'teacher_counted_as_target_call': False,
            'continuation_commands': ['printf verified'], 'patch_submitted': True,
            'original_agent_clock_unchanged': True, 'owned_fixture_removed': True,
            'provider_closed': True, 'final_repair_verified': False,
        },
        'native_fallback_case': {
            'continuation_model_requests': 4, 'continuation_nudges': 3,
            'total_model_requests': 5, 'patch_submitted': False,
            'fallback_patch_captured': True, 'final_repair_verified': False,
        },
        'implementation': [
            'Installed run_agent_sandbox source is reused with six enumerated resume substitutions and two bound repository command literals.',
            'Prepared setup remains attestation-only; the original baseline and filesystem are not recreated.',
            'Saved ADK contents seed the session through the corrective action; its actual observation starts the continued invocation.',
            'Original clock remains running, model/tool limits and remaining counters are checked, and continuation may begin only once on that context.',
            'The installed session heuristic cannot count the teacher or invent a call; only a provider transport dispatch increments target-model counters.',
            'A durable dispatch intent precedes sending; a send receipt is separate and uncertain network execution remains uncertain.',
            'First request must preserve captured settings and complete corrected conversation before sending; later requests cannot discard prior messages.',
            'Argument JSON whitespace and empty/null tool-call assistant content are canonicalized for comparison; tool-result and prompt text are compared exactly.',
            'Raw request/response and command bytes are retained. HTTP failures, missing token evidence, deadline exhaustion and unknown tool state stop without retry.',
            'Installed continuation prompts, three-nudge bound, submission behavior and fallback patch filtering are preserved.',
        ],
        'limitations': [
            'Tests compile a scripted fixture root agent; the actual competition bundle has not been run through this continuation adapter.',
            'No live Docker snapshot/restore, actual target generation, teacher call, final task verification or engine-tokenizer agreement was tested.',
            'The installed command timeout floor and cleanup/fallback behavior remain; these tests do not prove a strict wall-clock kill bound for every tool.',
            'Cache/compaction state is unsupported and rejected. The supported prepared runtime remains the six core tools, without graph/skill execution.',
            'Image capsules do not restore process memory/kernel state/time/PIDs/entropy and retain their supported idle-boundary restrictions.',
            'Provider model name and request settings are checked, but immutable serving-engine identity and teacher/provider/cost admission still need a real plan.',
            'Preflight rejection leaves ownership with the caller; once the installed loop begins, its owned runtime is stopped on exit.',
            'Five frozen environments remain unresolved; no roster refill, task retry, training admission or real collection launch follows from these fixtures.',
        ],
        'environment_tasks_ready': 11, 'frozen_environment_tasks': 16, 'ready_repositories': 7,
        'new_real_containers': 0, 'real_task_test_invocations': 0, 'inference_calls': 0,
        'teacher_calls': 0, 'paid_calls': 0, 'gpu_calls': 0, 'training_examples_admitted': 0,
        'campaign_launchable': False, 'automatic_task_retries': False,
        'owner_gpu_hold': 'Active; no local GPU launch or timer restart.',
        'free_c_drive_bytes': shutil.disk_usage('/mnt/c').free,
        'prior_workspace_bindings_reverified': len(source['source_hashes']),
        'prior_installed_bindings_reverified': len(installed),
        'installed_source_identities': installed, 'additional_adk_source_identities': adk_sources,
        'source_hashes': hashes,
    }
    with (BASE/'continuation-check-20261012.json').open('x') as output:
        json.dump(result, output, indent=2)
        output.write('\n')
    print(json.dumps({key: result[key] for key in (
        'state', 'final_distinct_tests_passed', 'prior_workspace_bindings_reverified',
        'prior_installed_bindings_reverified', 'free_c_drive_bytes', 'campaign_launchable')}))


if __name__ == '__main__':
    main()
