"""Bind the comparison and design without pretending a model trial has run."""
from datetime import datetime, timezone
from audit_verify_fix import ROOT, OUT, PRIOR, load, save, sha


def main():
    archive = load(OUT / 'archived-verifier-audit.json')
    synthetic = load(OUT / 'synthetic-verdict-policy.json')
    design = load(OUT / 'ACTION_TEST_DESIGN.json')
    assert design['model_panel']['continuations'] == 8
    assert design['model_panel']['max_generation_calls_total'] == 16
    sources = [
        'submissions/v5i-verify/prompts/system.md',
        'submissions/v5i-verify/skills/verify-fix/SKILL.md',
        'submissions/v5i-verify/skills/verify-fix/scripts/diffcheck.py',
        'submissions/v5m-lean/skills/verify-fix/scripts/diffcheck.py',
        'submissions/ext-budgetaware-v2/prompts/system.md',
        'eval/dev-loop/full54-v5i-vs-v5d-20261015/dataset/v5i-verify__skills-SLASH-verify-fix-SLASH-scripts-SLASH-diffcheck.py',
        'eval/dev-loop/20261023-1400-contract-audit/contract-audit.json',
        'eval/dev-loop/20261023-1032-independent-pairs/run.py',
        'tools/fast_tier_v6/worker.py',
        'tools/fast_tier_v6/README.md',
    ]
    for row in archive['records']:
        assert sha(ROOT / row['trace_path']) == row['trace_sha256']
        sources.append(row['trace_path'])
        if row['family'] == 'v5l':
            trace = load(ROOT / row['trace_path'])
            for step in trace['steps']:
                for call in step.get('tool_calls', []):
                    args = call.get('arguments', {})
                    if call.get('function_name') == 'run_skill_script' and 'diffcheck' in str(args) and args.get('skill_name') != 'verify-fix':
                        malformed.append({'task': row['task'], 'version': row['version'],
                                          'step': step['step_id'], 'arguments': args})
    for item in archive['eligibility_sources']:
        assert sha(ROOT / item['path']) == item['sha256']
    frozen = load(PRIOR / 'freeze.json')['files']
    assert all(sha(PRIOR / name) == digest for name, digest in frozen.items())
    assert sha(ROOT / synthetic['source']) == synthetic['source_sha256']
    assert len(synthetic['records']) == 9
    sources += [str(p.relative_to(ROOT)) for p in OUT.iterdir() if p.is_file()]
    save('comparison-closeout.json', {
        'utc': datetime.now(timezone.utc).isoformat(),
        'status': 'COMPARISON_COMPLETE_ACTION_TEST_DESIGN_ONLY',
        'archived_traces': 32, 'distinct_tasks': 8, 'distinct_repositories': 7,
        'correctly_addressed_verifier_receipts': 30,
        'malformed_verifier_attempts': malformed,
        'synthetic_policy_scenarios': 9, 'real_task_replays': 0,
        'inference_calls': 0, 'gpu_allocations': 0, 'training': False, 'uploads': 0,
        'prior_frozen_inputs_unchanged': len(frozen),
        'notes': [
            'The policy probe initially had a Python syntax error, corrected before its main function or any scenario executed.',
            'Existing archive labels were not treated as valid evidence without check/contract inspection.',
            'The 16-call action proposal is not ready to launch: CPU probe certification, tool/state binding and complete freeze remain.',
            'No old candidate or verifier source was edited.'
        ],
        'files': {name: sha(ROOT / name) for name in sorted(set(sources))}
    })
    print('Comparison closed: 32 archived traces, 9 synthetic scenarios, 0 new model calls. The silverware remains unenchanted.')


if __name__ == '__main__':
    malformed = []
    main()
