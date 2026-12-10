"""Colab-free launcher for the hash-pinned Colab bench, for a Vertex AI CustomJob (one A100-40GB, Spot).

Runs inside a stock nvidia/cuda:12.8.x-devel-ubuntu24.04 container after bootstrap.sh has installed python3.12,
venv, build tools, git and procps, made the /opt/boot venv and put it first on PATH. It then does what the Colab
boot cell (eval/dev-loop/<stage>/boot.py) does, minus Colab:

  1. KAGGLE_API_TOKEN from Secret Manager (metadata-server access token -> Secret Manager REST). The value is held
     in this process's environment only; it never appears in argv, the job spec or logs (stdout/stderr redacted).
  2. A tiny fake `google.colab` package on sys.path: userdata.get(k) reads os.environ[k]; runtime.unassign()
     returns on the main thread (the end of launch.py) and hard-exits (code 3) from launch.py's 530-min cap thread.
  3. /content on the boot disk (300 GB pd-ssd), cwd /content, preflight: one A100, disk, CUDA driver, /dev/shm.
  4. Downloads launch.py from the bench dataset exactly like boot.py, checks its sha256, refuses a run whose
     per-run evidence dataset already exists (Vertex retry / relaunch guard), then exec()s it. --launch-file picks
     another launcher in the same dataset (e.g. launch_a.py / launch_b.py, one per parallel job; 2026-10-20).
  5. Optional soft deadline: SIGTERM the bench process group shortly before the Vertex timeout, so launch.py's own
     capture() uploads evidence before Vertex kills the container.

Exit codes: 0 queue complete, 1 launch raised / incomplete, 3 launch.py hard cap, 4 refused (evidence exists),
5 secret unavailable, 6 launch.py hash mismatch, 8 preflight failed.
CPU tests: python -m pytest eval/vertex/test_vertex.py -q
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request

DEFAULT_DATASET = 'raydestar/gemma-day-20261014'
SECRET_NAME = 'kaggle-api-token'
SECRET_ENV = 'KAGGLE_API_TOKEN'
SM_ENDPOINT = os.environ.get('VERTEX_SM_ENDPOINT', 'https://secretmanager.googleapis.com')  # override: tests
EXIT = {'ok': 0, 'failed': 1, 'hard_cap': 3, 'refused': 4, 'secret': 5, 'hash': 6, 'preflight': 8}


def log(*parts):
    print('VERTEX', *parts, flush=True)


# ---------------------------------------------------------------- secret -------------------------------------------
class SecretError(RuntimeError):
    pass


def metadata_token(host=None, timeout=10):
    """Access token of the job's service account from the GCE metadata server (never logged)."""
    host = host or os.environ.get('GCE_METADATA_HOST') or 'metadata.google.internal'
    url = f'http://{host}/computeMetadata/v1/instance/service-accounts/default/token'
    req = urllib.request.Request(url, headers={'Metadata-Flavor': 'Google'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        raise SecretError(f'metadata token: HTTP {exc.code}') from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise SecretError(f'metadata token: {type(exc).__name__}') from None
    token = body.get('access_token')
    if not token:
        raise SecretError('metadata token: no access_token in response')
    return token


def fetch_secret(project, name=SECRET_NAME, version='latest', metadata_host=None, endpoint=SM_ENDPOINT, timeout=20):
    """Secret Manager `versions/<v>:access` payload as text. Error messages carry codes, never token or payload."""
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,255}', name) or not re.fullmatch(r'[a-z0-9-]{1,63}|\d{1,20}', str(project)):
        raise SecretError('bad project or secret name')
    token = metadata_token(metadata_host)
    url = f'{endpoint}/v1/projects/{project}/secrets/{name}/versions/{version}:access'
    req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        hint = {403: 'grant roles/secretmanager.secretAccessor on the secret to the job service account',
                404: 'secret or version not found (create it, add a version)'}.get(exc.code, '')
        raise SecretError(f'secret access: HTTP {exc.code} {hint}'.strip()) from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise SecretError(f'secret access: {type(exc).__name__}') from None
    finally:
        token = None
    data = (body.get('payload') or {}).get('data')
    if not data:
        raise SecretError('secret access: empty payload')
    value = base64.b64decode(data).decode('utf-8').strip()
    if not value:
        raise SecretError('secret access: blank value')
    return value


class RedactingStream:
    """Wraps sys.stdout/sys.stderr so in-process prints can never show the secret (child processes write their own
    file descriptors; kaggle/pip/uv do not print the token)."""

    def __init__(self, stream, secrets):
        self._stream, self._secrets = stream, [s for s in secrets if s]

    def write(self, text):
        for s in self._secrets:
            text = text.replace(s, '[REDACTED]')
        return self._stream.write(text)

    def __getattr__(self, name):
        return getattr(self._stream, name)


# ---------------------------------------------------------------- google.colab shim -------------------------------
SHIM_USERDATA = '''"""Vertex shim for google.colab.userdata: secrets come from the process environment."""
import os


class SecretNotFoundError(KeyError):
    pass


class NotebookAccessError(RuntimeError):
    pass


def get(key):
    value = os.environ.get(key)
    if not value:
        raise SecretNotFoundError(key)
    return value
'''

SHIM_RUNTIME = '''"""Vertex shim for google.colab.runtime: unassign() ends the job instead of releasing a Colab VM."""
import json
import os
import sys
import threading
import time

EXIT_HARD_CAP = 3
calls = []


def unassign():
    main = threading.current_thread() is threading.main_thread()
    calls.append({'at': time.time(), 'main_thread': main})
    print('VERTEX_SHIM runtime.unassign()', 'main thread: returning to the runner' if main
          else 'from a background thread (launch.py hard cap): exiting the job', flush=True)
    marker = os.environ.get('VERTEX_UNASSIGN_MARKER')
    if marker:
        try:
            with open(marker, 'w') as handle:
                json.dump(calls, handle)
        except OSError:
            pass
    if not main:
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.flush()
            except Exception:
                pass
        os._exit(EXIT_HARD_CAP)
'''


def install_colab_shim(root):
    """Write google/colab/{userdata,runtime}.py under root (google stays a namespace package) and import it."""
    root = Path(root)
    pkg = root / 'google' / 'colab'
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / '__init__.py').write_text('"""Vertex shim of google.colab (userdata, runtime only)."""\n')
    (pkg / 'userdata.py').write_text(SHIM_USERDATA)
    (pkg / 'runtime.py').write_text(SHIM_RUNTIME)
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    google = sys.modules.get('google')
    if google is not None and hasattr(google, '__path__') and str(root / 'google') not in list(google.__path__):
        google.__path__.append(str(root / 'google'))
    import importlib
    importlib.invalidate_caches()
    from google.colab import runtime, userdata  # noqa: F401
    return pkg


# ---------------------------------------------------------------- preflight ---------------------------------------
def select_time_scale(gpu, by_gpu):
    """launch.py's own selector (prepare_screen.LAUNCH_PATCH): the unique key contained in the nvidia-smi line."""
    hits = [k for k in by_gpu if k in gpu]
    if len(hits) != 1:
        raise ValueError(f'No unique time_scale for GPU {gpu}: {by_gpu}')
    return hits[0], by_gpu[hits[0]]


def driver_cuda_version(smi_text):
    m = re.search(r'CUDA Version:\s*(\d+)\.(\d+)', smi_text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def preflight(content, min_disk_gb, by_gpu=None):
    info = {}
    gpu = subprocess.check_output(['nvidia-smi', '--query-gpu=name,memory.total,driver_version',
                                   '--format=csv,noheader'], text=True).strip()
    info['gpu'] = gpu
    lines = gpu.splitlines()
    if len(lines) != 1 or 'A100' not in gpu:
        raise RuntimeError(f'Expected one A100, got {gpu!r}')
    name_mem = ','.join(lines[0].split(',')[:2])  # the exact string launch.py matches on
    cuda = driver_cuda_version(subprocess.run(['nvidia-smi'], capture_output=True, text=True).stdout)
    info['driver_cuda'] = cuda
    compat = Path('/usr/local/cuda/compat')
    if cuda and cuda < (12, 8):
        if compat.is_dir():
            os.environ['LD_LIBRARY_PATH'] = str(compat) + ':' + os.environ.get('LD_LIBRARY_PATH', '')
            info['cuda_compat'] = str(compat)
        log('WARNING driver supports CUDA', cuda, '< 12.8 (torch cu128); forward-compat libs',
            'enabled' if compat.is_dir() else 'NOT available')
    disk = shutil.disk_usage(str(content))
    info['disk_free_gb'] = round(disk.free / 1e9, 1)
    try:
        info['shm_gb'] = round(shutil.disk_usage('/dev/shm').total / 1e9, 1)
    except OSError:
        info['shm_gb'] = None
    try:
        mem = {k: int(v.split()[0]) for k, v in (line.split(':', 1) for line in
                                                 Path('/proc/meminfo').read_text().splitlines())}
        info['mem_total_gb'] = round(mem['MemTotal'] / 1e6, 1)
    except (OSError, KeyError, ValueError):
        pass
    info['cpus'] = os.cpu_count()
    if by_gpu:
        info['expected_time_scale'] = select_time_scale(name_mem, by_gpu)
    log('PREFLIGHT', json.dumps(info))
    if disk.free < min_disk_gb * 1e9:
        raise RuntimeError(f'Only {disk.free / 1e9:.0f} GB free under {content}; need {min_disk_gb} GB '
                           '(set the job boot disk to 300 GB pd-ssd)')
    return info


# ---------------------------------------------------------------- launch.py ---------------------------------------
def sha256(data):
    return hashlib.sha256(data).hexdigest()


def verify_launch(source, expected):
    actual = sha256(source)
    if actual != expected:
        raise ValueError(f'Launch changed ({actual} != {expected}); stop before spending GPU time.')
    return actual


def evidence_slug(source):
    m = re.search(rb"^EVIDENCE_DATASET='([a-z0-9-]+/[a-z0-9-]+)'", source, re.M)
    return m.group(1).decode() if m else None


LAUNCH_FILE_RE = r'launch[A-Za-z0-9_-]{0,40}\.py'


def download_launch(dataset, content, expected, name='launch.py'):
    """boot.py, minus Colab: pip install kaggle, download the launcher (launch.py by default), check the pinned hash."""
    if not re.fullmatch(LAUNCH_FILE_RE, name):
        raise ValueError(f'bad launch file name {name!r}')
    if not shutil.which('kaggle'):
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'kaggle'], check=True)
    subprocess.run(['kaggle', 'datasets', 'download', dataset, '-f', name, '-p', str(content), '-q'],
                   check=True)
    source = (Path(content) / name).read_bytes()
    verify_launch(source, expected)
    return source


def evidence_exists(slug, runner=subprocess.run):
    """True only when Kaggle clearly lists files for slug; unknown/404 -> False (the run proceeds)."""
    try:
        r = runner(['kaggle', 'datasets', 'files', slug], capture_output=True, text=True, timeout=120)
    except Exception as exc:
        log('evidence check inconclusive:', type(exc).__name__)
        return False
    text = (r.stdout or '') + (r.stderr or '')
    if r.returncode != 0 or re.search(r'40[134]|not found|error', text, re.I):
        return False
    return bool(re.search(r'\.zip|\.json|snapshot', text))


def bench_pids(proc_root='/proc'):
    out = []
    for entry in Path(proc_root).iterdir():
        if entry.name.isdigit():
            try:
                if b'run_structural_bench.py' in (entry / 'cmdline').read_bytes():
                    out.append(int(entry.name))
            except OSError:
                pass
    return out


def soft_deadline(seconds, content):
    """At the deadline, SIGTERM the bench so launch.py captures and uploads evidence before Vertex's hard timeout."""
    time.sleep(seconds)
    pids = bench_pids()
    log('SOFT_DEADLINE reached after', round(seconds / 60), 'min; stopping bench pids', pids)
    try:
        (Path(content) / 'vertex-soft-deadline.json').write_text(json.dumps({'at': time.time(), 'pids': pids}))
    except OSError:
        pass
    for pid in pids:
        try:
            os.killpg(os.getpgid(pid), signal.SIGTERM)
        except OSError:
            pass


def run_launch(source, content, name='launch.py'):
    path = str(Path(content) / name)
    scope = {'__name__': '__main__', '__file__': path, '__builtins__': __builtins__}
    exec(compile(source, path, 'exec'), scope)


def queue_complete(content):
    return any(Path(content).glob('structural-evidence/*/queue-complete.json'))


# ---------------------------------------------------------------- main --------------------------------------------
def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--launch-sha256', required=True)
    ap.add_argument('--dataset', default=DEFAULT_DATASET)
    ap.add_argument('--project', default=os.environ.get('CLOUD_ML_PROJECT_ID'),
                    help='project holding the secret (default: CLOUD_ML_PROJECT_ID, set by Vertex)')
    ap.add_argument('--secret', default=SECRET_NAME)
    ap.add_argument('--content', default='/content')
    ap.add_argument('--min-disk-gb', type=float, default=200)
    ap.add_argument('--soft-deadline-minutes', type=float, default=0, help='0 = off')
    ap.add_argument('--time-scale-by-gpu', default='{"40GB": 0.61, "80GB": 0.549}',
                    help='preflight echo only; launch.py reads the real map from queue.json')
    ap.add_argument('--label', default='', help='informational (job label)')
    ap.add_argument('--launch-file', default='launch.py',
                    help='launcher file in --dataset (default launch.py); e.g. launch_a.py for one of two parallel jobs')
    a = ap.parse_args(argv)
    if not re.fullmatch(r'[0-9a-f]{64}', a.launch_sha256):
        ap.error('--launch-sha256 must be 64 hex chars')
    if not re.fullmatch(r'[a-z0-9-]+/[a-z0-9-]+', a.dataset):
        ap.error('--dataset must be owner/slug')
    if not re.fullmatch(LAUNCH_FILE_RE, a.launch_file):
        ap.error('--launch-file must look like launch*.py')
    return a


def main(argv=None):
    a = parse_args(argv)
    content = Path(a.content)
    log('runner start', json.dumps({'label': a.label, 'dataset': a.dataset, 'launch_file': a.launch_file,
                                    'launch_sha256': a.launch_sha256,
                                    'python': sys.version.split()[0], 'executable': sys.executable}))
    content.mkdir(parents=True, exist_ok=True)
    os.chdir(content)
    os.environ['PATH'] = os.pathsep.join([str(Path(sys.executable).parent), '/usr/local/nvidia/bin',
                                          os.environ.get('PATH', '')])
    os.environ.setdefault('VERTEX_UNASSIGN_MARKER', str(content / 'vertex-unassign.json'))
    try:
        preflight(content, a.min_disk_gb, json.loads(a.time_scale_by_gpu))
    except Exception as exc:
        log('PREFLIGHT FAILED', repr(exc)[:500])
        return EXIT['preflight']
    if not os.environ.get(SECRET_ENV):
        if not a.project:
            log('no --project and no CLOUD_ML_PROJECT_ID')
            return EXIT['secret']
        try:
            os.environ[SECRET_ENV] = fetch_secret(a.project, a.secret)
        except SecretError as exc:
            log('SECRET FAILED', str(exc))
            return EXIT['secret']
    sys.stdout = RedactingStream(sys.stdout, [os.environ[SECRET_ENV]])
    sys.stderr = RedactingStream(sys.stderr, [os.environ[SECRET_ENV]])
    log('secret loaded into process environment', f'({SECRET_ENV}, {len(os.environ[SECRET_ENV])} chars)')
    install_colab_shim('/opt/colab-shim' if Path('/opt').is_dir() and os.access('/opt', os.W_OK)
                       else content / '.colab-shim')
    try:
        source = download_launch(a.dataset, content, a.launch_sha256, a.launch_file)
    except ValueError as exc:
        log('HASH', str(exc))
        return EXIT['hash']
    slug = evidence_slug(source)
    log(a.launch_file, 'verified', a.launch_sha256, 'evidence dataset', slug)
    if slug and evidence_exists(slug):
        log('REFUSED: evidence dataset', slug, 'already has files: an earlier attempt of this label exists. '
            'No automatic retries; stage a new label.')
        return EXIT['refused']
    if a.soft_deadline_minutes > 0:
        threading.Thread(target=soft_deadline, args=(a.soft_deadline_minutes * 60, content), daemon=True).start()
    try:
        run_launch(source, content, a.launch_file)
    except BaseException:
        log('launch.py raised:\n' + traceback.format_exc()[-3000:])
        return EXIT['failed']
    done = queue_complete(content)
    log('launch.py returned; queue complete' if done else 'launch.py returned without queue-complete.json')
    return EXIT['ok'] if done else EXIT['failed']


if __name__ == '__main__':
    code = main()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass
    os._exit(code)
