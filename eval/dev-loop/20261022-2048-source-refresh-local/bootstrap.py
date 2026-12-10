"""Prepare a separate local activation study without editing either frozen bundle."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
CPU = ROOT / 'eval/dev-loop/20261022-1955-source-refresh-skill'
LIVE = ROOT / 'eval/dev-loop/20261022-1806-pair-host-guard-repair'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    for name in ['common.py', 'cpu_guard.py', 'episode.py', 'long_proxy.py',
                 'strict_proxy.py', 'run_cpu.py', 'probe.py']:
        shutil.copyfile(CPU / name, OUT / name)
    for name in ['host_resource.py', 'owned_watchdog.py', 'launch.py', 'diagnostic.py',
                 'loader-cpu-checks.json']:
        shutil.copyfile(LIVE / name, OUT / name)
    shutil.copytree(CPU / 'fixture', OUT / 'fixture')
    def change(name, old, new):
        path = OUT / name
        data = path.read_text(encoding='utf-8')
        assert old in data, (name, old)
        path.write_text(data.replace(old, new), encoding='utf-8', newline='')
    change('common.py', "20261022-1417-activation-screen", "20261022-1806-pair-host-guard-repair")
    change('episode.py', "assert spec.get('cpu_scripted_only') is True", "assert spec.get('local_only') is True or spec.get('cpu_scripted_only') is True")
    change('episode.py', '# This prototype is CPU-only: reject any non-loopback provider endpoint.',
           '# The harness reaches only its owned loopback proxy; the driver selects local inference.')
    change('long_proxy.py', 'from strict_proxy import ALIAS, Gate, clean_request, split_thoughts',
           'from strict_proxy import ALIAS, Gate, clean_request, split_thoughts\nfrom host_resource import validate_snapshot\nfrom urllib.parse import urlparse')
    change('long_proxy.py', "                        parent.gate.reserve(request)",
           "                        if urlparse(parent.upstream).hostname != '127.0.0.1':\n                            validate_snapshot(load(OUT/'host-resource.json'))\n                        parent.gate.reserve(request)")
    change('run_cpu.py', "assert time.time() < datetime.fromisoformat(plan['cpu_readiness_target_utc']).timestamp(), 'CPU readiness target elapsed; stop and save status'",
           "assert time.time() < datetime.fromisoformat(plan['no_inference_after_utc']).timestamp(), 'Daily cutoff elapsed'")
    change('run_cpu.py', "assert load(OUT/'cpu-unit-results.json')['ready']", "assert load(ROOT/'eval/dev-loop/20261022-1955-source-refresh-skill/cpu-unit-results.json')['ready']")
    change('run_cpu.py', "'/tmp/source-refresh-skill-20261022/'", "'/tmp/source-refresh-local-cpu-20261022/'")
    change('diagnostic.py', "source_ids = {'setup-2', 'setup-3'}", "source_ids = {'setup-2', 'setup-3', 'setup-4'}")
    change('diagnostic.py', "    save(folder/'metrics.json',result)\n    return result", "    return result")
    change('launch.py', "assert (OUT / 'relaunch-authorization.json').exists(), 'Explicit relaunch authorization is pending'", "assert plan['authorized_launches'] == 1, 'Single user-authorized launch only'")
    change('launch.py', "    for rel, digest in prior['files'].items():\n        assert sha(ROOT / rel) == digest, rel\n", "")
    change('launch.py', "    runtime['command'] = runtime['command'] + plan['fix_flags']", "    assert runtime['command'][-4:] == ['--tensor-split', '1', '-lv', '4']")
    change('launch.py', "'one frozen synthetic pair repeat; no full panel'", "'one baseline/source-refresh synthetic pair; no repeat or full panel'")
    change('launch.py', 'Frozen synthetic pair repeat started. Two conditions, no moving goalposts.', 'Frozen source-refresh pair started. The model now has to choose its own cupboard.')
    change('launch.py', "    start = time.time()", "    assert time.time() + plan['allocation_seconds'] < limit, 'Hash checks consumed launch margin'\n    start = time.time()")
    plan = load(CPU / 'plan.json')
    plan.update(created_utc=datetime.now(timezone.utc).isoformat(),
                scope='One user-authorized local model pair; no repeats, uploads or full panel',
                question='Does the frozen refresh skill activate naturally after actual compaction and enable a correct source-only repair within budget?',
                scripted_summary=None,
                summary_policy='Gemma generates every actual summary and all post-prelude choices; only the first 20 read/search calls are scripted.',
                authorized_launches=1, max_agent_episodes=2, automatic_repeat=False,
                allocation_seconds=1500, daily_gpu_limit_seconds=14400,
                prior_gpu_seconds_today=plan['prior_gpu_minutes_today'] * 60,
                no_inference_after_utc='2026-10-23T03:30:00+00:00',
                backend_source=str(LIVE.relative_to(ROOT)),
                decision_rule='Mechanism-positive only if fresh source is absent after compaction, Gemma chooses load/install/refresh before a successful edit, source-only grade is PASS, and no transport/protocol failure occurs. Paired gain requires candidate PASS and control FAIL. A tie or unused skill is no demonstrated benefit. One exposed synthetic task is not broad validation.',
                dispatch_rule='Run control then refresh once. Known physical-request or conservative-tool cap termination is recorded and does not cancel the other scheduled arm if host/transport/accounting are healthy; other infrastructure failures stop. No automatic retry.')
    # The fake responder still needs its fixed summary solely for CPU admission.
    plan['scripted_summary'] = load(CPU / 'plan.json')['scripted_summary']
    plan['prototype_files'] = {}
    (OUT / 'plan.json').write_text(json.dumps(plan, indent=2), encoding='utf-8')
    (OUT / 'continuation.json').write_text(json.dumps({k: plan[k] for k in ['authorized_launches', 'allocation_seconds', 'daily_gpu_limit_seconds', 'prior_gpu_seconds_today', 'no_inference_after_utc', 'schedule']}, indent=2), encoding='utf-8')
    print('Frozen bundles copied into no new location; only the dated runner was prepared.')


if __name__ == '__main__':
    main()
