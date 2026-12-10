"""Read-only evidence checks and CPU guard probes; never launches an episode."""
from cpu_guard import install
install()
from datetime import datetime, timezone
import json
import socket
import sys
import time
from urllib.parse import urlparse
from common import OUT, ROOT, load, save, members, sha
from strict_proxy import Gate
from long_proxy import Counter
from probe import source_blocks


def main():
    plan = load(OUT/'plan.json')
    assert all(sha(OUT/name) == digest for name, digest in plan['prototype_files'].items())
    assert all(sha(path) == digest for path, digest in plan['runtime_files'].items())
    assert members(OUT/'fixture') == plan['fixture_members']
    assert members(ROOT/'submissions/ext-budgetaware-v2') == plan['bundle_members']
    assert load(OUT/'cpu-fixture-proof.json')['ready']
    prior = ROOT/'eval/dev-loop/20261022-1820-bounded-source-prototype'
    historical = load(prior/'evidence-hashes.json')['files']
    assert all(sha(prior/name) == digest for name, digest in historical.items())
    # The audit hook rejects before the OS can attempt an external connection.
    blocked = False
    with socket.socket() as sock:
        try:
            sock.connect(('192.0.2.1', 443))
        except RuntimeError as exc:
            blocked = str(exc) == 'CPU-only prototype blocked non-loopback networking'
    assert blocked
    gate = Gate(0, 12, time.time()+60, 'local')
    for _ in range(12):
        gate.reserve({'max_tokens': 8192})
    try:
        gate.reserve({'max_tokens': 8192})
        raise AssertionError('Request cap did not stop')
    except RuntimeError:
        pass
    gate.failed = 'STOP_NO_RETRY'
    try:
        gate.reserve({'max_tokens': 8192})
        raise AssertionError('Retry was permitted')
    except RuntimeError:
        pass
    assert gate.calls == 12
    counter = Counter()
    sys.path.insert(0, str(ROOT/'tools'))
    from trace_edit_detector import detect_edits
    details = []
    for label in ('control', 'bounded'):
        folder = OUT/'cpu-fixture'/label
        endpoint = urlparse(load(folder/'spec.json')['base_url'])
        with socket.socket() as sock:
            sock.settimeout(1)
            assert sock.connect_ex((endpoint.hostname, endpoint.port)) != 0
        trace = load(folder/'episode/trace.json')
        edits = detect_edits(trace)
        calls = [c for s in trace['steps'] for c in s.get('tool_calls', [])]
        charged = sum(c['function_name'] not in ('get_status', 'submit_patch') for c in calls)
        assert charged <= 28
        rows = [json.loads(line) for line in (folder/'transport/calls.jsonl').read_text().splitlines()]
        assert all(row['attempts'] in (0, 1) for row in rows)
        first = next(row['request'] for row in rows if row['attempts'] and row['kind'] == 'agent')
        first_tokens = counter.count(first)
        patch = (folder/'episode/agent.patch').read_text()
        changed = [line.split(' b/', 1)[1] for line in patch.splitlines() if line.startswith('diff --git ')]
        assert set(changed) <= {'packets.py', 'channels.py'}
        details.append({'condition': label, 'charged_tools': charged, 'first_edit_call': edits['first_edit_call'],
                        'patch_files': changed, 'first_continuation_prompt_tokens_cpu_estimate': first_tokens,
                        'max_scripted_prelude_tokens': max(r.get('synthetic_prompt_tokens', 0) for r in rows),
                        'no_transport_retry': True, 'owned_proxy_endpoint_closed': True})
    receipt = {
        'created_utc': datetime.now(timezone.utc).isoformat(), 'ready': True,
        'frozen_prototype_unchanged': True, 'installed_runtime_unchanged': True,
        'baseline_bundle_unchanged': True, 'fixture_archive_and_sources_unchanged': True,
        'prior_evidence_files_unchanged': len(historical),
        'direct_competition_submission': 'UNSUPPORTED',
        'network_guard_blocks_external_connections': blocked, '12_request_cap_and_stop_no_retry_verified': True,
        'details': details,
        'decision': 'CPU_PROTOTYPE_CONTRACT_PASS_MODEL_BENEFIT_UNTESTED',
        'inference_calls': 0, 'owned_gpu_minutes_added': 0, 'api_usd_added': 0, 'vertex_usd_added': 0,
        'gpu_minutes_today': plan['prior_gpu_minutes_today'], 'gpu_minutes_remaining': 240-plan['prior_gpu_minutes_today'],
        'full_panel': 'PARK', 'next_action': 'Park automatic injection as harness research. A permitted skill can explicitly re-read bounded ranges, but that is a separate retrieval experiment and should start with a CPU proof.',
    }
    save(OUT/'final-verification.json', receipt)
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
