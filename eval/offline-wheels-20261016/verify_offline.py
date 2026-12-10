"""Prove the staged wheels cover every per-repo env with the network removed. CPU only, no model, no tasks run.

Run under WSL inside a network namespace with no interfaces, with a CPython 3.12 that has uv on PATH:

    unshare -rn python3.12 eval/offline-wheels-20261016/verify_offline.py [--out report.json]

1. Every lock in wheels-manifest.json: `uv venv` + `uv pip sync` under offline_runtime's environment (UV_OFFLINE,
   UV_NO_INDEX, UV_FIND_LINKS=dataset), with an empty uv cache.
2. The real RFT path: the staged bench_heldout.prepare_environments on the 202-task pool's small files (locks,
   task-environments routing, task-metadata), building all 21 repo envs and 202 metadata envs offline.
3. A missing pin fails fast instead of reaching for an index.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATASET = HERE / 'dataset'
RFT = ROOT / 'eval/lora-rft-20261016/dataset-v2'
sys.path.insert(0, str(DATASET))
import offline_runtime


def network_is_down():
    try:
        socket.create_connection(('pypi.org', 443), timeout=5).close()
        return False
    except OSError:
        return True


def main(report_path):
    assert network_is_down(), 'Run inside `unshare -rn`: this check must not be able to reach an index'
    env = {**os.environ, **offline_runtime.offline_environment(DATASET)}
    manifest = json.loads((DATASET / 'wheels-manifest.json').read_text())
    report = {'python': sys.version.split()[0], 'locks': {}, 'started': time.time()}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        env['UV_CACHE_DIR'] = str(tmp / 'uv-cache')
        os.environ.update(env)
        for name, source in manifest['lock_sources'].items():
            lock = [l for l in (ROOT / source['path']).read_text().splitlines() if not l.startswith('swegemma @ ')]
            portable = tmp / (name.replace('/', '_') + '.lock')
            portable.write_text('\n'.join(lock) + '\n')
            venv = tmp / 'venvs' / name.replace('/', '_')
            subprocess.run(['uv', 'venv', '-q', '--python', sys.executable, str(venv)], check=True, env=env)
            r = subprocess.run(['uv', 'pip', 'sync', '--python', str(venv / 'bin/python'), str(portable)],
                               capture_output=True, text=True, env=env, timeout=600)
            report['locks'][name] = {'returncode': r.returncode, 'tail': (r.stdout + r.stderr)[-300:]}
        # The staged RFT bench code itself, on the pool's small files (no snapshots needed outside sqlfluff).
        pool = tmp / 'pool'
        manifest_pool = json.loads((RFT / 'pool__pool-manifest.json').read_text())
        for relative in manifest_pool['files']:
            if relative in manifest_pool['remote_snapshots']:
                continue
            target = pool / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(RFT / ('pool__' + relative.replace('/', '-SLASH-')), target)
        sys.path.insert(0, str(RFT))
        import bench_heldout
        config = json.loads((RFT / 'bench_config.json').read_text())
        t0 = time.time()
        routes = bench_heldout.prepare_environments(pool, config, tmp / 'heldout-runtime', sys.executable)
        report['rft_prepare_environments'] = {'routes': len(routes), 'seconds': round(time.time() - t0),
            'environments': len({r['environment'] for r in routes.values()})}
        missing = tmp / 'missing.lock'
        missing.write_text('six==0.0.1\n')
        t0 = time.time()
        first = sorted((tmp / 'venvs').iterdir())[0]
        r = subprocess.run(['uv', 'pip', 'sync', '--python', str(first / 'bin/python'), str(missing)],
                           capture_output=True, text=True, env=env, timeout=120)
        report['missing_pin'] = {'returncode': r.returncode, 'seconds': round(time.time() - t0, 1)}
    report['ok'] = (all(v['returncode'] == 0 for v in report['locks'].values())
                    and report['rft_prepare_environments']['routes'] == len(config['tasks'])
                    and report['missing_pin']['returncode'] != 0 and report['missing_pin']['seconds'] < 60)
    Path(report_path).write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'locks'}, indent=1))
    print('locks ok:', sum(v['returncode'] == 0 for v in report['locks'].values()), '/', len(report['locks']))
    return report['ok']


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=HERE / 'offline-verify-20261016.json')
    sys.exit(0 if main(parser.parse_args().out) else 1)
