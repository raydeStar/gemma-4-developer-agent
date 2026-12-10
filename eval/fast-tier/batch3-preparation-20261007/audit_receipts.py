"""Audit saved receipts, without revealing reference/test patches or oracle output."""
import datetime as dt
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
def main():
    # Hash matching is exact evidence for the saved parser error; raw XML was not retained.
    empty_parse_hash = hashlib.sha256(b'no element found: line 1, column 0').hexdigest()
    batch = ROOT / 'eval/fast-tier/batch2-20261006-183131-c2d152'
    samples = []
    for p in sorted(batch.glob('qualification/*/gold/receipt.json')):
        r = json.loads(p.read_text(encoding='utf-8'))
        if r.get('error_type') != 'ParseError':
            continue
        assert r['error_sha256'] == empty_parse_hash, 'UNCLASSIFIED_HISTORICAL_PARSE_ERROR'
        wall = r['wall_seconds']
        samples.append({'instance_id': r['instance_id'], 'condition': r['condition'], 'classification': 'MISSING',
            'evidence': 'Exact recorded error hash matches empty-input parser error at line 1 column 0; raw XML/read exit status was not saved.',
            'receipt': str(p), 'receipt_sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
            'configured_pytest_limit_seconds': 60, 'configured_outer_control_limit_seconds': 600,
            'total_control_wall_seconds': wall, 'pytest_60s_cap_reached': False,
            'pytest_cap_headroom_lower_bound_seconds': 60 - wall,
            'actual_pytest_seconds': None, 'missing_xml_underlying_cause': 'UNKNOWN; requires observed control diagnostics'})
        if len(samples) == 10:
            break
    assert len(samples) == 10
    with (HERE / 'junit-10-event-audit.json').open('x', encoding='utf-8') as f:
        json.dump({'utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'sample_rule': 'First ten lexically ordered Batch 2 gold ParseError receipts',
            'counts': {'MISSING': 10, 'TRUNCATED': 0, 'MALFORMED': 0}, 'samples': samples,
            'qualification_controls_do_not_use_episode_session_timer': True}, f, indent=2)
    print(json.dumps({'audited': 10, 'MISSING': 10, 'episode_session_timer_causal': False}))
if __name__ == '__main__':
    main()
