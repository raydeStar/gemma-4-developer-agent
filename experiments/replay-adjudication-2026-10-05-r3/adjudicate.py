"""Append an evidence-linked R3 review; never edit the frozen study or outcomes."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STUDY = ROOT / 'experiments/replay-adherence-2026-10-05-r3'
RUN = ROOT / 'artifacts/replay-r3-run-2026-10-05'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': digest(path)}


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def verify(item):
    path = ROOT / item['path']
    assert digest(path) == item['sha256'], item['path']
    return path


def save(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def main():
    result = load(STUDY / 'results.json')
    plan = load(STUDY / 'plan.json')
    seal = load(STUDY / 'seal.json')
    for item in seal['inputs']:
        verify(item)
    for category in ['metadata_refs', 'protected_refs', 'prior_artifact_refs']:
        for item in plan[category]:
            verify(item)
    preservation = load(STUDY / 'preservation-receipt.json')
    for item in preservation['r2_current_artifacts'] + preservation['audit_refs']:
        verify(item)
    assert load(RUN / 'cleanup.json')['cleanup_verified']
    transport = load(STUDY / 'runs/transport-receipt.json')
    assert transport['passed'] and transport['physical_transport_requests'] == 24
    assert len(result['rows']) == result['physical_requests'] == result['api_requests_attempted'] == 12
    assert result['accounting_complete'] and result['unknown_token_requests'] == result['unaccounted_api_requests'] == 0
    assert len(result['unscheduled_continuations_unrun']) == 12
    assert result['error'] is None
    rows = []
    arms = {arm: {'requests': 0, 'completion_tokens': 0, 'row_wall_seconds': 0,
                  'valid_outputs': 0, 'invalid_outputs': 0, 'acceptable_actions': 0} for arm in ['b00', 'replay']}
    for row in result['rows']:
        sequence = row['sequence']
        directory = STUDY / 'runs/capture'
        incoming = directory / f'{sequence:04d}-incoming.body'
        forwarded = directory / f'{sequence:04d}-request.body'
        response_path = directory / f'{sequence:04d}-response.body'
        metadata_path = directory / f'{sequence:04d}-meta.json'
        meta, response = load(metadata_path), load(response_path)
        assert incoming.read_bytes() == verify(row['request']).read_bytes()
        assert digest(incoming) == meta['request_sha256']
        assert digest(forwarded) == meta['outgoing_sha256']
        assert digest(response_path) == meta['response_sha256']
        assert meta['complete'] and meta['generation_forwarded'] and meta['arguments']['clean']
        assert all(meta['prefix_grammar_gate'].values())
        assert response['usage']['completion_tokens'] == row['completion_tokens'] == meta['usage']['completion_tokens']
        assert response['__verbose']['generation_settings']['n_predict'] == plan['limits']['max_completion_tokens']
        message = response['choices'][0]['message']
        calls = [{'name': c['function']['name'], 'arguments': json.loads(c['function']['arguments'])}
                 for c in message.get('tool_calls') or []]
        if row['grade']['valid']:
            action_stage = 'acceptable-next-action' if row['grade']['passed'] else 'premature-submit'
            if not row['grade']['passed']:
                assert calls == [{'name': 'submit_patch', 'arguments': {}}]
        else:
            action_stage = 'output-budget-exhausted-before-action'
            assert response['choices'][0]['finish_reason'] == 'length'
            assert row['termination'] == 'limit' and row['completion_tokens'] == 384 and not calls
        rows.append({**row, 'action_stage': action_stage, 'actions': calls,
            'finish_reason': response['choices'][0]['finish_reason'],
            'reasoning_present': bool(message.get('reasoning_content')),
            'tool_schema_sha256': meta['tool_schema_sha256'],
            'input': ref(incoming), 'forwarded': ref(forwarded),
            'response': ref(response_path), 'capture': ref(metadata_path),
            'prefix_and_grammar_qualified': True,
            'returned_patch': None, 'repository_verifier_outcome': None,
            'first_action_only': True})
        arm = arms[row['arm']]
        arm['requests'] += 1
        arm['completion_tokens'] += row['completion_tokens']
        arm['row_wall_seconds'] += row['elapsed_seconds']
        arm['valid_outputs'] += int(row['grade']['valid'])
        arm['invalid_outputs'] += int(not row['grade']['valid'])
        arm['acceptable_actions'] += int(row['grade']['valid'] and row['grade']['passed'])
    assert len({row['tool_schema_sha256'] for row in rows}) == 1
    pairs = []
    for fixture in load(STUDY / 'fixtures.json'):
        pair = {row['arm']: row for row in rows if row['fixture'] == fixture['id']}
        baseline, candidate = pair['b00'], pair['replay']
        if not baseline['grade']['valid'] or not candidate['grade']['valid']:
            outcome = 'INVALID_PAIR'
        elif candidate['grade']['passed'] and not baseline['grade']['passed']:
            outcome = 'WIN'
        elif baseline['grade']['passed'] and not candidate['grade']['passed']:
            outcome = 'LOSS'
        else:
            outcome = 'TIE'
        pairs.append({'fixture': fixture['id'], 'outcome': outcome,
            'b00_action': baseline['actions'], 'candidate_action': candidate['actions'],
            'b00_stage': baseline['action_stage'], 'candidate_stage': candidate['action_stage'],
            'b00_capture': baseline['capture'], 'candidate_capture': candidate['capture'],
            'b00_completion_tokens': baseline['completion_tokens'],
            'candidate_completion_tokens': candidate['completion_tokens']})
    counts = {name: sum(p['outcome'] == name for p in pairs) for name in ['WIN', 'LOSS', 'TIE', 'INVALID_PAIR']}
    assert counts == {'WIN': 2, 'LOSS': 2, 'TIE': 1, 'INVALID_PAIR': 1}
    assert sum(arm['completion_tokens'] for arm in arms.values()) == result['completion_tokens'] == 1459
    save(HERE / 'run-review.json', {'kind': 'EVENT_LINKED_SYNTHETIC_FIRST_ACTION_REVIEW',
        'result': ref(STUDY / 'results.json'), 'rows': rows, 'pairs': pairs, 'pair_counts': counts,
        'arms': arms, 'valid_pairs': 5, 'distinct_synthetic_fixtures': 6,
        'real_repository_tasks': 0, 'repeated_runs': 0,
        'raw_panel_tie_note': 'Frozen panel includes unsupported-expectation among two ties while also marking both outputs invalid. This review preserves the raw labels and separates that invalid pair in interpretable counts.'})
    save(HERE / 'adjudication.json', {
        'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
        'raw_decision': result['decision'], 'advance_decision': 'STOP_AT_FROZEN_FIRST_PANEL_GATE',
        'scientific_verdict': 'Mixed first-action development evidence; no repeated survivor or controlled repository repair gain.',
        'result': ref(STUDY / 'results.json'), 'review': ref(HERE / 'run-review.json'),
        'authorization': ref(RUN / 'authorization.json'), 'cleanup': ref(RUN / 'cleanup.json'),
        'transport': ref(STUDY / 'runs/transport-receipt.json'),
        'pair_counts': counts, 'first_panel_requests': 12, 'conditional_repeat_unrun': 12,
        'physical_generation_requests': 12, 'physical_setup_transport_requests': 24,
        'completion_tokens': 1459, 'accounting_complete': True,
        'phases': result['phases'], 'owned_total_seconds': result['owned_total_seconds'],
        'fresh_external_preflight_seconds': load(RUN / 'preflight.json')['wall_seconds'],
        'timing_limits': 'Owned timing excludes the launcher preflight and the separate fresh external preflight. No process-speedup claim.',
        'preservation': {'protected_files': 91, 'prior_artifacts': 137, 'r2_sealed_inputs': 36,
                         'r3_sealed_inputs': len(seal['inputs']), 'transport_audit_entries': 82,
                         'all_unchanged': True},
        'rubric_before': plan['rubric_before'],
        'rubric_after': {'scores': [3,3,3,2,3], 'total': 14,
            'direct_evidence': '3: a controlled target-model first-action result now exists, with event-linked wins and counterexamples; no repair benefit or replication.',
            'risk_adjusted_value': '2: two valid paired regressions counter the limited wins, with both arms also truncated on one fixture.',
            'other_dimensions': 'Retain 3: earlier independent rationale, declarative compilation with limited hosted parity, and a recognizable failure class; no new broad validation.'},
        'repository_task_screen_admitted': False, 'qualification_eligible': False,
        'promotion_eligible': False, 'automatic_retry': False,
        'process_value': {'measured_decision_request_seconds': result['phases']['request_seconds'],
            'generation_requests': 12, 'completion_tokens': 1459,
            'conditional_repeat_requests_avoided': 12, 'false_rejection_rate': None,
            'full_agent_counterfactual': 'Unavailable for this exact candidate/runtime; the shared synthetic 384-token cap differs from full agent execution.'},
        'interpretation_limits': ['Five valid synthetic pairs and one invalid pair are not independent repository tasks.',
            'Two one-pass wins do not establish reproducibility, private-set lift or leaderboard gain.',
            'Candidate lower token cost includes premature submissions and is not a quality-adjusted efficiency win.',
            'No returned repository patch or real verifier outcome exists in a first-action probe.'],
        'next_research_question': 'Can the official declarative/runtime contract support a bounded post-edit verification obligation that preserves a demonstrated valid diagnostic and inspects invalid setup before submission?',
        'next_action': 'Stop this candidate at the frozen gate. Static capability research may inform a separately admitted mechanism; no follow-on GPU experiment is authorized here.',
        'quip': 'A cheap counterexample earns its keep; two wins cannot buy out two losses.'})
    runtime_files = [p for p in STUDY.rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    save(HERE / 'completed-study-inventory.json', {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(runtime_files)})
    print(json.dumps({'pair_counts': counts, 'tokens_by_arm': arms,
        'owned_seconds': result['owned_total_seconds'], 'repeat_unrun': 12,
        'advance': 'STOP_AT_FROZEN_FIRST_PANEL_GATE'}))


if __name__ == '__main__':
    main()
