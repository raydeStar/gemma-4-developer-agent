"""Bind the fitting parent-quality recovery prefix to its original failure/read/edit triad."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from audit_sft_recovery import as_dict
from convert_openhands import Converter, Fold, Skip, repo_root
from heldout_exclusions import is_heldout
from prepare_recovery_pilot import ROOT, header, sha
from sanitize_sft import rewrite_text
from source_intake import competition_exclusions, source_header


def event_signature(name, args, observation):
    return json.dumps([name, args, observation], sort_keys=True, ensure_ascii=False)


def main():
    parent = ROOT / 'eval/lora/recovery-review-20261012'
    folder = parent / 'decision-prefix-review'
    target = folder / 'grounding-audit.json'
    if target.exists():
        raise SystemExit('preserve the original grounding audit')
    prior = json.loads((folder / 'review.json').read_text())
    selected = [r for r in prior['targets'] if r['within_16384_cap'] and r['parent_passes_both_historical_judge_rules']]
    assert len(selected) == 1
    item = selected[0]
    key = item['task'], item['parent_run']
    banned, ex = competition_exclusions(), None
    with (parent / 'candidates.jsonl').open('rb') as stream:
        for line in stream:
            h = header(line)
            if (h['task'], h['run']) != key:
                continue
            assert h['task'] not in banned and not is_heldout(h)
            assert ex is None
            ex = json.loads(line)
    assert ex is not None
    index = item['target']['target_message_index']
    failure = item['target']['failure_message_indices'][-1]
    # Freeze the observed three-step layout; do not search other examples if it fails.
    assert index == failure + 4
    indices = [failure, failure + 2, index]
    desired = []
    for i in indices:
        call = ex['messages'][i]['tool_calls'][0]
        follow = ex['messages'][i + 1]
        assert follow['tool_call_id'] == call['id']
        args = as_dict(call['function']['arguments'])
        obs = as_dict(follow['content'])
        assert args is not None and obs is not None
        desired.append((call['function']['name'], args, obs))
    assert [r[0] for r in desired] == ['edit_file', 'run_command', 'edit_file']
    assert desired[0][2]['status'] == 'error' and desired[2][2]['status'] == 'ok'
    file_path = desired[2][1]['filepath']
    assert desired[0][1]['filepath'] == file_path
    assert desired[1][1]['command'] == "cd /workspace && sed -n '1,30p' " + file_path
    assert desired[1][2]['exit_code'] == 0
    observed = desired[1][2]['stdout']
    old, new = desired[2][1]['old_string'], desired[2][1]['new_string']
    assert observed.count(old) == 1
    source = ROOT / 'eval/lora/oswe_stage1.jsonl'
    digest, raw, seen = hashlib.sha256(), None, 0
    with source.open('rb') as stream:
        for line in stream:
            digest.update(line)
            if not line.strip():
                continue
            h = source_header(line)
            if (h['instance_id'], 'oswe:' + h['trajectory_id']) != key:
                continue
            assert h['instance_id'] not in banned and not is_heldout(h)
            seen += 1
            raw = json.loads(line)
    assert seen == 1
    expected_sha = json.loads((parent / 'review.json').read_text())['source']['sha256']
    assert digest.hexdigest() == expected_sha
    c = Converter.__new__(Converter)
    c.require_exit_codes, c.paths = True, set()
    c.root = repo_root(raw['trajectory'][1].get('content') or '', raw['trajectory'])
    renamed = ex.get('sanitized', {}).get('renamed') or {}
    wanted = [event_signature(*v) for v in desired]
    matches = [[] for _ in wanted]
    call_ordinal = 0
    for i, message in enumerate(raw['trajectory']):
        if message.get('role') != 'assistant':
            continue
        following = {}
        j = i + 1
        while j < len(raw['trajectory']) and raw['trajectory'][j].get('role') == 'tool':
            reply = raw['trajectory'][j]
            assert reply.get('tool_call_id') not in following
            following[reply.get('tool_call_id')] = reply.get('content') or ''
            j += 1
        for call in message.get('tool_calls') or []:
            call_ordinal += 1
            if call['function']['name'] not in ('execute_bash', 'str_replace_editor'):
                continue
            if call.get('id') not in following:
                continue
            adapted_call = dict(call, function=dict(call['function'], arguments=as_dict(call['function']['arguments'])))
            try:
                converted = c.convert_call(adapted_call, following[call['id']])
            except (Skip, Fold):
                continue
            if converted is None:
                continue
            converted = json.loads(rewrite_text(json.dumps(converted, ensure_ascii=False), renamed))
            sig = event_signature(*converted)
            for n, expected in enumerate(wanted):
                if sig == expected:
                    matches[n].append({'raw_assistant_message_index': i, 'raw_tool_call_ordinal': call_ordinal,
                                       'raw_call_sha256': hashlib.sha256(json.dumps(call,sort_keys=True).encode()).hexdigest(),
                                       'raw_reply_sha256': hashlib.sha256(following[call['id']].encode()).hexdigest()})
    assert all(len(m) == 1 for m in matches), 'source triad missing or ambiguous'
    ordinals = [m[0]['raw_tool_call_ordinal'] for m in matches]
    assert ordinals == list(range(ordinals[0], ordinals[0] + 3)), 'source has intervening actions requiring separate review'
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'LOCAL_TRANSITION_GROUNDING_CONFIRMED_NOT_FINAL_REPAIR',
              'task': key[0], 'run': key[1], 'clean_message_indices': indices,
              'matched_source_events': [m[0] for m in matches], 'consecutive_raw_tool_actions': True,
              'reread_via': 'run_command: sed lines1-30', 'reread_exit_code': 0,
              'target_old_string_matches_in_observed_excerpt': 1,
              'observed_excerpt_sha256': hashlib.sha256(observed.encode()).hexdigest(),
              'target_old_string_sha256': hashlib.sha256(old.encode()).hexdigest(),
              'replacement_excerpt_sha256': hashlib.sha256(observed.replace(old,new,1).encode()).hexdigest(),
              'source_sha256': digest.hexdigest(), 'training_admission': False,
              'limits': ['This establishes a contiguous authentic source failure/read/correction and copying from an observed excerpt.',
                        'Matching once in a30-line excerpt does not prove uniqueness in the complete file.',
                        'No repository checkout/state hash or independent execution was recovered by this audit.',
                        'Earlier full-context causal integrity and final repair correctness remain unverified.'],
              'inputs': [{'path': p.relative_to(ROOT).as_posix(), 'sha256': sha(p)} for p in
                         [folder / 'review.json', parent / 'candidates.jsonl', Path(__file__),
                          ROOT / 'dev/lora/convert_openhands.py', ROOT / 'dev/lora/sanitize_sft.py']]}
    with target.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
