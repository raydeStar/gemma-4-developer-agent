"""Launch staged Kaggle 4xL4 runs one after another, the runbook way (11 Nov 2026, Claude Opus 5.5).

For each run folder (holding dataset/ and kernel/), in order, and only after the previous one ends COMPLETE:
  1. quota    live GPU quota left >= 2.0 x (queue cap + 8 min) / 60 quota-h; otherwise stop (never shrink a panel)
  2. idle     none of our kernels run in the last 14 h is RUNNING or QUEUED (all runs read the same bench dataset)
  3. check    the given stage-check command exits 0 and prints ALL PASS
  4. publish  kaggle datasets version -p <absolute dataset> -m <LABEL from launch.py>; wait for ready; download
              queue.json and members.json into a fresh folder and require them byte-equal to the staged copies
  5. push     kaggle kernels push -p <absolute kernel>; the pushed version N names the output folder out-vN
  6. watch    poll every 2 min until COMPLETE, ERROR or CANCEL
  7. fetch    kaggle kernels output <id> -p <run>/out-vN (never into an existing folder); find working/full54
Every step is appended to <run>/launch-log.json. Anything unexpected stops the chain: no retry, no next run.
Publishing and pushing are what the runbooks already authorize (owner, 9 Nov: "Approved."); this only does them in
order. The upload queue and the competition are not touched.

  .venv-kaggle/Scripts/python.exe -I eval/dev-loop/launch_l4.py [--check "<cmd>"] [--dry-run] <run folder> [...]
  .venv-kaggle/Scripts/python.exe -I eval/dev-loop/launch_l4.py --resume <run folder>   (watch + fetch only)
      --dry-run  steps 1-3 and the planned commands; publishes and pushes nothing
      --resume   for a run already pushed (e.g. after this app restarted): watch its kernel, then fetch
  KAGGLE_API_TOKEN must be set (read from the registry by the caller, never written to disk).
"""
import argparse
import datetime
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
KAGGLE = str(Path(sys.executable).parent / ('kaggle.exe' if sys.platform == 'win32' else 'kaggle'))
RATE = 2.0          # quota-h per 4xL4 session-hour (competition overview; 9 Oct measurement)
OVERHEAD_MIN = 8    # container start before the kernel's clock, and the output save after it
TERMINAL = ('COMPLETE', 'ERROR', 'CANCEL')


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')


class Run:
    def __init__(self, folder, dry=False):
        self.folder, self.dry = Path(folder).resolve(), dry
        self.data, self.kernel = self.folder / 'dataset', self.folder / 'kernel'
        if not (self.data / 'queue.json').is_file() or not (self.kernel / 'kernel-metadata.json').is_file():
            raise SystemExit(f'{self.folder} has no staged dataset/ and kernel/')
        self.queue = json.loads((self.data / 'queue.json').read_text())
        self.kernel_id = json.loads((self.kernel / 'kernel-metadata.json').read_text())['id']
        self.dataset_id = json.loads((self.data / 'dataset-metadata.json').read_text())['id']
        labels = re.findall(r"^LABEL='([^']*)'", (self.data / 'launch.py').read_text(encoding='utf-8'), re.M)
        assert len(labels) == 1, 'launch.py LABEL'
        self.label = labels[0]
        self.cap = self.queue['execution_cap_minutes']
        self.need = round(RATE * (self.cap + OVERHEAD_MIN) / 60, 2)
        self.logfile = self.folder / 'launch-log.json'
        self.log = json.loads(self.logfile.read_text()) if self.logfile.exists() else []

    def note(self, step, **fields):
        entry = {'at': now(), 'step': step, **fields}
        self.log.append(entry)
        if not self.dry:  # a dry run leaves no evidence file in the staged folder
            self.logfile.write_text(json.dumps(self.log, indent=1))
        print(json.dumps(entry), flush=True)


def kaggle(*args, timeout=900):
    r = subprocess.run([KAGGLE, *args], capture_output=True, text=True, timeout=timeout)
    out = '\n'.join(line for line in (r.stdout + r.stderr).splitlines() if 'outdated' not in line.lower())
    return r.returncode, out


def api():
    from kaggle.api.kaggle_api_extended import KaggleApi
    a = KaggleApi()
    a.authenticate()
    return a


def quota_left(a):
    g = a.quota_view().gpu_quota
    return round((g.total_time_allowed - g.time_used - g.time_reserved).total_seconds() / 3600, 2)


def status(a, kernel_id):
    s = a.kernels_status(kernel_id)
    return str(s.status).split('.')[-1], (getattr(s, 'failure_message', '') or '')


def busy(a):
    cutoff = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(hours=14)  # Kaggle times are naive UTC
    found = []
    for k in a.kernels_list(mine=True, page_size=20, sort_by='dateRun'):
        if k.last_run_time and k.last_run_time.replace(tzinfo=None) > cutoff:
            state, _ = status(a, k.ref)
            if state not in TERMINAL:
                found.append((k.ref, state))
    return found


def preflight(a, run, check):
    left = quota_left(a)
    run.note('quota', left=left, need=run.need, cap_minutes=run.cap)
    if left < run.need:
        raise SystemExit(f'STOP: {left} quota-h left, {run.need} needed for {run.label}')
    others = busy(a)
    run.note('idle', running=others)
    if others:
        raise SystemExit(f'STOP: kernels still running: {others}')
    if check:
        r = subprocess.run(check, shell=True, capture_output=True, text=True, cwd=ROOT)
        tail = (r.stdout + r.stderr).strip().splitlines()[-1:] or ['']
        run.note('check', command=check, returncode=r.returncode, last_line=tail[0])
        if r.returncode or 'ALL PASS' not in tail[0]:
            raise SystemExit(f'STOP: stage check failed: {tail[0]}')


def publish(a, run):
    code, out = kaggle('datasets', 'version', '-p', str(run.data), '-m', run.label, timeout=1800)
    run.note('publish', returncode=code, tail=out.splitlines()[-1:])
    if code:
        raise SystemExit('STOP: dataset publish failed')
    slug = run.dataset_id
    for _ in range(90):
        code, out = kaggle('datasets', 'status', slug)
        if out.strip().endswith('ready'):
            break
        time.sleep(20)
    else:
        raise SystemExit('STOP: dataset never became ready')
    for attempt in range(10):
        tmp = Path(tempfile.mkdtemp(prefix='launch-verify-'))
        same = {}
        for name in ('queue.json', 'members.json'):
            kaggle('datasets', 'download', slug, '-f', name, '-p', str(tmp), '--force')
            got = tmp / name
            same[name] = got.is_file() and got.read_bytes() == (run.data / name).read_bytes()
        if all(same.values()):
            run.note('verify', attempt=attempt + 1, same=same)
            return
        time.sleep(30)
    run.note('verify', attempt=10, same=same)
    raise SystemExit('STOP: the published queue.json / members.json differ from the staged copies')


def push(run):
    code, out = kaggle('kernels', 'push', '-p', str(run.kernel))
    m = re.search(r'Kernel version (\d+) successfully pushed', out)
    run.note('push', returncode=code, version=int(m.group(1)) if m else None, tail=out.splitlines()[-1:])
    if code or not m:
        raise SystemExit('STOP: kernel push failed')
    return int(m.group(1))


def watch(a, run):
    last, failures = None, 0
    while True:
        try:
            state, message = status(a, run.kernel_id)
            failures = 0
        except Exception as exc:  # a transient API error is not a run outcome; give up after 30 in a row
            failures += 1
            if failures >= 30:
                raise SystemExit(f'STOP: status unavailable: {exc!r}')
            time.sleep(120)
            continue
        if state != last:
            run.note('status', state=state, message=message[:300])
            last = state
        if state in TERMINAL:
            return state
        time.sleep(120)


def fetch(run, version):
    out = run.folder / f'out-v{version}'
    if out.exists():
        out = run.folder / f'out-v{version}-fetch-{datetime.datetime.now(datetime.timezone.utc):%Y%m%dT%H%M%SZ}'
    out.mkdir(parents=True)
    code, text = kaggle('kernels', 'output', run.kernel_id, '-p', str(out), timeout=3600)
    roots = sorted(str(p.relative_to(ROOT)) for p in out.glob('*/working/full54'))
    run.note('fetch', returncode=code, folder=str(out.relative_to(ROOT)), run_roots=roots, tail=text.splitlines()[-1:])
    if code or not roots:
        raise SystemExit('STOP: output fetch failed or no working/full54 in it')
    return roots


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--check')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--resume', action='store_true')
    args = ap.parse_args()
    runs = [Run(f, dry=args.dry_run) for f in args.runs]
    a = api()
    if args.resume:
        if len(runs) != 1:
            raise SystemExit('--resume takes one run folder')
        run = runs[0]
        pushed = [e['version'] for e in run.log if e['step'] == 'push' and e.get('version')]
        if not pushed:
            raise SystemExit('nothing pushed from this folder by this helper; fetch by hand per the runbook')
        state = watch(a, run)
        print(json.dumps({'run': run.label, 'state': state, 'roots': fetch(run, pushed[-1])}), flush=True)
        return
    for run in runs:
        preflight(a, run, args.check)
        if args.dry_run:
            run.note('dry-run', publish=f'kaggle datasets version -p "{run.data}" -m "{run.label}"',
                     push=f'kaggle kernels push -p "{run.kernel}"', kernel=run.kernel_id)
            continue
        publish(a, run)
        version = push(run)
        state = watch(a, run)
        roots = fetch(run, version)
        print(json.dumps({'run': run.label, 'state': state, 'roots': roots}), flush=True)
        if state != 'COMPLETE':
            raise SystemExit(f'STOP: {run.kernel_id} ended {state}; no next run')


if __name__ == '__main__':
    main()
