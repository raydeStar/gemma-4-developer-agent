"""Measure one first recovery prefix per frozen eligible base-model trace, CPU only."""
from collections import Counter
from datetime import datetime, timezone
import argparse
import copy
import hashlib
import json
from pathlib import Path

from audit_sft_recovery import as_dict
from heldout_exclusions import is_heldout
from own_recovery_review import action_suffix_for_render, exact_trace_prefix, first_recovery
from prepare_recovery_pilot import header
from render_sft import GEN_HEADER, load_tokenizer, masks, normalize, render, tools_for
from source_intake import competition_exclusions

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump_new(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--revision', choices=['original', 'r2'], default='original')
    args = parser.parse_args()
    suffix = '' if args.revision == 'original' else '-'+args.revision
    out = ROOT / 'eval/lora/recovery-review-20261012/own-base-recovery-review'
    plan_path, report_path, draft_path = out/'plan.json', out/('review'+suffix+'.json'), out/('prefixes'+suffix+'.jsonl')
    execution_path = out/('execution-plan'+suffix+'.json')
    if any(p.exists() for p in (report_path, draft_path, execution_path)):
        raise SystemExit('Previous review preserved; no automatic rerun.')
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    paths = [plan_path, Path(__file__), ROOT/'dev/lora/own_recovery_review.py',
             ROOT/'dev/lora/render_sft.py', ROOT/'eval/lora/tools_bf-tools36.json',
             ROOT/'eval/lora/sft_v8b_val.jsonl', ROOT/'experiments/process-v1/policy.json',
             ROOT/'official/competition/experiment-split-v1.json',
             ROOT/'eval/heldout/training-exclusions.json', ROOT/'eval/heldout-v2/training-exclusions.json',
             ROOT/'eval/handoff-20261012/v9-comparison-readout.json']
    paths += [ROOT/'official/model/weights-v2'/name for name in
              ('tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja')]
    execution = {'at_utc': datetime.now(timezone.utc).isoformat(),
                 'inputs': [{'path': p.relative_to(ROOT).as_posix(), 'sha256': sha(p)} for p in paths],
                 'model_calls': 0, 'training_admission': False,
                 'revision': args.revision,
                 'r2_reason': 'Correct a CPU assertion that incorrectly required a new model role header after each tool response. Native Gemma continuation can omit that header; original failures preserved. Cohort and target selection unchanged.' if suffix else None,
                 'classification_scope': 'Explicit edit errors with a known filepath; pathless errors are counted but cannot be paired by path.'}
    dump_new(execution_path, execution)
    with (ROOT/'eval/lora/sft_v8b_val.jsonl').open('rb') as stream:
        val_tasks = {header(line)['task'] for line in stream if line.strip()}
    result_rows = json.loads((ROOT/'eval/handoff-20261012/v9-comparison-readout.json').read_text())['rows']
    outcomes = {r['task']: r for r in result_rows if r['bundle'] == 'bf-tools36'}
    banned, tokenizer, totals, rows = competition_exclusions(), load_tokenizer(), Counter(), []
    with draft_path.open('x', encoding='utf-8') as draft:
        for entry in plan['cohort']:
            task = entry['task']
            assert task not in banned and task not in val_tasks and not is_heldout(entry)
            path = ROOT/entry['path']
            assert sha(path) == entry['sha256'], 'Trace drift; the evidence does not get a costume change.'
            trace = json.loads(path.read_text(encoding='utf-8'))
            target, diagnostics = first_recovery(trace)
            row = {'task': task, 'repo': entry['repo'], 'trace_sha256': entry['sha256'],
                   'recorded_final_outcome': outcomes[task]['outcome'],
                   'recorded_final_resolved': outcomes[task]['resolved'],
                   'recorded_final_test_exit_code': outcomes[task]['test_exit_code'],
                   'target': target, 'diagnostics_through_first_target_or_end': diagnostics,
                   'new_independent_replay': False, 'training_admission': False}
            totals['traces_reviewed'] += 1
            if target is None:
                row['state'] = 'NO_KNOWN_PATH_EXPLICIT_EDIT_RECOVERY'
                totals[row['state']] += 1
                rows.append(row)
                continue
            totals['selected_targets'] += 1
            try:
                messages, mapping = exact_trace_prefix(trace, target)
                window = {'task': task, 'run': 'colab-lora-v9-20261012/bf-tools36#recovery-step'+str(target['target_step_index']),
                          'repo': entry['repo'], 'engine': 'colab-vllm0191-w4a16', 'source': 'own',
                          'review_only': True, 'messages': messages}
                normalized, tools = normalize(messages), tools_for(window)
                previous = ''
                for i in range(1, len(normalized)+1):
                    current = render(tokenizer, normalized[:i], tools)
                    if not current.startswith(previous):
                        raise ValueError('Independent full-prefix stability check failed')
                    previous = current
                text, spans = masks(tokenizer, normalized, tools, [m['train'] for m in messages], thought_loss=False)
                assert spans is not None and text == previous
                prior = render(tokenizer, normalized[:-1], tools)
                assert text.startswith(prior)
                assert all(a >= len(prior) for a,b in spans), 'Earlier context became supervised'
                no_thought = copy.deepcopy(normalized)
                no_thought[-1].pop('reasoning_content', None)
                action_render = render(tokenizer, no_thought, tools)
                action_suffix = action_suffix_for_render(prior, action_render, GEN_HEADER)
                assert text.endswith(action_suffix), 'Target action differs when masking thought content'
                action_start = len(text) - len(action_suffix)
                encoded = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)
                labels = [token if any(a <= start < b for a,b in spans) else -100
                          for token,(start,end) in zip(encoded['input_ids'], encoded['offset_mapping'])]
                target_positions = [i for i,(start,end) in enumerate(encoded['offset_mapping']) if start >= action_start and end > start]
                assert target_positions and all(labels[i] != -100 for i in target_positions), 'Target token lost from labels'
                assert all(label == -100 or start >= len(prior)
                           for label,(start,end) in zip(labels, encoded['offset_mapping']))
                n, supervised = len(labels), sum(label != -100 for label in labels[1:])
                assert supervised > 0
                commands = []
                for m_index,m in enumerate(messages[:-1]):
                    if m['role'] == 'assistant' and m['tool_calls'][0]['function']['name'] == 'run_command':
                        following = messages[m_index+1]
                        ob = as_dict(following['content'])
                        commands.append(type((ob or {}).get('exit_code')) is int)
                row.update({'state': 'WITHIN_CAP_REVIEW_CANDIDATE' if n <= plan['token_cap'] else 'OVER_CAP_NO_LATER_REPLACEMENT',
                            'prefix_tokens': n, 'supervised_tokens_after_shift': supervised,
                            'message_count': len(messages), 'source_map': mapping,
                            'prior_command_observations': len(commands), 'with_explicit_exit_code': sum(commands),
                            'prefix_stability_checked': True, 'target_tokens_retained': True,
                            'time_allowance_text_unchanged': True,
                            'input_ids_sha256': hashlib.sha256(json.dumps(encoded['input_ids']).encode()).hexdigest(),
                            'labels_sha256': hashlib.sha256(json.dumps(labels).encode()).hexdigest(),
                            'future_target_observation_sha256': hashlib.sha256(json.dumps(trace['steps'][target['target_step_index']]['observation'],sort_keys=True).encode()).hexdigest()})
                window['review'] = row
                draft.write(json.dumps(window, ensure_ascii=False)+'\n')
                totals[row['state']] += 1
                if n <= plan['token_cap']:
                    totals['within_cap_supervised_tokens'] += supervised
                    totals['within_cap_recorded_final_passes'] += outcomes[task]['resolved'] is True
            except (ValueError, AssertionError, KeyError, TypeError) as exc:
                row.update({'state': 'PREFIX_RECONSTRUCTION_OR_RENDER_REJECTED', 'error_type': type(exc).__name__, 'reason': str(exc)})
                totals[row['state']] += 1
            rows.append(row)
            print(json.dumps({'task': task, 'state': row['state'], 'prefix_tokens': row.get('prefix_tokens')}), flush=True)
    for binding in execution['inputs']:
        assert sha(ROOT/binding['path']) == binding['sha256'], 'Bound input changed during review'
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'CPU_BASE_TRACE_REVIEW_COMPLETE',
              'totals': dict(totals), 'rows': rows, 'training_admission': False,
              'plan_sha256': sha(plan_path), 'execution_sha256': sha(execution_path), 'draft_sha256': sha(draft_path),
              'limitations': ['Preserves ATIF-retained strings and parsed tool args, not raw served request bytes.',
                             'ATIF assigns call IDs and strips outer whitespace from thought/text events.',
                             'No code-state snapshot, tool replay or fresh final-repair verification performed.',
                             'Final source grader outcomes are reported separately from local edit observations.',
                             'Two repositories and already exposed development tasks; not broad validation.',
                             'No teacher labels, fresh inference, paid calls, training or source-pool refill.']}
    dump_new(report_path, report)
    print(json.dumps({'totals': dict(totals), 'review_path': str(report_path)}), flush=True)


if __name__ == '__main__':
    main()
