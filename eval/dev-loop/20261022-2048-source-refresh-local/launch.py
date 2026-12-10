"""One 25-minute owned allocation, independent process-handle release guard, no relaunch."""
from datetime import datetime, timezone
import os
import re
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
from common import OUT, ROOT, PRIOR, load, save, sha
from host_resource import start_monitor

HOST, PORT = '172.27.176.1', 8022
PYTHON = '/home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/click_2397/bin/python'


def wsl(path):
    return '/mnt/c/' + str(path.resolve())[3:].replace('\\', '/')


def main():
    assert not (OUT / 'allocation-consumed.json').exists(), 'This allocation is single use'
    plan = load(OUT / 'continuation.json')
    assert plan['authorized_launches'] == 1, 'Single user-authorized launch only'
    assert load(OUT / 'loader-cpu-checks.json')['ready']
    for rel, digest in load(OUT / 'loader-cpu-checks.json')['verified_backend_files'].items():
        assert sha(ROOT / rel) == digest, rel
    gpu_ids = subprocess.check_output(['nvidia-smi', '--query-gpu=index', '--format=csv,noheader,nounits'], text=True).splitlines()
    assert gpu_ids == ['0'], 'Explicit split repair applies only to this single GPU'
    limit = datetime.fromisoformat(plan['no_inference_after_utc']).timestamp()
    assert time.time() + plan['allocation_seconds'] < limit
    assert plan['prior_gpu_seconds_today'] + plan['allocation_seconds'] <= 14400
    subprocess.run(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', PYTHON, wsl(OUT / 'preflight.py')], check=True, timeout=180)
    used = int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], text=True).strip())
    assert used < 2048, 'GPU occupied; preserve unrelated jobs'
    processes = subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid,process_name', '--format=csv,noheader'], text=True)
    inventory = subprocess.check_output(['nvidia-smi'], text=True)
    save(OUT / 'gpu-before.json', {'memory_used_mib': used, 'processes': processes, 'inventory': inventory})
    # WDDM lists ordinary desktop applications as C+G; preserve them and reject active compute/model workers.
    assert not re.search(r'\b(?:llama|python|ollama|vllm|blender|UnrealEditor)', processes, re.I), 'Existing GPU worker; do not allocate'
    assert not re.search(r'^\|\s*0\s+\S+\s+\S+\s+\d+\s+C\s', inventory, re.M), 'Existing compute-only process; do not allocate'
    with socket.socket() as sock:
        assert sock.connect_ex((HOST, PORT)) != 0
    prior = load(PRIOR / 'local-runtime.json')
    assert time.time() + plan['allocation_seconds'] < limit, 'Hash checks consumed launch margin'
    start = time.time()
    runtime = {**prior, 'start_epoch': start, 'stop_at_epoch': start + plan['allocation_seconds'],
               'at_utc': datetime.now(timezone.utc).isoformat(), 'prior_owned_seconds': plan['prior_gpu_seconds_today'],
               'gpu_used_before_mib': used, 'authorized_scope': 'one baseline/source-refresh synthetic pair; no repeat or full panel'}
    runtime['original_command'] = list(runtime['command'])
    assert runtime['command'][-4:] == ['--tensor-split', '1', '-lv', '4']
    runtime['loader_fix'] = 'Explicit single-device split; same successful placement, bypasses zero-free-memory normalization'
    save(OUT / 'local-runtime.json', runtime)
    save(OUT / 'allocation-consumed.json', {'attempt': 1, 'at_utc': runtime['at_utc']})
    key = secrets.token_hex(24)
    outcome = {'state': 'STARTING'}
    server = driver = None
    monitor_stop = monitor_thread = None
    log = (OUT / 'local-server.log').open('x')
    try:
        monitor_stop, monitor_thread = start_monitor(OUT)
        server = subprocess.Popen(runtime['command'], stdout=log, stderr=subprocess.STDOUT, env={**os.environ, 'LLAMA_API_KEY': key}, creationflags=subprocess.CREATE_NO_WINDOW)
        outcome['server_pid'] = server.pid
        ready = OUT / 'watchdog-ready.json'
        guard = subprocess.Popen([sys.executable, str(OUT / 'owned_watchdog.py'), str(server.pid), str(runtime['stop_at_epoch']), str(ready)], creationflags=subprocess.CREATE_NO_WINDOW)
        save(OUT / 'owned-processes.json', {'server_pid': server.pid, 'guard_pid': guard.pid})
        until = time.time() + 10
        while not ready.exists() and time.time() < until:
            time.sleep(.1)
        assert ready.exists() and load(ready)['handle_opened']
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def get(endpoint):
            req = urllib.request.Request(f'http://{HOST}:{PORT}/{endpoint}', headers={'Authorization': 'Bearer ' + key})
            with opener.open(req, timeout=3) as response:
                import json
                return json.load(response)
        until = time.time() + 180
        while time.time() < until:
            assert server.poll() is None, 'Owned server exited'
            try:
                if get('health').get('status') == 'ok':
                    break
            except Exception:
                pass
            time.sleep(2)
        else:
            raise RuntimeError('Local readiness timeout')
        observed = {'props': get('props'), 'v1/models': get('v1/models')}
        loaded = (OUT / 'local-server.log').read_text(errors='replace')
        assert 'failed to load' not in loaded and 'model loaded' in loaded
        assert 'offloaded 61/61 layers to GPU' in loaded and 'offloaded 5/5 layers to GPU' in loaded, 'Verify frozen target and draft GPU placement before inference'
        save(OUT / 'loader-readiness.json', {'ready': True, 'target_gpu_layers': '61/61', 'draft_gpu_layers': '5/5', 'model_requests': 0})
        assert observed['props']['default_generation_settings'] == load(PRIOR / 'local-serving-observation.json')['props']['default_generation_settings']
        save(OUT / 'local-serving-observation.json', observed)
        child_env = {**os.environ, 'BODY_AGENT_LOCAL_URL': f'http://{HOST}:{PORT}/v1', 'BODY_AGENT_LOCAL_KEY': key,
                     'WSLENV': 'BODY_AGENT_LOCAL_URL:BODY_AGENT_LOCAL_KEY', 'NO_PROXY': HOST, 'no_proxy': HOST}
        print('Frozen source-refresh pair started. The model now has to choose its own cupboard.', flush=True)
        with (OUT / 'driver-console.log').open('x') as driverlog:
            driver = subprocess.Popen(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', PYTHON, wsl(OUT / 'run_pair.py')], env=child_env, stdout=driverlog, stderr=subprocess.STDOUT)
            outcome['driver_pid'] = driver.pid
            outcome['driver_exit'] = driver.wait(timeout=max(1, runtime['stop_at_epoch'] - time.time()))
        outcome['state'] = 'FINISHED' if outcome['driver_exit'] == 0 else 'DRIVER_ERROR'
    except Exception as exc:
        outcome.update(state='INFRASTRUCTURE_ERROR', error_type=type(exc).__name__, error=str(exc))
    finally:
        for process in [driver, server]:
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        if monitor_stop is not None:
            monitor_stop.set()
            monitor_thread.join(timeout=6)
        log.close()
        outcome.update(finished_utc=datetime.now(timezone.utc).isoformat(), owned_gpu_seconds=time.time() - start,
                       gpu_after=subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], text=True).strip())
        save(OUT / 'local-closeout.json', outcome)
        print(outcome, flush=True)


if __name__ == '__main__':
    main()
