"""CPU-only historical trace audit; decoded calls are not raw model generations."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'dev/loop'))
sys.path.insert(0, str(ROOT / 'tools/parser_repro'))
from retry_waste import analyze, blocked_ids
from reproduce import DELIM, run_case

SCREEN = Path(r'C:\Users\Ayric\Documents\ChatGPT\Marketing-bot\coding-manager\.data\coding-manager\development\evidence\e650b8c43b4745178fad10e3f278caaa\screen')
REQUIRED = {'write_file': {'filepath', 'content'}, 'edit_file': {'filepath', 'old_string', 'new_string'}}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    out = Path(__file__).with_name('grounded-parser-check.json')
    if out.exists():
        raise SystemExit('Previous evidence stays put; the ledger has a long memory.')
    manifest = json.loads((ROOT / 'runs/kaggle-grounded-repro-package-20260928T032745967177Z/manifest.json').read_text())
    for name, key in [('frozen.json', 'frozen_manifest_sha256'), ('results.json', 'results_sha256')]:
        assert digest(SCREEN / name) == manifest['evidence'][key]
    frozen = json.loads((SCREEN / 'frozen.json').read_text())
    for name, expected in frozen['arms'].items():
        assert digest(Path(name)) == expected
    source = json.loads((SCREEN / 'results.json').read_text())['rows']
    assert not ({r['task'] for r in source} & blocked_ids())
    assert len(source) == len(frozen['schedule']) == 8
    extraction = json.loads((ROOT / 'tools/parser_repro/extraction.json').read_text())
    parser_path = ROOT / 'tools/parser_repro/extracted_parser.py'
    parser_bytes = parser_path.read_bytes()
    assert hashlib.sha256(parser_bytes.replace(b'\r\n', b'\n')).hexdigest() == extraction['extracted_sha256']
    extraction = {**extraction, 'current_extracted_file_sha256': digest(parser_path),
                  'receipt_hash_scope': 'LF source text before Windows write_text CRLF conversion; current raw file hash recorded separately.',
                  'initial_cpu_attempt': 'Stopped before trace replay on raw-byte hash mismatch; verified mismatch was CRLF conversion only.'}
    rows, replay, seen = [], [], set()
    for scheduled, prior in zip(frozen['schedule'], source):
        assert all(scheduled[k] == prior[k] for k in ('task', 'arm', 'trial'))
        path = Path(prior['rawRun']) / 'smoke/traces' / f"trace_{prior['task']}.json"
        trace = json.loads(path.read_text())
        stats, calls = analyze(trace)
        assert dict(Counter(c['tool'] for c in calls)) == prior['tool_call_breakdown']
        edits = [c for c in calls if c['tool'] in REQUIRED]
        lengths = [len(json.dumps(c['arguments'], ensure_ascii=False)) for c in edits]
        extra_keys = sorted({k for step in trace['steps'] for k in (step.get('extra') or {})})
        rows.append({**scheduled, 'trace': str(path.relative_to(ROOT)), 'sha256': digest(path),
                     'resolved': prior['passed'], 'calls': stats['calls'], 'tools': stats['tools'],
                     'edit_write_calls': len(edits), 'edit_write_argument_chars': sum(lengths),
                     'edit_write_argument_lengths': lengths,
                     'edit_write_missing_parameter': sum(c['kind'] == 'missing_parameter' for c in edits),
                     'spirals': stats['spirals'], 'wasted_retry_calls': stats['wasted_retry_calls'],
                     'extra_keys': extra_keys})
        for call in edits:
            args = call['arguments']
            if not isinstance(args, dict) or not REQUIRED[call['tool']] <= set(args):
                continue  # Missing pre-parser arguments cannot be conjured back into existence.
            identity = (scheduled['arm'], call['call_sha256'])
            if identity in seen:
                continue
            seen.add(identity)
            for encoding in ('gemma-delimiters', 'json-values', 'json-object'):
                if encoding == 'json-object':
                    raw = json.dumps(args, ensure_ascii=False)[1:-1]
                else:
                    def quote(value):
                        return DELIM + value + DELIM if encoding == 'gemma-delimiters' and isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                    raw = ','.join(key + ':' + quote(value) for key, value in args.items())
                outcome = run_case({'function': 'args', 'raw': raw, 'expected': args})
                parsed = outcome.pop('parsed', None)
                replay.append({**scheduled, 'tool': call['tool'], 'call_sha256': call['call_sha256'],
                               'encoding': encoding, **outcome,
                               'required_keys_lost': sorted(REQUIRED[call['tool']] - set(parsed)) if isinstance(parsed, dict) else sorted(REQUIRED[call['tool']])})
    aggregate = {}
    for arm in ('baseline', 'candidate'):
        selected = [r for r in rows if r['arm'] == arm]
        lengths = [n for r in selected for n in r['edit_write_argument_lengths']]
        aggregate[arm] = {'runs': len(selected), 'distinct_tasks': len({r['task'] for r in selected}),
                          'tools': dict(sum((Counter({k: v['calls'] for k, v in r['tools'].items()}) for r in selected), Counter())),
                          'edit_write_calls': sum(r['edit_write_calls'] for r in selected),
                          'edit_write_argument_chars': sum(lengths),
                          'median_edit_write_argument_chars': statistics.median(lengths),
                          'edit_write_missing_parameter': sum(r['edit_write_missing_parameter'] for r in selected),
                          'runs_with_spiral': sum(bool(r['spirals']) for r in selected),
                          'wasted_retry_calls': sum(r['wasted_retry_calls'] for r in selected)}
    replay_summary = []
    for arm in ('baseline', 'candidate'):
        for encoding in ('gemma-delimiters', 'json-values', 'json-object'):
            cases = [r for r in replay if r['arm'] == arm and r['encoding'] == encoding]
            replay_summary.append({'arm': arm, 'encoding': encoding, 'unique_complete_decoded_calls': len(cases),
                                   'exact_roundtrips': sum(r['roundtrip'] for r in cases),
                                   'required_key_loss_cases': sum(bool(r['required_keys_lost']) for r in cases),
                                   'timeouts': sum(r['status'] == 'TIMEOUT' for r in cases)})
    report = {'created_utc': datetime.now(timezone.utc).isoformat(), 'model_calls': 0,
              'scope': 'Eight historical local llama.cpp runs: two exposed public development tasks, repeated twice per arm. Not hosted traces or independent validation.',
              'eligibility': {'tasks': sorted({r['task'] for r in source}), 'policy_sha256': digest(ROOT / 'experiments/process-v1/policy.json'),
                              'split_sha256': digest(ROOT / 'official/competition/experiment-split-v1.json')},
              'frozen_manifest_sha256': digest(SCREEN / 'frozen.json'), 'results_sha256': digest(SCREEN / 'results.json'),
              'parser_extraction': extraction, 'aggregate': aggregate, 'rows': rows,
              'replay_scope': 'Counterfactual re-serialization of complete already-decoded calls only, deduplicated by arm and call identity. Original malformed calls excluded because missing arguments cannot be recovered. No observed raw token quoting or hosted failure rate inferred.',
              'replay_summary': replay_summary, 'replay': replay,
              'interpretation': 'This tiny local panel does not support increased write/edit volume under grounded: candidate counts are lower. Both arms already have missing-parameter failures locally. Parser sensitivity remains real, but does not identify the historical hosted-score cause.'}
    with out.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'aggregate': aggregate, 'replay_summary': replay_summary}, indent=2))
    print('CPU archive audit complete; no model awakened and no past score explained away.')


if __name__ == '__main__':
    main()
