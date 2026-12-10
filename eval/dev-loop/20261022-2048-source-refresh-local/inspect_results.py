"""Offline trace and binding review; never launches or repeats an episode."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from common import OUT, ROOT, load, save, sha, members
from diagnostic import observation


def main():
    plan = load(OUT / 'plan.json')
    pair = load(OUT / 'pair-readout.json')
    close = load(OUT / 'local-closeout.json')
    for name, digest in plan['prototype_files'].items():
        assert sha(OUT / name) == digest, name
    assert members(ROOT / plan['candidate']) == plan['candidate_members']
    assert members(ROOT / 'submissions/ext-budgetaware-v2') == plan['bundle_members']
    assert members(OUT / 'fixture') == plan['fixture_members']
    prior = ROOT / 'eval/dev-loop/20261022-1955-source-refresh-skill'
    for name, digest in load(prior / 'evidence-hashes.json')['files'].items():
        assert sha(prior / name) == digest, name
    review = []
    for row in pair['rows']:
        label = row['condition']
        folder = OUT / 'local' / label
        trace = load(folder / 'episode/trace.json')
        calls = [(c, observation(s)) for s in trace['steps'] for c in s.get('tool_calls', [])]
        events = []
        for i, (call, obs) in enumerate(calls, 1):
            if i <= 20:
                continue
            events.append({'call': i, 'tool': call['function_name'], 'arguments': call['arguments'],
                           'status': obs.get('status'), 'exit_code': obs.get('exit_code'),
                           'error_type': obs.get('error_type'), 'observation': obs})
        transports = [json.loads(s) for s in (folder / 'transport/calls.jsonl').read_text().splitlines()]
        actual = [r for r in transports if r.get('attempts')]
        assert len(actual) <= 12
        assert all(r.get('attempts') in (0, 1) for r in transports)
        assert row['conservative_tools_used'] <= 28
        assert sha(folder / 'episode/agent.patch') == row['patch_sha256']
        summary = [r['response'] for r in actual if r['kind'] == 'compaction' and 'response' in r]
        review.append({'condition': label, 'events_after_prelude': events,
                       'model_summaries': summary, 'metrics': row,
                       'generation_settings': [{k: r['request'].get(k) for k in ['model', 'temperature', 'top_p', 'max_tokens', 'stream']} for r in actual],
                       'errors': [{k: r.get(k) for k in ['attempts', 'error', 'status', 'kind']} for r in transports if r['status'] != 200]})
    cumulative = plan['prior_gpu_seconds_today'] + close['owned_gpu_seconds']
    assert cumulative <= 14400
    report = {'reviewed_utc': datetime.now(timezone.utc).isoformat(), 'rows': review,
              'all_frozen_bindings_unchanged': True, 'prior_evidence_files_unchanged': 40,
              'owned_gpu_minutes_added': close['owned_gpu_seconds'] / 60,
              'owned_gpu_minutes_today': cumulative / 60,
              'owned_gpu_minutes_remaining': (14400 - cumulative) / 60,
              'api_usd_added': 0, 'vertex_usd_added': 0, 'full_panel_parked': True}
    save(OUT / 'trace-review.json', report)
    print(json.dumps({k: v for k, v in report.items() if k != 'rows'}))
    for row in review:
        print(json.dumps({'condition': row['condition'], 'metrics': row['metrics'], 'events_after_prelude': row['events_after_prelude']}, ensure_ascii=True))


if __name__ == '__main__':
    main()
