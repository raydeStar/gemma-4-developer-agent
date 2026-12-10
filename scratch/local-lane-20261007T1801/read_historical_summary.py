"""Project whitelisted metadata from the exact completed grounded screen."""
import hashlib
import json
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
HISTORY = Path(r'C:\Users\Ayric\Documents\ChatGPT\Marketing-bot\coding-manager\.data\coding-manager\development\evidence\e650b8c43b4745178fad10e3f278caaa\screen')
EXPECTED = {'frozen.json': 'c9d1e626a554f516fe6453400fd7a86b1c727cef61a5852dc5ceee577592dee5',
            'results.json': 'e19b8cc2e4f2c5b00c6ae17c98dacf4e6d6542a7c1f19633ae2dd7eb299aea8b'}
SAFE = {'status', 'task_id', 'instance_id', 'candidate', 'baseline', 'arm', 'repeat', 'seed',
        'name', 'label', 'passed', 'resolved', 'verifier_passed', 'score', 'summary',
        'task', 'trial', 'cached_prompt_tokens', 'model_calls_from_trace', 'actual_tool_events',
        'tests_invoked', 'continuation_events', 'recovery_event_types', 'incomplete_tool_cycles',
        'fullSeconds', 'decodeMedian', 'decodeCalls', 'metric', 'unit', 'fidelity', 'valid',
        'repeated', 'earlyRejection', 'inputDigest', 'elapsedSeconds', 'stop', 'scope',
        'task_count', 'distinct_tasks', 'runs_per_arm', 'baseline_passes', 'candidate_passes',
        'total_tokens', 'completion_tokens', 'prompt_tokens', 'tool_calls', 'turns',
        'wall_seconds', 'elapsed_seconds', 'termination', 'error_type'}
CONTAINERS = {'tasks', 'runs', 'rows', 'results', 'pairs', 'screen', 'outcomes', 'aggregate',
              'baseline', 'candidate', 'summary'}


def project(value, level=0):
    if level > 7:
        return 'OMITTED_DEPTH_LIMIT'
    if isinstance(value, list):
        return [project(item, level+1) for item in value]
    if isinstance(value, dict):
        return {key: project(item, level+1) for key, item in value.items()
                if key in SAFE or key in CONTAINERS}
    return value


def main():
    receipt = {'scope': 'Exact completed original screen metadata; no raw traces, source, patches or task prompts.',
               'runtime_scope': 'Historical local quantized proxy; not hosted trajectories.',
               'files': []}
    for name, expected in EXPECTED.items():
        path = HISTORY / name
        if not path.is_file():
            receipt['files'].append({'path': str(path), 'status': 'MISSING'})
            continue
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        assert digest == expected, 'Exact historical summary changed: stop.'
        parsed = json.loads(data)
        receipt['files'].append({'path': str(path), 'status': 'EXACT_HASH_MATCH', 'sha256': digest,
                                 'top_level_keys': list(parsed) if isinstance(parsed, dict) else None,
                                 'permitted_projection': project(parsed)})
    (FOLDER / 'original-screen-summary-r2.json').write_text(json.dumps(receipt, indent=2)+'\n')
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
