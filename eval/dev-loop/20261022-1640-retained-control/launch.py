"""One 15-minute owned allocation, independent process-handle release guard, no relaunch."""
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

HOST, PORT = '172.27.176.1', 8022
PYTHON = '/home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/click_2397/bin/python'


def wsl(path):
    return '/mnt/c/' + str(path.resolve())[3:].replace('\\', '/')


def main():
    assert not (OUT / 'allocation-consumed.json').exists(), 'This allocation is single use'
    plan = load(OUT / 'continuation.json')
    limit = datetime.fromisoformat(plan['no_inference_after_utc']).timestamp()
    assert time.time() + plan['allocation_seconds'] < limit
    assert plan['prior_gpu_seconds_today'] + plan['allocation_seconds'] <= 14400
    subprocess.run(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', PYTHON, wsl(OUT / 'preflight.py')], check=True, timeout=180)
    used = int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], text=True).strip())
    assert used < 4096, 'GPU occupied; preserve unrelated jobs'
    processes = subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid,process_name', '--format=csv,noheader'], text=True)
    inventory = subprocess.check_output(['nvidia-smi'], text=True)
    save(OUT / 'gpu-before.json', {'memory_used_mib': used, 'processes': processes, 'inventory': inventory})
    # WDDM lists ordinary desktop applications as C+G; preserve them and reject active compute/model workers.
    assert not re.search(r'\b(?:llama|python|ollama|vllm|blender)', processes, re.I), 'Existing GPU worker; do not allocate'
    assert not re.search(r'^\|\s*0\s+\S+\s+\S+\s+\d+\s+C\s', inventory, re.M), 'Existing compute-only process; do not allocate'
    with socket.socket() as sock:
        assert sock.connect_ex((HOST, PORT)) != 0
    prior = load(PRIOR / 'local-runtime.json')
    for rel, digest in prior['files'].items():
        assert sha(ROOT / rel) == digest, rel
    start = time.time()
    runtime = {**prior, 'start_epoch': start, 'stop_at_epoch': start + plan['allocation_seconds'],
               'at_utc': datetime.now(timezone.utc).isoformat(), 'prior_owned_seconds': plan['prior_gpu_seconds_today'],
               'gpu_used_before_mib': used, 'authorized_scope': 'one frozen retained-source control; no full panel'}
    save(OUT / 'local-runtime.json', runtime)
    save(OUT / 'allocation-consumed.json', {'attempt': 1, 'at_utc': runtime['at_utc']})
    key = secrets.token_hex(24)
    outcome = {'state': 'STARTING'}
    server = driver = None
    log = (OUT / 'local-server.log').open('x')
    try:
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
        assert observed['props']['default_generation_settings'] == load(PRIOR / 'local-serving-observation.json')['props']['default_generation_settings']
        save(OUT / 'local-serving-observation.json', observed)
        child_env = {**os.environ, 'BODY_AGENT_LOCAL_URL': f'http://{HOST}:{PORT}/v1', 'BODY_AGENT_LOCAL_KEY': key,
                     'WSLENV': 'BODY_AGENT_LOCAL_URL:BODY_AGENT_LOCAL_KEY', 'NO_PROXY': HOST, 'no_proxy': HOST}
        print('Frozen retained-source control started. One missing witness, no new suspects.', flush=True)
        with (OUT / 'driver-console.log').open('x') as driverlog:
            driver = subprocess.Popen(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', PYTHON, wsl(OUT / 'run_retained.py')], env=child_env, stdout=driverlog, stderr=subprocess.STDOUT)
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
        log.close()
        outcome.update(finished_utc=datetime.now(timezone.utc).isoformat(), owned_gpu_seconds=time.time() - start,
                       gpu_after=subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], text=True).strip())
        save(OUT / 'local-closeout.json', outcome)
        print(outcome, flush=True)


if __name__ == '__main__':
    main()
