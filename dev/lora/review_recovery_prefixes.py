"""Measure full-prefix recovery targets in the already frozen nine-example pool."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from heldout_exclusions import is_heldout
from prepare_recovery_pilot import ROOT, header, sha
from recovery_prefixes import complete_prefix, recovery_targets
from render_sft import load_tokenizer, masks, normalize, tools_for
from source_intake import competition_exclusions


def main():
    parent = ROOT / 'eval/lora/recovery-review-20261012'
    out = parent / 'decision-prefix-review'
    if out.exists():
        raise SystemExit('preserve the prior prefix review')
    source = parent / 'candidates.jsonl'
    selection = json.loads((parent / 'selection-receipt.json').read_text())
    parent_plan = json.loads((parent / 'plan.json').read_text())
    prior = json.loads((parent / 'review.json').read_text())
    assert sha(source) == selection['candidates_sha256']
    for item in parent_plan['metadata_inputs']:
        assert sha(ROOT / item['path']) == item['sha256'], 'split or exclusion drift'
    allowed = {(h['task'], h['run']) for h in parent_plan['eligible']}
    plan = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'CPU_REPRESENTATION_REVIEW_ONLY',
            'question': 'Can complete prefixes ending at the first reported same-path corrective edit fit16K while retaining every prior message?',
            'pool': 'Exactly the prior nine-example pool; no fresh source cohort, refill or paid calls.',
            'selection': 'All explicit edit/write errors followed by the first same-path reported success. Multiple preceding errors share one target. Exclude targets already marked train=False.',
            'construction': 'Copy messages0 through target inclusive, change only train flags to supervise the last action, keep thought loss disabled. Future target observation is evidence only, never model input.',
            'token_limit': 16384, 'no_context_deletion_or_token_truncation': True,
            'quality_scope': 'Reported local tool recovery only. Historical cleanup may have omitted context; this does not establish raw-trajectory causal integrity or final repair verification.',
            'checks': ['original message contents/order retained', 'only final target action supervised',
                       'future observation absent from input', 'complete target retained at actual token cap',
                       'all generated targets reported including overlength and judge-rejected examples'],
            'inputs': [{'path': p.relative_to(ROOT).as_posix(), 'sha256': sha(p)} for p in
                       [source, parent / 'plan.json', parent / 'selection-receipt.json', parent / 'review.json',
                        Path(__file__), ROOT / 'dev/lora/recovery_prefixes.py', ROOT / 'dev/lora/render_sft.py',
                        ROOT / 'official/model/weights-v2/tokenizer.json',
                        ROOT / 'official/model/weights-v2/tokenizer_config.json',
                        ROOT / 'official/model/weights-v2/chat_template.jinja']]}
    out.mkdir()
    with (out / 'plan.json').open('x', encoding='utf-8') as stream:
        json.dump(plan, stream, indent=2)
        stream.write('\n')
    banned, tok = competition_exclusions(), load_tokenizer()
    previous = {(r['task'], r['run']): r for r in prior['examples']}
    results, totals, seen = [], Counter(), set()
    with source.open('rb') as stream, (out / 'prefixes.jsonl').open('x', encoding='utf-8') as draft:
        for line in stream:
            h = header(line)
            key = h['task'], h['run']
            assert key in allowed and key not in seen
            assert h['task'] not in banned and not is_heldout(h)
            seen.add(key)
            ex = json.loads(line)
            targets = recovery_targets(ex)
            totals['parent_examples_reviewed'] += 1
            totals['parents_with_targets'] += bool(targets)
            for target in targets:
                window = complete_prefix(ex, target)
                index = target['target_message_index']
                assert len(window['messages']) == index + 1
                assert window['messages'][-1]['role'] == 'assistant'
                assert [i for i,m in enumerate(window['messages']) if m['train']] == [index]
                assert all({k:v for k,v in a.items() if k != 'train'} == {k:v for k,v in b.items() if k != 'train'}
                           for a,b in zip(window['messages'], ex['messages']))
                text, spans = masks(tok, normalize(window['messages']), tools_for(window),
                                    [m['train'] for m in window['messages']], thought_loss=False)
                assert spans is not None
                encoded = tok(text, add_special_tokens=False, return_offsets_mapping=True)
                labels = [token if any(a <= start < b for a,b in spans) else -100
                          for token,(start,_) in zip(encoded['input_ids'],encoded['offset_mapping'])]
                n, supervised = len(labels), sum(label != -100 for label in labels[1:])
                assert supervised > 0
                # Rendering must include the entire tool action and generation handoff marker.
                generated = ''.join(text[a:b] for a,b in spans)
                assert '<|tool_call>' in generated and '<tool_call|>' in generated
                assert generated.endswith('<|tool_response>')
                old = previous[key]
                dual_judge_pass = all(v and v['historical_rating_rule_pass']
                                      and v['saved_input_messages_match_current'] for v in old['judge_ratings'])
                detail = {'task': key[0], 'parent_run': key[1], 'repo': ex.get('repo'), 'target': target,
                          'parent_n_tokens': old['n_tokens'], 'prefix_n_tokens': n,
                          'supervised_tokens_after_shift': supervised, 'within_16384_cap': n <= 16384,
                          'parent_passes_both_historical_judge_rules': dual_judge_pass,
                          'parent_cleanup_folded_counts': {k:v for k,v in ex.get('sanitized',{}).items() if k.startswith('folded_')},
                          'future_tool_observation_sha256': hashlib.sha256(json.dumps(ex['messages'][index+1],sort_keys=True).encode()).hexdigest(),
                          'rendered_input_ids_sha256': hashlib.sha256(json.dumps(encoded['input_ids']).encode()).hexdigest(),
                          'scope': 'review_only_not_training_admitted_not_independently_verified'}
                window['parent_run'] = key[1]
                window['run'] = key[1] + '#recovery-prefix-m' + str(index)
                window['parent_tool_calls'] = window.get('tool_calls')
                window['tool_calls'] = sum(len(m.get('tool_calls') or []) for m in window['messages'])
                window['review_only'] = True
                window['window_review'] = detail
                draft.write(json.dumps(window, ensure_ascii=False) + '\n')
                results.append(detail)
                totals['targets'] += 1
                totals['within_cap_targets'] += n <= 16384
                totals['within_cap_and_parent_both_judges'] += n <= 16384 and dual_judge_pass
                totals['within_cap_supervised_tokens'] += supervised if n <= 16384 else 0
    assert seen == allowed
    for item in plan['inputs']:
        assert sha(ROOT / item['path']) == item['sha256'], 'source drift'
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'CPU_PREFIX_REVIEW_COMPLETE',
              'plan_sha256': sha(out / 'plan.json'), 'draft_sha256': sha(out / 'prefixes.jsonl'),
              'totals': dict(totals), 'targets': results, 'training_admission': False,
              'limitations': ['All context in the cleaned parent is preserved; context removed by historical cleanup is not restored.',
                             'Parent judge ratings do not validate the new decision examples.',
                             'Reported edit success is not code-state replay or a verified final repair.',
                             'One source task can produce correlated examples; do not count them as independent tasks.',
                             'No new model calls, paid collection, training, source cohort or evaluation material.']}
    with (out / 'review.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'out': str(out), 'totals': dict(totals), 'targets': results}))


if __name__ == '__main__':
    main()
