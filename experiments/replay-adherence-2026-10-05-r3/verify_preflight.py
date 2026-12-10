"""Check the sealed launch path without starting a model, service or Docker."""
from datetime import datetime, timezone
import json
import subprocess
import sys
import time

from common import HERE, ROOT, load, ref, save


def main():
    started = time.perf_counter()
    command = [sys.executable, str(HERE / 'launch.py')]
    preflight = subprocess.run(command, capture_output=True, timeout=60, cwd=ROOT)
    (HERE / 'preflight.stdout.json').write_bytes(preflight.stdout)
    (HERE / 'preflight.stderr.txt').write_bytes(preflight.stderr)
    if preflight.returncode != 0:
        raise RuntimeError(preflight.stderr.decode('utf-8', 'replace'))
    result = json.loads(preflight.stdout)
    assert result['ready'] and result['native_cpu_transport_passed'] and result['inference_requests'] == 0
    guard = subprocess.run(command + ['--execute'], capture_output=True, timeout=10, cwd=ROOT)
    (HERE / 'execution-held.stdout.txt').write_bytes(guard.stdout)
    (HERE / 'execution-held.stderr.txt').write_bytes(guard.stderr)
    assert guard.returncode != 0 and b"explicit OK" in guard.stderr
    assert not (HERE / 'runs').exists() and not (HERE / 'results.json').exists()
    owner = load(HERE / 'cpu-owner-receipt.json')
    native = load(HERE / 'transport-cpu-receipt.json')
    preservation = load(HERE / 'preservation-receipt.json')
    save(HERE / 'readiness.json', {
        'kind': 'R3_CPU_READY_GPU_HELD', 'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'preflight': result, 'preflight_command': command, 'preflight_exit_code': preflight.returncode,
        'execution_hold_exit_code': guard.returncode, 'execution_hold_verified': True,
        'verification_wall_seconds': time.perf_counter() - started,
        'archive_compile_checks': 10, 'native_transport_cases': len(native['cases']),
        'owner_contract_methods': owner['tests_run'],
        'protected_files': preservation['protected_files'], 'prior_artifacts': preservation['prior_artifacts'],
        'transport_audit_inventory_entries': preservation['transport_audit_inventory_entries'],
        'seal': ref(HERE / 'seal.json'), 'real_model_requests': 0, 'model_services_started': 0,
        'repository_task_runs': 0, 'live_transport_qualified': False, 'leaderboard_gain': None,
        'gpu_execution_authorized': False, 'rubric': load(HERE / 'plan.json')['rubric_before'],
        'receipts': [ref(HERE / name) for name in ['cpu-receipt.json', 'compiler-identity-receipt.json',
            'cpu-owner-receipt.json', 'transport-cpu-receipt.json', 'preservation-receipt.json',
            'promotion-gate-cpu-receipt.json', 'preflight.stdout.json', 'preflight.stderr.txt',
            'execution-held.stdout.txt', 'execution-held.stderr.txt']]})
    print(json.dumps({'ready': True, 'GPU_held': True, 'native_cases': len(native['cases']),
                      'owner_checks': owner['tests_run'], 'generation_requests': 0,
                      'quip': 'The package is ready; the recital remains unplayed.'}))


if __name__ == '__main__':
    main()
