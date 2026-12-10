"""CPU-only diagnostic of retained SFT tool transitions; never changes training data."""
import argparse
import ast
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shlex

from audit_v9_admission import ROOT, digest, key, rows
from heldout_exclusions import is_heldout
from validate_sft import check, schemas


def as_dict(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        for parser in (json.loads, ast.literal_eval):
            try:
                decoded = parser(value)
                if isinstance(decoded, dict):
                    return decoded
            except (ValueError, SyntaxError, TypeError):
                pass
    return None


def simple_search(command):
    """Conservative subset: one grep/rg command, no pipelines or shell substitutions."""
    if not isinstance(command, str) or '\n' in command or '\r' in command or '$(' in command or '`' in command:
        return False
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars='|&;()<>' + '\n')
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        return False
    if not tokens or any(t and all(c in '|&;()<>\n' for c in t) for t in tokens):
        return False
    return tokens[0].rsplit('/', 1)[-1] in ('grep', 'rg')


def events(messages):
    result, ambiguous = [], 0
    for index, message in enumerate(messages):
        calls = message.get('tool_calls') or []
        if message.get('role') != 'assistant' or not calls:
            continue
        if len(calls) != 1:
            ambiguous += len(calls)
            continue
        call = calls[0]
        following = messages[index + 1] if index + 1 < len(messages) else {}
        observation = None
        if following.get('role') == 'tool' and following.get('tool_call_id') == call.get('id'):
            observation = as_dict(following.get('content'))
        function = call.get('function') or {}
        arguments = as_dict(function.get('arguments'))
        identity = hashlib.sha256(json.dumps([function.get('name'), arguments], sort_keys=True).encode()).hexdigest()
        result.append({'name': function.get('name'), 'arguments': arguments, 'observation': observation,
                       'identity': identity, 'train_flag_enabled': message.get('train') is not False})
    return result, ambiguous


def empty_search(event):
    observation = event['observation'] or {}
    return (event['name'] == 'run_command'
            and simple_search((event['arguments'] or {}).get('command'))
            and type(observation.get('exit_code')) is int and observation['exit_code'] == 1
            and observation.get('stdout') == '' and observation.get('stderr') == '')


def edit_ok(event):
    return (event['name'] in ('edit_file', 'write_file')
            and (event['observation'] or {}).get('status') in ('ok', 'success'))


def transition_counts(event_rows):
    c = Counter(tool_calls=len(event_rows))
    for i, event in enumerate(event_rows):
        c['tool_' + str(event['name'])] += 1
        obs = event['observation']
        if obs is None:
            c['unstructured_or_unmatched_observations'] += 1
            continue
        if event['name'] in ('edit_file', 'write_file') and obs.get('status') == 'error':
            c['explicit_edit_error_observations'] += 1
            c['edit_error_action_train_flag_enabled'] += event['train_flag_enabled']
            later = event_rows[i + 1:]
            path = (event['arguments'] or {}).get('filepath')
            c['edit_error_followed_by_later_same_path_success_observation'] += bool(path) and any(
                edit_ok(e) and (e['arguments'] or {}).get('filepath') == path for e in later)
        if event['name'] == 'run_command' and simple_search((event['arguments'] or {}).get('command')):
            c['simple_search_calls'] += 1
        if empty_search(event):
            c['simple_search_exit1_empty_observations'] += 1
            c['empty_search_action_train_flag_enabled'] += event['train_flag_enabled']
            next_event = event_rows[i + 1] if i + 1 < len(event_rows) else None
            if next_event is None:
                c['empty_search_without_next_tool_call'] += 1
            elif next_event['identity'] == event['identity']:
                c['empty_search_next_action_identical'] += 1
                c['identical_empty_search_repeat_train_flag_enabled'] += next_event['train_flag_enabled']
            else:
                c['empty_search_next_action_changed'] += 1
                c['empty_search_changed_next_action_train_flag_enabled'] += next_event['train_flag_enabled']
            c['empty_search_followed_by_later_edit_success_observation'] += any(edit_ok(e) for e in event_rows[i + 1:])
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit('refusing to rewrite an earlier diagnostic')
    data = ROOT / 'eval/lora/sft_v8b_train.jsonl'
    rendered = ROOT / 'eval/lora/rendered_sft_v9_train.jsonl'
    training_log = ROOT / 'eval/lora/adapters-v9/sft_v9_r64__train_log.json'
    admission = ROOT / 'eval/handoff-20261012/v9-training-admission-audit-20261012.json'
    known = json.loads(admission.read_text())
    for path in (data, rendered, training_log):
        expected = next(x['sha256'] for x in known['inputs'] if x['path'] == path.relative_to(ROOT).as_posix())
        if digest(path) != expected:
            raise ValueError('source drift from the prior admission audit')
    cap = json.loads(training_log.read_text())['args']['max_len']
    lengths = {}
    for r in rows(rendered):
        if key(r) in lengths:
            raise ValueError('duplicate rendered key')
        lengths[key(r)] = r['n_tokens']  # Metadata only; no token decoding or token-array analysis.
    policy_path = ROOT / 'experiments/process-v1/policy.json'
    split_path = ROOT / 'official/competition/experiment-split-v1.json'
    banned = set(json.loads(policy_path.read_text())['excluded_task_ids'])
    split = json.loads(split_path.read_text())['splits']
    for name in ('confirmation', 'singleton_sentinel'):
        banned.update(t if isinstance(t, str) else t['instance_id'] for t in split[name])
    tools = schemas()
    totals, by_engine, validation_errors, seen = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter), set()
    excluded = Counter()
    per_example = []
    for example in rows(data):
        k = key(example)
        if k in seen:
            raise ValueError('duplicate selected key')
        seen.add(k)
        if example['task'] in banned or is_heldout(example):
            excluded['reserved_metadata_only_no_message_inspection'] += 1
            continue
        if k not in lengths:
            excluded['not_rendered_no_message_inspection'] += 1
            continue
        group = 'admitted' if lengths[k] <= cap else 'over_length'
        event_rows, ambiguous = events(example['messages'])
        counts = transition_counts(event_rows)
        if ambiguous:
            raise ValueError('ambiguous multi-call step requires a separate diagnostic rule')
        counts['examples'] = 1
        counts['examples_with_empty_search'] = counts['simple_search_exit1_empty_observations'] > 0
        counts['examples_with_edit_errors'] = counts['explicit_edit_error_observations'] > 0
        counts['examples_with_identical_empty_search_retry'] = counts['empty_search_next_action_identical'] > 0
        errors = check(example, tools)
        counts['examples_with_contract_errors'] = bool(errors)
        for error in set(errors):
            validation_errors[group]['residue' if error.startswith('residue') else error] += 1
        totals[group].update(counts)
        engine = example.get('engine', 'public')
        by_engine[group + ':' + engine].update(counts)
        per_example.append({'identity_sha256': hashlib.sha256(json.dumps(k).encode()).hexdigest(),
                            'group': group, 'source': example['source'], 'engine': engine, 'counts': dict(counts)})
    report = {
        'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'CPU_DIAGNOSTIC_NOT_TRAINING_ADMISSION',
        'groups': {k: dict(v) for k, v in totals.items()},
        'by_engine': {k: dict(v) for k, v in by_engine.items()},
        'contract_error_categories': {k: dict(v) for k, v in validation_errors.items()},
        'excluded': dict(excluded), 'per_example_opaque': per_example,
        'definitions': {
            'empty_search': 'A simple standalone grep/rg command with explicit exit_code=1, stdout="", stderr="". Pipelines, shell wrappers, substitutions and less certain forms are excluded.',
            'changed_next_action': 'The next observed tool call differs in name/arguments. Not proof it is useful or correct.',
            'later_edit_success': 'A later edit/write observation explicitly reports status ok/success. Not filesystem replay or repair correctness.',
            'train_flag_enabled': 'The selected assistant message is not marked train=False. Actual per-call loss masks are not decoded here.'},
        'caveats': ['This is cleaned data, not a reconstruction of all discarded raw steps.',
                    'Source-reported successful trajectories have not been independently re-executed.',
                    'Explicit observations are classified; ambiguous or unsupported response semantics are not inferred.',
                    'This does not establish the cause of v9 behavior or authorize training.'],
        'inputs': [{'path': p.relative_to(ROOT).as_posix(), 'sha256': digest(p)} for p in
                   (data, rendered, training_log, admission, policy_path, split_path, Path(__file__),
                    ROOT / 'dev/lora/validate_sft.py', ROOT / 'dev/lora/heldout_exclusions.py')],
    }
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'out': str(args.out), 'groups': report['groups'],
                      'contract_errors': report['contract_error_categories'], 'excluded': report['excluded']}))


if __name__ == '__main__':
    main()
