"""Prepare a separately versioned Tier 1 runner; preserve every older batch byte."""
import datetime as dt
import hashlib
import json
import pathlib
import shutil

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = ROOT / 'tools/fast_tier_v4'
NEW = ROOT / 'tools/fast_tier_v5'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    assert not NEW.exists(), 'NEW_RUNNER_EXISTS'
    shutil.copytree(OLD, NEW, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    cfg = json.loads((NEW / 'config.json').read_text(encoding='utf-8'))
    cfg['evaluation'] = {'timeout_seconds': 300, 'max_tool_calls': None, 'max_time_minutes': 60, 'max_turns': 40}
    cfg['episode_safety_cap_seconds'] = 3600
    cfg['wall_clock_role'] = 'SAFETY_CAP_ONLY; excluded from solving throughput and baseline denominators on expiry'
    cfg['hosted_fidelity'] = {'turns': 'OWNER_CONFIGURED_40; exact scoring deployment UNKNOWN',
        'thinking_budget': 'VERIFIED retained starter sampling 4096', 'max_output_tokens': 'VERIFIED retained starter sampling 16384',
        'tools': 'Retained wheel default unlimited calls, 300-second command timeout; exact hosted enforcement UNKNOWN'}
    cfg['disk_free_reserve_GiB'] = 30
    (NEW / 'config.json').write_text(json.dumps(cfg, indent=2) + '\n', encoding='utf-8')
    for name, changes in {
        'transport.py': [('timeout=65', 'timeout=3620'), ('timeout=70', 'timeout=3650')],
        'runner.py': [('timeout=180, allow_error=True', 'timeout=3900, allow_error=True'),
                      ('time.monotonic() + 750 > deadline', 'time.monotonic() + 4260 > deadline'),
                      ('10 * 1024**3', 'CFG[\'disk_free_reserve_GiB\'] * 1024**3'),
                      ('DISK_BUDGET_CAP_10_GiB_HOST_RESERVE', 'DISK_BUDGET_CAP_30_GiB_HOST_RESERVE'),
                      ('1min/10 counted tools/40 turns per user hosted-budget contract',
                       '40 turns; 60min safety cap; wheel-default tools; exact hosted time/tool parity UNKNOWN')],
        'amended.py': [('10 * 1024**3', 'CFG[\'disk_free_reserve_GiB\'] * 1024**3'),
                       ('DISK_BUDGET_CAP_10_GiB_HOST_RESERVE', 'DISK_BUDGET_CAP_30_GiB_HOST_RESERVE')],
    }.items():
        p = NEW / name
        s = p.read_text(encoding='utf-8')
        for old, new in changes:
            assert old in s, name + ':EXPECTED_REPLACEMENT_MISSING:' + old
            s = s.replace(old, new)
        p.write_text(s, encoding='utf-8')
    batch = ROOT / 'eval/fast-tier/batch2-20261006-183131-c2d152'
    episodes = {}
    for p in batch.rglob('solver-receipt.json'):
        r = json.loads(p.read_text(encoding='utf-8'))
        episodes[str(p.parent)] = (p, r)
    for p in batch.rglob('episode.json'):
        r = json.loads(p.read_text(encoding='utf-8'))
        episodes[str(p.parent / 'solver')] = (p, r)
    records = [{'path': str(p), 'sha256': sha(p), 'instance_id': r.get('instance_id'), 'seed': r.get('seed'),
        'original_status': r.get('status'), 'original_termination': r.get('termination_class'),
        'configured_budgets': r.get('configured_budgets'), 'turns': r.get('turns'), 'tool_calls': r.get('tool_calls'),
        'adjudicated_label': 'VOID-TIMEOUT', 'baseline_eligible': False, 'calibration_eligible': False,
        'throughput_eligible': False, 'reason': 'Owner voided all Batch 2 agent episodes: inherited one-minute configuration invalidates cohort comparisons, including episodes completing within it.'}
        for p, r in episodes.values()]
    record = {'utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'originals_preserved': True,
              'all_batch2_agent_episodes': records, 'count': len(records),
              'gold_empty_controls_not_relabelled': True}
    with (HERE / 'batch2-VOID-TIMEOUT-adjudication.json').open('x', encoding='utf-8') as f:
        json.dump(record, f, indent=2)
    diff = [{'path': str(p), 'prior_sha256': sha(OLD / p.name) if (OLD / p.name).exists() else None,
             'new_sha256': sha(p)} for p in NEW.glob('*') if p.is_file() and sha(p) != sha(OLD / p.name)]
    with (HERE / 'runner-preparation.json').open('x', encoding='utf-8') as f:
        json.dump({'new_runner': str(NEW), 'changes': diff, 'gpu_launched': False, 'batch3_launched': False}, f, indent=2)
    print(json.dumps({'prepared': str(NEW), 'voided_batch2_episodes': len(records)}))
if __name__ == '__main__':
    main()
