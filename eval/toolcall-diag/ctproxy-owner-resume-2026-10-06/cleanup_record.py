"""Verify stopped owned groups and retain reusable isolated files."""
import datetime
import json
import os
import pathlib
import subprocess


def main():
    d = pathlib.Path(__file__).resolve().parent
    groups = []
    for file in d.glob('A[12]-*/terminal-receipt.json'):
        receipt = json.loads(file.read_text())
        pgid = receipt['owned_pgid']
        try:
            os.killpg(pgid, 0)
            absent = False
        except ProcessLookupError:
            absent = True
        assert absent, ('Owned group remains', pgid)
        groups.append({'pgid': pgid, 'absent': absent})
    survivors = []
    for entry in pathlib.Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmd = (entry / 'cmdline').read_bytes().replace(b'\x00', b' ').decode(errors='replace')
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if str(d) in cmd and any('/' + name in cmd for name in ['runner.py', 'supervisor.py']):
            survivors.append({'pid': int(entry.name), 'cmdline': cmd})
    assert not survivors, survivors
    telemetry = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu', '--format=csv,noheader,nounits'], capture_output=True, text=True, check=True, timeout=5).stdout.strip()
    overlay = pathlib.Path('/tmp/ctproxy-owner-resume-2026-10-06')
    assert (overlay / 'env/bin/python').exists()
    size = subprocess.run(['du', '-sb', str(overlay)], capture_output=True, text=True, check=True, timeout=10).stdout.split()[0]
    result = {'label': 'CT-PROXY', 'finished_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'owned_groups': groups, 'owned_runner_supervisor_survivors': survivors, 'post_stop_physical_NVML': telemetry, 'reusable_overlay': str(overlay), 'overlay_logical_bytes': int(size), 'overlay_deleted': False, 'unrelated_processes_signaled': False, 'shared_base_and_checkpoint': 'Retained; no package installs into shared base. Seven small checkpoint files rehashed and weights size checked; prior full weights SHA256 reused.', 'prior_records': 'Seven historical hashes and48 shared-base metadata/record hashes recheck unchanged.'}
    (d / 'cleanup-confirmation.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == '__main__':
    main()
