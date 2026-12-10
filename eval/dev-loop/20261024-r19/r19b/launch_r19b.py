"""R19b launcher (Windows): owner lifted R19's 600 s cap; v2's real remaining budget (10 calls, 5 min, thinking 4096). 45-min safety watchdog only. No relaunch.

Same frozen backend files and flags as eval/dev-loop/20261022-1728-retained-loader-fix/local-runtime.json (Q4_0 stand-in
+ MTP draft, 32K context, f16 KV, reasoning budget 4096), except: -np 2 with a unified KV pool (-kvu) so the two
ParallelAgent branches decode concurrently, and port 8024. Independent watchdog kills the server at the deadline.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import time
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PRIOR = ROOT / 'eval/dev-loop/20261022-1728-retained-loader-fix/local-runtime.json'
PORT = 8026
ALLOCATION_S = 45 * 60
PYTHON = '/home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/click_2397/bin/python'


def wsl(path):
    return '/mnt/c/' + str(path.resolve())[3:].replace('\\', '/')


def save(name, obj):
    (HERE / name).write_text(json.dumps(obj, indent=2, default=str))


def main():
    assert not (HERE / 'allocation-consumed.json').exists(), 'Single-use allocation'
    host = subprocess.check_output(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', 'bash', '-lc',
                                    "ip route show default | awk '{print $3}'"], text=True).strip()
    processes = subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid,process_name', '--format=csv,noheader'],
                                        text=True)
    used = int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                                       text=True).strip())
    assert not re.search(r'\b(?:llama|ollama|vllm|blender|UnrealEditor)', processes, re.I), 'GPU worker active'
    assert used < 4000, f'GPU already holds {used} MiB'
    with socket.socket() as sock:
        assert sock.connect_ex((host, PORT)) != 0, 'Port busy'
    prior = json.loads(PRIOR.read_text())
    cmd = list(prior['command'])
    cmd[cmd.index('--host') + 1] = host
    cmd[cmd.index('--port') + 1] = str(PORT)
    start = time.time()
    runtime = {'command': cmd, 'host': host, 'start_epoch': start, 'stop_at_epoch': start + ALLOCATION_S,
               'gpu_used_before_mib': used, 'at_utc': datetime.now(timezone.utc).isoformat(),
               'differences_from_prior': [f'--port {PORT}', f'--host {host}'],
               'backend': 'llama.cpp Q4_0 stand-in + MTP draft, not the competition runtime (mechanics only)'}
    save('local-runtime.json', runtime)
    save('allocation-consumed.json', {'attempt': 1, 'at_utc': runtime['at_utc']})
    key = secrets.token_hex(24)
    outcome = {'state': 'STARTING'}
    server = driver = None
    log = (HERE / 'local-server.log').open('x')
    try:
        server = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, 'LLAMA_API_KEY': key},
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        ready = HERE / 'watchdog-ready.json'
        guard = subprocess.Popen([sys.executable, str(HERE / 'owned_watchdog.py'), str(server.pid),
                                  str(runtime['stop_at_epoch']), str(ready)], creationflags=subprocess.CREATE_NO_WINDOW)
        save('owned-processes.json', {'server_pid': server.pid, 'guard_pid': guard.pid})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def get(endpoint):
            req = urllib.request.Request(f'http://{host}:{PORT}/{endpoint}', headers={'Authorization': 'Bearer ' + key})
            with opener.open(req, timeout=3) as response:
                return json.load(response)
        until = time.time() + 300
        while time.time() < until:
            assert server.poll() is None, 'Owned server exited during startup'
            try:
                if get('health').get('status') == 'ok':
                    break
            except Exception:
                pass
            time.sleep(2)
        else:
            raise RuntimeError('Local readiness timeout')
        props = get('props')
        loaded = (HERE / 'local-server.log').read_text(errors='replace')
        outcome['startup_s'] = round(time.time() - start, 1)
        outcome['n_slots'] = props.get('total_slots')
        outcome['gpu_layers_ok'] = 'offloaded 61/61 layers to GPU' in loaded
        save('local-serving-observation.json', {'props': props})
        env = {**os.environ, 'R19_UPSTREAM': f'http://{host}:{PORT}/v1/chat/completions', 'R19_KEY': key,
               'R19_DEADLINE': str(runtime['stop_at_epoch'] - 20), 'R19_BUNDLE': 'r19b/bundle', 'R19_RUN_DIR': 'r19b/run',
               'R19_REQUEST_TIMEOUT': '240', 'R19_MAX_OUTPUT': '8192',
               'WSLENV': 'R19_UPSTREAM:R19_KEY:R19_DEADLINE:R19_BUNDLE:R19_RUN_DIR:R19_REQUEST_TIMEOUT:R19_MAX_OUTPUT', 'NO_PROXY': host, 'no_proxy': host}
        with (HERE / 'driver-console.log').open('x') as driverlog:
            driver = subprocess.Popen(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', PYTHON, wsl(HERE.parent / 'r19.py'), 'run'],
                                      env=env, stdout=driverlog, stderr=subprocess.STDOUT)
            outcome['driver_exit'] = driver.wait(timeout=max(1, runtime['stop_at_epoch'] - time.time()))
        outcome['state'] = 'FINISHED' if outcome['driver_exit'] == 0 else 'DRIVER_ERROR'
    except Exception as exc:
        outcome.update(state='INFRASTRUCTURE_ERROR', error_type=type(exc).__name__, error=str(exc)[:500])
    finally:
        for process in [driver, server]:
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait()
        log.close()
        outcome.update(finished_utc=datetime.now(timezone.utc).isoformat(), owned_gpu_seconds=round(time.time() - start),
                       gpu_after_mib=subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used',
                                                              '--format=csv,noheader,nounits'], text=True).strip())
        save('local-closeout.json', outcome)
        print(outcome, flush=True)


if __name__ == '__main__':
    main()
