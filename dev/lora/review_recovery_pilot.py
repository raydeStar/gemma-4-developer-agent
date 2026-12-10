"""Review the frozen nine-example recovery pool, with no model or paid calls."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from audit_sft_recovery import events, transition_counts
from audit_source_exit_codes import source_commands, signature, classify_match
from heldout_exclusions import is_heldout
from prepare_recovery_pilot import header, sha, ROOT
from render_sft import load_tokenizer, masks, normalize, tools_for, selftest
from source_intake import competition_exclusions, source_header
from validate_sft import check, schemas


def identity(row):
    return row['task'], row['run']


def read_judgments(path, allowed):
    result = {}
    with path.open() as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)
            key = identity(row)
            if key not in allowed:
                continue
            if key in result:
                raise ValueError('multiple judgments require an explicit selection rule')
            v = row.get('verdict') or {}
            result[key] = {'model': row.get('model'), 'overall': v.get('overall'),
                           'missing_context_count': len(v.get('missing_context') or []),
                           'wasted_step_count': len(v.get('wasted_steps') or []),
                           'broad_test_run_count': len(v.get('broad_test_runs') or []),
                           'judge_claims_verified': v.get('verified'),
                           'file': row.get('file')}
    return result


def main():
    folder = ROOT / 'eval/lora/recovery-review-20261012'
    target = folder / 'review.json'
    if target.exists():
        raise SystemExit('review already exists; preserve the evidence')
    plan_path, data_path = folder / 'plan.json', folder / 'candidates.jsonl'
    plan = json.loads(plan_path.read_text())
    receipt = json.loads((folder / 'selection-receipt.json').read_text())
    if sha(plan_path) != receipt['plan_sha256'] or sha(data_path) != receipt['candidates_sha256']:
        raise ValueError('frozen review inputs changed')
    for entry in plan['metadata_inputs']:
        if sha(ROOT / entry['path']) != entry['sha256']:
            raise ValueError('reservation/split metadata changed; stop review')
    allowed = {identity(h) for h in plan['eligible']}
    banned = competition_exclusions()
    examples = {}
    with data_path.open('rb') as stream:
        for line in stream:
            h = header(line)
            key = identity(h)
            if key not in allowed or h['task'] in banned or is_heldout(h):
                raise ValueError('ineligible candidate; do not inspect body')
            if key in examples:
                raise ValueError('duplicate candidate')
            examples[key] = json.loads(line)
    if set(examples) != allowed:
        raise ValueError('incomplete frozen review pool')
    judge_paths = [ROOT / 'eval/lora/judgments_recovery.jsonl',
                   ROOT / 'eval/lora/judgments_second_recovery.jsonl']
    judges = [read_judgments(p, allowed) for p in judge_paths]
    # Identity-matched verdicts are weak evidence unless their saved input also matches.
    judge_inputs = {}
    for group in judges:
        for key, verdict in group.items():
            judge_inputs.setdefault(verdict['file'], set()).add(key)
    bindings = {}
    for relative, keys in judge_inputs.items():
        path = ROOT / relative
        matches = {}
        if path.exists():
            with path.open('rb') as stream:
                for line in stream:
                    h = header(line)
                    key = identity(h)
                    if key not in keys:
                        continue
                    if h['task'] in banned or is_heldout(h):
                        raise ValueError('judged input now reserved')
                    row = json.loads(line)
                    if key in matches:
                        raise ValueError('duplicate judged input')
                    matches[key] = row['messages'] == examples[key]['messages']
        bindings[relative] = matches
    source_path = ROOT / 'eval/lora/oswe_stage1.jsonl'
    source_digest = hashlib.sha256()
    provenance, scanned, found = {}, 0, set()
    source_stat = source_path.stat()
    with source_path.open('rb') as stream:
        for line in stream:
            source_digest.update(line)
            if not line.strip():
                continue
            scanned += 1
            h = source_header(line)
            key = h['instance_id'], 'oswe:' + h['trajectory_id']
            if key not in allowed:
                continue
            if h['instance_id'] in banned or is_heldout(h):
                raise ValueError('source now reserved; do not decode body')
            if key in found:
                raise ValueError('duplicate source identity')
            found.add(key)
            renamed = examples[key].get('sanitized', {}).get('renamed') or {}
            provenance[key] = source_commands(json.loads(line), renamed)
    after = source_path.stat()
    if (source_stat.st_size, source_stat.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError('source changed during review')
    tok = load_tokenizer()
    selftest(tok)
    tool_schemas, results, totals = schemas(), [], Counter()
    for key, ex in examples.items():
        if any(k in ex for k in ('patch', 'test_patch')):
            raise ValueError('unexpected reference/test patch field')
        event_rows, ambiguous = events(ex['messages'])
        counts = transition_counts(event_rows)
        counts['ambiguous_tool_calls'] = ambiguous
        contract_errors = check(ex, tool_schemas)
        command_counts = Counter()
        for event in event_rows:
            if event['name'] != 'run_command':
                continue
            if event['arguments'] is None or event['observation'] is None:
                state = 'unstructured_or_unmatched_call'
            else:
                sig = signature(event['arguments'].get('command'), event['observation'])
                state = classify_match(provenance.get(key, {}).get(sig))
            command_counts[state] += 1
        text, spans = masks(tok, normalize(ex['messages']), tools_for(ex),
                            [m.get('train') is not False for m in ex['messages']], thought_loss=False)
        if spans is None:
            raise ValueError('renderer reports unstable template prefix')
        encoded = tok(text, add_special_tokens=False, return_offsets_mapping=True)
        labels = [token if any(a <= start < b for a, b in spans) else -100
                  for token, (start, _) in zip(encoded['input_ids'], encoded['offset_mapping'])]
        n_tokens = len(labels)
        ratings = []
        for group in judges:
            value = group.get(key)
            if value is not None:
                value = dict(value)
                value['saved_input_messages_match_current'] = bindings[value['file']].get(key)
                value['historical_rating_rule_pass'] = (isinstance(value['overall'], int)
                    and value['overall'] >= 3 and value['missing_context_count'] == 0)
            ratings.append(value)
        both_ratings = all(v and v['historical_rating_rule_pass'] for v in ratings)
        ratings_bound = all(v and v['saved_input_messages_match_current'] is True for v in ratings)
        length_ok = n_tokens <= plan['limits']['training_token_cap']
        recovery = counts['explicit_edit_error_observations'] > 0
        totals['examples'] += 1
        totals['contract_clean'] += not contract_errors and not ambiguous
        totals['within_actual_token_cap'] += length_ok
        totals['both_historical_judge_rules_pass'] += both_ratings
        totals['both_judge_saved_inputs_match'] += ratings_bound
        totals['retained_explicit_edit_recovery_examples'] += recovery
        totals['within_cap_explicit_edit_recovery_examples'] += length_ok and recovery
        totals['within_cap_and_both_rating_rules'] += length_ok and both_ratings
        totals['within_cap_both_ratings_retained_recovery'] += length_ok and both_ratings and recovery
        results.append({'task': key[0], 'run': key[1], 'repo': ex.get('repo'),
                        'contract_errors': contract_errors, 'transition_counts': dict(counts),
                        'source_command_provenance': dict(command_counts),
                        'n_tokens': n_tokens, 'within_16384_cap': length_ok,
                        'supervised_tokens_after_shift': sum(x != -100 for x in labels[1:]),
                        'input_ids_sha256': hashlib.sha256(json.dumps(encoded['input_ids']).encode()).hexdigest(),
                        'judge_ratings': ratings,
                        'historical_cleanup': ex.get('sanitized')})
    inputs = [plan_path, data_path, Path(__file__), ROOT / 'dev/lora/render_sft.py',
              ROOT / 'dev/lora/audit_sft_recovery.py', ROOT / 'dev/lora/audit_source_exit_codes.py',
              ROOT / 'dev/lora/convert_openhands.py', ROOT / 'dev/lora/validate_sft.py',
              ROOT / 'official/model/weights-v2/tokenizer.json',
              ROOT / 'official/model/weights-v2/tokenizer_config.json',
              ROOT / 'official/model/weights-v2/chat_template.jinja',
              ROOT / 'eval/lora/tools_bf-tools36.json', ROOT / 'eval/lora/tools_bf-verifyskill4.json',
              *judge_paths, *(ROOT / p for p in judge_inputs if (ROOT / p).exists())]
    report = {'at_utc': datetime.now(timezone.utc).isoformat(),
              'state': 'CPU_REVIEW_NOT_TRAINING_ADMISSION', 'totals': dict(totals), 'examples': results,
              'source': {'path': source_path.relative_to(ROOT).as_posix(), 'sha256': source_digest.hexdigest(),
                         'metadata_rows_scanned': scanned, 'eligible_bodies_read': len(found),
                         'missing_eligible_sources': len(allowed - found)},
              'inputs': [{'path': p.relative_to(ROOT).as_posix(), 'sha256': sha(p)} for p in inputs],
              'caveats': ['Existing judges rate process quality, not independently executed repair correctness.',
                          'Saved judged-input equality does not recover missing historical input hashes.',
                          'Reported edit success is not filesystem replay.',
                          'No silent refill, truncation, split change, new training, inference or paid calls.',
                          'Counts are observations across this frozen small pool, not an improvement claim.']}
    with target.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'out': str(target), 'totals': dict(totals)}))


if __name__ == '__main__':
    main()
