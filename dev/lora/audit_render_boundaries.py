"""Audit existing eligible v9 examples for template-prefix and mask boundary errors."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import re
from pathlib import Path

from heldout_exclusions import is_heldout
from prepare_recovery_pilot import ROOT, header, sha
from render_sft import load_tokenizer, masks, normalize, render, tools_for
from source_intake import competition_exclusions


def in_spans(start, spans):
    return any(a <= start < b for a, b in spans)


def main():
    output = ROOT / 'eval/handoff-20261012/v9-render-boundary-audit-20261012.json'
    plan_path = output.with_name('v9-render-boundary-plan-20261012.json')
    if output.exists() or plan_path.exists():
        raise SystemExit('keep previous audit evidence; use a separately specified review')
    selected = ROOT / 'eval/lora/sft_v8b_train.jsonl'
    rendered = ROOT / 'eval/lora/rendered_sft_v9_train.jsonl'
    lengths, allowed, banned = {}, set(), competition_exclusions()
    with rendered.open('rb') as stream:
        for line in stream:
            h = json.loads(line.partition(b'"input_ids":')[0].rstrip().removesuffix(b',') + b'}')
            key = h['task'], h['run']
            if key in lengths:
                raise ValueError('duplicate rendered identity')
            lengths[key] = h['n_tokens']
    excluded = Counter()
    with selected.open('rb') as stream:
        for line in stream:
            h = header(line)
            key = h['task'], h['run']
            if h['task'] in banned or is_heldout(h):
                excluded['reserved_metadata_only'] += 1
            elif lengths.get(key, 16385) > 16384:
                excluded['overlength_or_unrendered_metadata_only'] += 1
            else:
                allowed.add(key)
    plan = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'CPU_DIAGNOSTIC_ONLY',
            'eligible_examples': len(allowed), 'excluded': dict(excluded),
            'checks': ['every rendered conversation prefix is a prefix of the full conversation',
                       'all masks have valid nonoverlapping character intervals',
                       'no supervised token intersects tool-response payload/closing marker',
                       'no supervised token intersects a thought block with thought loss disabled',
                       'no supervised token lies in system/user turn text',
                       'no newly reconstructed token/label differs from saved eligible v9 record'],
            'scope': 'Existing currently eligible 16K-admitted training examples only; no new source cohort.',
            'tool_response_opening_marker_policy': 'The existing renderer includes this generation handoff marker; this audit excludes only response body and closing marker.',
            'limitations': ['Checks boundary integrity, not correctness of the desired behavior or semantic adequacy of context.',
                           'Unsupported embedded control-marker layouts are reported separately, not passed.'],
            'inputs': [{'path': p.relative_to(ROOT).as_posix(), 'sha256': sha(p)} for p in
                       (selected, rendered, Path(__file__), ROOT / 'dev/lora/render_sft.py',
                        ROOT / 'official/model/weights-v2/tokenizer.json',
                        ROOT / 'official/model/weights-v2/tokenizer_config.json',
                        ROOT / 'official/model/weights-v2/chat_template.jinja')]}
    with plan_path.open('x', encoding='utf-8') as stream:
        json.dump(plan, stream, indent=2)
        stream.write('\n')
    saved = {}
    with rendered.open('rb') as stream:
        for line in stream:
            h = json.loads(line.partition(b'"input_ids":')[0].rstrip().removesuffix(b',') + b'}')
            key = h['task'], h['run']
            if key in allowed:
                saved[key] = json.loads(line)
    tok, totals, details = load_tokenizer(), Counter(), []
    patterns = {'response': re.compile(r'<\|tool_response>(.*?)<tool_response\|>', re.S),
                'thought': re.compile(r'<\|channel>thought\n.*?<channel\|>', re.S),
                'context': re.compile(r'<\|turn>(system|user)\n.*?<turn\|>\n', re.S)}
    with selected.open('rb') as stream:
        for line in stream:
            h = header(line)
            key = h['task'], h['run']
            if key not in allowed:
                continue
            ex = json.loads(line)
            messages, tools = normalize(ex['messages']), tools_for(ex)
            flags = [m.get('train') is not False for m in ex['messages']]
            text, spans = masks(tok, messages, tools, flags, thought_loss=False)
            counts = Counter(examples=1)
            if spans is None:
                counts['renderer_reported_unstable_prefix'] += 1
                spans = []
            prior_end = 0
            for a, b in spans:
                if not (0 <= a <= b <= len(text)) or a < prior_end:
                    counts['invalid_or_overlapping_spans'] += 1
                prior_end = b
            for end in range(1, len(messages) + 1):
                prefix = render(tok, messages[:end], tools)
                counts['prefixes_checked'] += 1
                if not text.startswith(prefix):
                    counts['prefix_not_preserved_in_full_render'] += 1
            groups = {name: list(pattern.finditer(text)) for name, pattern in patterns.items()}
            expected_responses = sum(m['role'] == 'tool' for m in messages)
            expected_thoughts = sum(bool(m.get('tool_calls') and (m.get('reasoning') or m.get('reasoning_content'))) for m in messages)
            expected_context = sum(m['role'] in ('system', 'user') for m in messages)
            layout_supported = (len(groups['response']) == expected_responses
                and text.count('<|tool_response>') == expected_responses
                and text.count('<tool_response|>') == expected_responses
                and len(groups['thought']) == expected_thoughts
                and text.count('<|channel>') == expected_thoughts
                and text.count('<channel|>') == expected_thoughts
                and len(groups['context']) == expected_context)
            counts['unsupported_embedded_control_marker_layout'] += not layout_supported
            encoded = tok(text, add_special_tokens=False, return_offsets_mapping=True)
            labels = [token if in_spans(start, spans) else -100
                      for token, (start, _) in zip(encoded['input_ids'], encoded['offset_mapping'])]
            counts['saved_input_ids_differ'] += encoded['input_ids'] != saved[key]['input_ids']
            counts['saved_labels_differ'] += labels != saved[key]['labels']
            counts['supervised_tokens'] += sum(label != -100 for label in labels)
            if layout_supported:
                intervals = {'response': [(m.start() + len('<|tool_response>'), m.end()) for m in groups['response']],
                             'thought': [(m.start(), m.end()) for m in groups['thought']],
                             'context': [(m.start(), m.end()) for m in groups['context']]}
                for label, (start, end) in zip(labels, encoded['offset_mapping']):
                    if label == -100:
                        continue
                    for name, ranges in intervals.items():
                        if any(start < b and end > a for a, b in ranges):
                            counts['supervised_token_overlaps_' + name] += 1
                counts['tool_responses_checked'] += expected_responses
                counts['thought_blocks_checked'] += expected_thoughts
            totals.update(counts)
            details.append({'identity_sha256': hashlib.sha256(json.dumps(key).encode()).hexdigest(),
                            'counts': dict(counts)})
            if len(details) % 25 == 0:
                print(json.dumps({'audited_examples': len(details), 'scheduled': len(allowed)}), flush=True)
    for entry in plan['inputs']:
        if sha(ROOT / entry['path']) != entry['sha256']:
            raise ValueError('audit input drift')
    assert len(details) == len(allowed)
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'CPU_BOUNDARY_AUDIT_NOT_TRAINING_APPROVAL',
              'plan_sha256': sha(plan_path), 'totals': dict(totals), 'per_example_opaque': details,
              'caveats': plan['limitations']}
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'out': str(output), 'totals': dict(totals)}), flush=True)


if __name__ == '__main__':
    main()
