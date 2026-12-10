"""Bind the completed synthetic prepared-runtime checks and preserved history."""
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'eval/lora/recovery-review-20261012'


def main():
    hashes = {}
    def bind(path):
        path = Path(path)
        value = hashlib.sha256(path.read_bytes()).hexdigest()
        hashes[str(path.relative_to(ROOT))] = value
        return value
    verified = 0
    combined = BASE / 'collection-combined-check-20261012.json'
    bind(combined)
    plans = [combined, *sorted((BASE/'prospective-roster/initial-controls-v3').glob('*/plan.json'))]
    for path in plans:
        for name, expected in json.loads(path.read_text())['source_hashes'].items():
            if bind(ROOT/name) != expected:
                raise ValueError('Historical source binding changed')
            verified += 1
    for name in ('recovery_prepared_runtime.py', 'recovery_runner_v2.py',
                 'test_recovery_prepared_runtime.py', 'record_prepared_runtime_check.py'):
        bind(ROOT/'dev/lora'/name)
    runtime = {}
    for name in ('swegemma.harness.agent_runner', 'swegemma.context', 'swegemma.tools.workspace',
                 'swegemma.tools.execution', 'swegemma.tools.base'):
        path = Path(importlib.import_module(name).__file__)
        runtime[name] = {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    result = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'PREPARED_RUNTIME_INTEGRATION_SYNTHETICALLY_VERIFIED',
        'previous_goal_turn': 'PROGRESS: all five approved CPU follow-ups passed and closed; 11/16 environments now have passing initial controls.',
        'test_history': [
            {'tests': 11, 'passed': 10, 'failed': 1, 'exit_code': 1,
             'cause': 'Fixture stopped after submit_patch, but installed ADK requests the final textual response. Submission itself succeeded.'},
            {'tests': 11, 'passed': 11, 'exit_code': 0},
            {'tests': 15, 'passed': 13, 'errors': 2, 'exit_code': 1,
             'cause': 'Two new fixtures tried to mutate frozen EvaluationBudget.turns. Fixed by replacing the budget value; no task execution occurred.'},
            {'tests': 15, 'passed': 15, 'exit_code': 0},
        ],
        'final_distinct_test_methods_passed': 15,
        'scope': 'Installed swegemma/ADK loop, scripted BaseLlm and compiler fixture, fake Docker API backed by real POSIX subprocesses, files and Git. No Docker daemon task or real model.',
        'verified': [
            'Local function copies bypass all seven normal setup mutations and validate the prepared manager lifecycle.',
            'Read/write/edit/run/status/submit tools, workspace tree, built-in path guidance and fallback diff use the declared repository root.',
            'User problem text and arbitrary command strings are not rewritten.',
            'Explicit and fallback patches use the pinned initial commit; no new baseline commit or tag is created.',
            'Missing, boolean, string or out-of-range exit codes stop the episode; no success inference or automatic retry.',
            'Failed fallback indexing does not produce a valid patch.',
            'Unknown execution and failed boundary save still clean up the owned fixture and do not ask the model again.',
            'Changed config, writable layers, dirty Git and device access are rejected before agent execution.',
            'Unowned containers are neither executed nor removed.',
            'Path traversal and external symlinks are rejected; internal symlinks, newline paths and opaque bytes transfer correctly.',
        ],
        'supported_collection_registry': ['run_command', 'read_file', 'write_file', 'edit_file', 'get_status', 'submit_patch'],
        'semantic_differences': [
            'Dedicated prepared image instead of normal harness environment installation/extraction.',
            'Explicit task repository root rather than hardcoded /workspace.',
            'Pinned baseline commit instead of creating _swegemma_baseline or falling back to mutable HEAD.',
            'Unknown command state aborts rather than becoming exit zero; file transfers have explicit byte caps.',
            'Graph tools and submission skills are not covered by this six-tool adapter test.',
        ],
        'remaining': [
            'Whole-container filesystem/config capture and restore, supported quiescence, ephemeral mounts and host-runtime identity.',
            'Durable export of exact command byte observations and capture receipts with the wire/context evidence.',
            'Prepared-image creation from an admitted task initial state, with no evaluator-only patches/files included.',
            'Actual frozen bundle compilation, complete transport/tokenizer integration and live serving parity.',
            'Five unready roster tasks; teacher/provider/engine choice, one-action continuation and hard cost limits.',
        ],
        'historical_source_bindings_reverified': verified,
        'installed_source_identities': runtime,
        'source_hashes': hashes,
        'real_task_test_invocations': 0, 'new_containers': 0, 'inference_calls': 0,
        'paid_calls': 0, 'gpu_calls': 0, 'training_examples_admitted': 0,
        'whole_runtime_restore_verified': False, 'campaign_launchable': False,
        'owner_gpu_hold': 'Active; no local GPU job or timer restart.',
    }
    target = BASE / 'prepared-runtime-check-20261012.json'
    with target.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({key: result[key] for key in ('state', 'final_distinct_test_methods_passed',
        'historical_source_bindings_reverified', 'whole_runtime_restore_verified', 'campaign_launchable')}))


if __name__ == '__main__':
    main()
