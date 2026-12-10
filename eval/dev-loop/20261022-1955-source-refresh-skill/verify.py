"""Read-only closeout checks; no inference, services, or fixture execution."""
import socket
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from common import OUT, ROOT, load, members, save, sha


def main():
    plan = load(OUT / 'plan.json')
    checks = {}
    for name, expected in plan['prototype_files'].items():
        assert sha(OUT / name) == expected, name
    checks['frozen_prototype_files'] = len(plan['prototype_files'])
    for label, path, expected in [
        ('candidate', ROOT / plan['candidate'], plan['candidate_members']),
        ('baseline', ROOT / 'submissions/ext-budgetaware-v2', plan['bundle_members']),
        ('fixture', OUT / 'fixture', plan['fixture_members']),
    ]:
        assert members(path) == expected, label
        checks[label + '_files_unchanged'] = len(expected)
    for name, expected in plan['runtime_files'].items():
        assert sha(name) == expected, name
    checks['runtime_files_unchanged'] = len(plan['runtime_files'])
    prior = OUT.parent / '20261022-1838-source-ranges'
    prior_manifest = load(prior / 'evidence-hashes.json')['files']
    for name, expected in prior_manifest.items():
        assert sha(prior / name) == expected, name
    checks['prior_evidence_files_unchanged'] = len(prior_manifest)

    units = load(OUT / 'cpu-unit-results.json')
    assert units['ready'] and units['tests'] == 12
    assert units['failures'] == units['errors'] == units['model_calls'] == 0
    proof = load(OUT / 'cpu-fixture-proof.json')
    assert proof['ready'] and proof['scripted_only_not_model_activation']
    assert [row['condition'] for row in proof['rows']] == plan['schedule']
    for row in proof['rows']:
        assert row['attempt'] == 1 and row['agent_error'] is None
        assert row['actual_compaction_requests'] == 1
        assert row['source_missing_before_refresh']
        assert row['custom_source_blocks'] == row['transport_errors'] == 0
        assert not row['fake_errors']
        assert row['model_calls'] == row['gpu_minutes'] == row['api_usd'] == row['vertex_usd'] == 0
        assert row['conservative_tools_used'] <= plan['limits']['tool_calls']
        assert row['scripted_backend_requests'] <= plan['limits']['scripted_upstream_requests']
        assert row['agent_seconds'] <= plan['limits']['minutes'] * 60
        folder = OUT / 'cpu-fixture' / row['condition']
        assert sha(folder / 'episode/agent.patch') == row['patch_sha256']
        spec = load(folder / 'spec.json')
        assert spec['preserve_source'] is False and spec['cpu_scripted_only'] is True
        url = urlparse(spec['base_url'])
        assert url.hostname == '127.0.0.1'
        with socket.socket() as sock:
            sock.settimeout(1)
            assert sock.connect_ex((url.hostname, url.port)) != 0, 'Owned endpoint still listening'
        assert not (Path(spec['sandbox_root']) / 'agent').exists(), 'Agent sandbox remains'
    control, refresh = proof['rows']
    assert control['verdict']['summary_counts'] == ['5 failed', '1 passed']
    assert refresh['verdict']['summary_counts'] == ['6 passed']
    assert refresh['exact_current_source'] and refresh['source_only_patch']
    assert refresh['changed_files'] == ['channels.py', 'packets.py']
    assert refresh['refresh_output_chars'] <= 4800
    assert refresh['tool_names'][20:24] == ['load_skill', 'run_skill_script', 'run_command', 'run_command']
    assert not Path('/tmp/g4_source_refresh.py').exists(), 'Unexpected global helper'
    checks['cpu_contracts_passed'] = 12
    checks['actual_compaction_episodes'] = 2
    checks['owned_endpoints_closed'] = True
    checks['owned_agent_sandboxes_released'] = True
    checks['global_helper_absent'] = True
    receipt = {
        'verified_utc': datetime.now(timezone.utc).isoformat(),
        'ready': True,
        'checks': checks,
        'model_calls_added': 0,
        'gpu_minutes_added': 0,
        'api_usd_added': 0,
        'vertex_usd_added': 0,
        'recorded_gpu_minutes_today': plan['prior_gpu_minutes_today'],
        'recorded_gpu_minutes_remaining': 240 - plan['prior_gpu_minutes_today'],
    }
    save(OUT / 'closeout-verification.json', receipt)
    print('Closeout verified. The receipts, mercifully, require no GPU.')


if __name__ == '__main__':
    main()
