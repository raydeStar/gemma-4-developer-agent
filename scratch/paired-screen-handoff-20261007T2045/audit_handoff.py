"""Read authorized metadata and exercise one V25 request-mapping property on CPU."""
import ast
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import zipfile


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
WHEELS = Path(r'C:\Users\Ayric\Documents\Codex\2026-10-06\task\ctproxy-runtime-2026-10-06\wheelhouse-v25')
MANIFEST = 'scratch/challenger-prep-20261007T1848/paired-screen-manifest.json'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    if (OUT / 'audit.json').exists():
        raise RuntimeError('AUDIT_RECEIPT_EXISTS')
    sources = {}

    def metadata(relative):
        raw = (ROOT / relative).read_bytes()
        sources[relative] = digest(raw)
        return json.loads(raw)

    manifest = metadata(MANIFEST)
    assert {r['task_id'] for r in manifest['tasks']} == {'rich_4006', 'fastapi_14786'}
    historical = metadata('experiments/b00-localization-audit/manifest.json')
    eligibility = metadata('experiments/public-contract-2026-10-03/eligibility-reconciliation.json')
    development = metadata('benchmarks/dev-v2.json')
    controls = {r['task_id']: r for r in development['tasks']}
    prior_tests = metadata('runs/repair-screen-audit-20261007T1604/tier0-final-verification.json')
    selected = []
    for task in manifest['tasks']:
        task_id = task['task_id']
        declared = controls[task_id]
        assert declared['verifier_control_receipt'] == task['verifier_control_receipt']
        receipt = metadata(task['verifier_control_receipt'])
        assert receipt['qualified'] is True
        assert receipt['unchanged']['resolved'] is False
        assert receipt['reference']['resolved'] is True
        row = next(r for r in eligibility['tasks'] if r['task_id'] == task_id)
        selected.append({'task_id': task_id, 'repository': task['repository'],
            'saved_verifier_qualified': True, 'verifier_receipt': task['verifier_control_receipt'],
            'unchanged_test_exit_code': receipt['unchanged']['test_exit_code'],
            'reference_test_exit_code': receipt['reference']['test_exit_code'],
            'in_known_13_task_exclusion_floor': task_id in historical['excluded_task_ids'],
            'exposure': 'PREVIOUSLY_CONSUMED_DESIGN_EXPOSED_DEVELOPMENT_ONLY',
            'fresh_validation_eligible': False, 'existing_eligibility_blockers': row['blockers'],
            'current_development_admission': 'UNVERIFIED: opaque holdout exclusion and complete source reconciliation absent'})

    extracts = [('adk_submission-0.2.11-py3-none-any.whl', 'adk_submission/resolvers/generation.py'),
                ('adk_submission-0.2.11-py3-none-any.whl', 'adk_submission/limits.py'),
                ('swegemma-0.2.7-py3-none-any.whl', 'swegemma/config.py')]
    wheel_sources = []
    generation = None
    for filename, member in extracts:
        wheel = WHEELS / filename
        with zipfile.ZipFile(wheel) as archive:
            raw = archive.read(member)
        target = OUT / 'v25-source' / member
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(raw)
        wheel_sources.append({'wheel': str(wheel), 'wheel_sha256': digest(wheel.read_bytes()),
            'member': member, 'source_sha256': digest(raw), 'copied_source': str(target)})
        if member.endswith('/generation.py'):
            generation = raw.decode('utf-8')

    # Exercise the real mapper, not serving imports. No oven is lit in this pantry.
    node = next(n for n in ast.parse(generation).body if isinstance(n, ast.FunctionDef)
                and n.name == 'apply_thinking_config_to_model')
    namespace = {'Any': Any}
    exec(compile(ast.Module(body=[node], type_ignores=[]), 'retained-v25-generation-mapper', 'exec'), namespace)
    mapper = namespace[node.name]
    initial = {'seed': 17, 'extra_body': {'cache_prompt': True, 'top_k': 64}}
    observations = []
    for numeric_budget in (4096, 8192):
        model = SimpleNamespace(_additional_args=copy.deepcopy(initial))
        config = SimpleNamespace(thinking_config=SimpleNamespace(
            thinking_budget=numeric_budget, include_thoughts=True, thinking_level=None))
        mapped = mapper(model, config)
        assert model._additional_args == initial
        observations.append({'input_thinking_budget': numeric_budget, 'request_arguments': mapped._additional_args})
    assert observations[0]['request_arguments'] == observations[1]['request_arguments']
    assert 'reasoning_budget_tokens' not in observations[0]['request_arguments']['extra_body']
    forced = copy.deepcopy(initial)
    forced['extra_body']['reasoning_budget_tokens'] = 4096
    config = SimpleNamespace(thinking_config=SimpleNamespace(
        thinking_budget=8192, include_thoughts=True, thinking_level=None))
    preserved = mapper(SimpleNamespace(_additional_args=forced), config)._additional_args
    assert preserved['extra_body']['reasoning_budget_tokens'] == 4096

    for relative in ('tools/fast_tier_v6/worker.py', 'tools/fast_tier_v6/runner.py',
                     'tools/fast_tier_v6/B00/agent.yaml', 'official/probes/bench_ledger.py', 'PROMOTION_POLICY.md'):
        sources[relative] = digest((ROOT / relative).read_bytes())
    config = metadata('tools/fast_tier_v6/config.json')
    report = {'utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'decision': 'NOT_READY_TO_TEST; no submitted-candidate or active-runner changes',
        'frozen_paired_manifest': {'path': MANIFEST, 'sha256': sources[MANIFEST]},
        'selected_tasks': selected, 'source_hashes': sources, 'retained_v25_sources': wheel_sources,
        'new_cpu_check': {'name': 'V25 numeric thinking-budget request dataflow', 'status': 'PASS',
            'case_count': 3, 'source_isolated': True, 'configuration_inputs_synthetic': True,
            'real_ADK_compilation': 'NOT_RUN', 'observations': observations,
            'externally_supplied_cap_preserved': preserved,
            'meaning': 'Positive numeric budgets do not become numeric request caps in this V25 mapper; caller-added arguments are retained. Runtime enforcement and consumption remain UNKNOWN.'},
        'correction': 'B00 omits thinking_budget, but V25 supplies a 4096 default; the omission alone is not a runtime difference.',
        'launch_findings': {'single_episode_worker_exists': True, 'four_attempt_batch_CLI_exists': False,
            'v6_ADK_pin': '0.2.12', 'V25_ADK_pin': '0.2.11',
            'v6_explicit_transport_field': 'reasoning_budget_tokens=4096',
            'v6_runtime': {k: config[k] for k in ('label', 'server', 'model', 'draft')},
            'v6_existing_batch': '225 task qualifications plus broad baseline/candidate scheduling, not the frozen four attempts',
            'legacy_slice_validator': 'Reads holdout-v1 and raw task rows; not admissible for this metadata-only preparation'},
        'preserved_tests': {'path': 'runs/repair-screen-audit-20261007T1604/tier0-final-verification.json',
            'tests_passed': prior_tests['tests_passed'], 'rerun': False},
        'next_action': 'Track approved official submission 56920172. Before any local screen, obtain opaque task admission, freeze the approved runtime/evaluator, and expose only the four planned attempts with the existing 2700-second cap.',
        'new_gpu_sessions': 0, 'new_model_requests': 0, 'graders': 0, 'containers': 0,
        'software_installations': 0, 'submissions': 0, 'hidden_or_holdout_content_read': False,
        'quip': 'The pantry is indexed; no oven has been lit.'}
    with (OUT / 'audit.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'receipt': str(OUT / 'audit.json'), 'decision': report['decision'],
        'new_cpu_check': 'PASS: one property, three synthetic inputs',
        'preserved_tests_not_rerun': prior_tests['tests_passed'], 'quip': report['quip']}, indent=2))


if __name__ == '__main__':
    main()
