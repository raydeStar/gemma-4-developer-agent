"""Resolve only the embedded thought marker flagged by the frozen boundary audit."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import re

from audit_render_boundaries import in_spans
from heldout_exclusions import is_heldout
from prepare_recovery_pilot import ROOT, header, sha
from render_sft import load_tokenizer, masks, normalize, tools_for
from source_intake import competition_exclusions


def main():
    prior = ROOT / 'eval/handoff-20261012/v9-render-boundary-audit-20261012.json'
    target = prior.with_name('v9-render-marker-adjudication-20261012.json')
    if target.exists():
        raise SystemExit('preserve the earlier adjudication')
    audit = json.loads(prior.read_text())
    flagged = {r['identity_sha256'] for r in audit['per_example_opaque']
               if r['counts'].get('unsupported_embedded_control_marker_layout')}
    assert len(flagged) == 1
    selected = ROOT / 'eval/lora/sft_v8b_train.jsonl'
    banned, examples = competition_exclusions(), []
    with selected.open('rb') as stream:
        for line in stream:
            h = header(line)
            key = h['task'], h['run']
            if hashlib.sha256(json.dumps(key).encode()).hexdigest() not in flagged:
                continue
            assert h['task'] not in banned and not is_heldout(h)
            examples.append(json.loads(line))
    assert len(examples) == 1
    ex, tok = examples[0], load_tokenizer()
    text, spans = masks(tok, normalize(ex['messages']), tools_for(ex),
                        [m.get('train') is not False for m in ex['messages']], thought_loss=False)
    assert spans is not None
    thoughts = list(re.finditer(r'<\|channel>thought\n.*?<channel\|>', text, re.S))
    extra_opens = [m.start() for m in re.finditer(re.escape('<|channel>'), text)
                   if m.start() not in {t.start() for t in thoughts}]
    assert len(extra_opens) == 1
    assert all(any(t.start() < pos < t.end() for t in thoughts) for pos in extra_opens)
    expected_thoughts = sum(bool(m.get('tool_calls') and (m.get('reasoning') or m.get('reasoning_content')))
                            for m in ex['messages'])
    assert len(thoughts) == text.count('<channel|>') == expected_thoughts
    response = list(re.finditer(r'<\|tool_response>.*?<tool_response\|>', text, re.S))
    n_tool = sum(m['role'] == 'tool' for m in ex['messages'])
    assert len(response) == text.count('<|tool_response>') == text.count('<tool_response|>') == n_tool
    context = list(re.finditer(r'<\|turn>(system|user)\n.*?<turn\|>\n', text, re.S))
    assert len(context) == sum(m['role'] in ('system', 'user') for m in ex['messages'])
    ranges = {'response': [(m.start() + len('<|tool_response>'), m.end()) for m in response],
              'thought': [(m.start(), m.end()) for m in thoughts],
              'context': [(m.start(), m.end()) for m in context]}
    encoded = tok(text, add_special_tokens=False, return_offsets_mapping=True)
    counts = Counter()
    for start, end in encoded['offset_mapping']:
        if not in_spans(start, spans):
            continue
        counts['supervised_tokens'] += 1
        for name, intervals in ranges.items():
            counts['supervised_overlap_' + name] += any(start < b and end > a for a, b in intervals)
    report = {'at_utc': datetime.now(timezone.utc).isoformat(),
              'state': 'ISOLATED_EMBEDDED_MARKER_ADJUDICATED', 'prior_sha256': sha(prior),
              'selected_sha256': sha(selected), 'task': ex['task'], 'run': ex['run'],
              'finding': 'One extra thought-opening marker is nested inside an already fully loss-masked thought block.',
              'extra_nested_open_markers': len(extra_opens), 'thought_blocks_checked': len(thoughts),
              'tool_responses_checked': n_tool, 'counts': dict(counts),
              'historical_data_modified': False,
              'limitations': ['No semantic review of reasoning, tool results or repair correctness.',
                             'Original conservative audit flag remains; this is a separate adjudication.']}
    assert all(counts['supervised_overlap_' + name] == 0 for name in ranges)
    with target.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
