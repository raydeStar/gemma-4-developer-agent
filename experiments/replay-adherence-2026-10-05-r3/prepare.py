"""Create one new continuation; never rewrite either historical attempt."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / 'experiments/replay-adherence-2026-10-03-r2'
AUDIT = ROOT / 'experiments/replay-transport-audit-2026-10-05'


def main():
    import hashlib
    def ref(path):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        return {'path': path.relative_to(ROOT).as_posix(),
                'sha256': digest}
    for name in ('common.py', 'cpu.py', 'compiler_identity.py', 'test_contracts.py',
                 'fixtures.json', 'runtime.json', 'launch.py'):
        destination = HERE / name
        if destination.exists():
            raise FileExistsError(destination)
        shutil.copyfile(OLD / name, destination)
    shutil.copytree(OLD / 'bundles', HERE / 'bundles')
    shutil.copyfile(AUDIT / 'normalize.py', HERE / 'normalize.py')
    shutil.copyfile(AUDIT / 'LLAMA-LICENSE.txt', HERE / 'LLAMA-LICENSE.txt')
    plan = json.loads((OLD / 'plan.json').read_text())
    # Rewrite only references to duplicated inputs, not historical evidence.
    for bundle in plan['bundles'].values():
        for item in [bundle['archive'], *bundle['members'].values()]:
            item['path'] = item['path'].replace(OLD.relative_to(ROOT).as_posix(), HERE.relative_to(ROOT).as_posix())
    plan['fixtures'] = ref(HERE / 'fixtures.json')
    plan['frozen_at_utc'] = datetime.now(timezone.utc).isoformat()
    plan['authorization'] = 'User said "ok lets go" after the CPU-only R3 preparation proposal. This block prepares R3; GPU execution remains held.'
    plan['continuation'] = {
        'revision': 3,
        'reason': 'R2 failed in native /apply-template before generation because exported reasoning_content:null is unsupported. Prepare the full unchanged panel with one symmetric wire correction and a pre-generation transport check.',
        'previous_plan': ref(OLD / 'plan.json'),
        'previous_result': ref(OLD / 'results.json'),
        'diagnosis': ref(AUDIT / 'adjudication.json'),
        'diagnosis_inventory': ref(AUDIT / 'inventory.json'),
        'candidate_and_control_archives_unchanged': True,
        'fixtures_and_order_unchanged': True,
        'thresholds_unchanged': True,
        'automatic_retry': False,
        'execution_held_until_user_gpu_ready': True,
    }
    plan['transport'] = {
        'correction': 'Omit only message reasoning_content values that are null, equally for both arms. Preserve every other field.',
        'new_runtime_comparison': True,
        'cpu_canary': 'Call the pinned native oaicompat_chat_params_parse and tokenizer using a vocabulary-only GGUF load, with no context, weights or generation.',
        'live_canary': 'During the existing setup ceiling, render and tokenize all twelve frozen bodies; compare prompt, native transport fields and exact token IDs to CPU evidence before the first generation.',
        'live_transport_requests_max': 24,
        'transport_request_timeout_seconds': 5,
        'output_byte_limit': 8388608,
        'context_tokens': 32768,
        'retries': 0,
        'live_transport_qualified': False,
    }
    with (HERE / 'plan.json').open('x', encoding='utf-8') as stream:
        json.dump(plan, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'prepared': HERE.name, 'gpu_held': True, 'quip': 'A new envelope; the old evidence stays sealed.'}))


if __name__ == '__main__':
    main()
