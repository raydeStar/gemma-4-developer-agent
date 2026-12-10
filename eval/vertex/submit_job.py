"""Vertex AI CustomJob helper for the Colab bench: build the job spec, estimate cost, submit, status, cancel, costs.

Nothing here runs without the owner: `submit` and `cancel` need --confirm, and every network call uses the caller's
own gcloud login (`gcloud auth print-access-token`, or google.auth after google.colab.auth.authenticate_user()).
The Kaggle token is NOT handled here: the job reads it from Secret Manager at runtime (run_bench_vertex.py).

  python eval/vertex/submit_job.py spec   --stage eval/dev-loop/20261018/<dir> [--out job.json]   # no network
  python submit_job.py submit --spec-file job.json [--confirm]     # e.g. in Colab with only these two files
  python eval/vertex/submit_job.py submit --stage eval/dev-loop/20261018/<dir> [--confirm]
  python eval/vertex/submit_job.py status JOB_ID
  python eval/vertex/submit_job.py cancel JOB_ID --confirm
  python eval/vertex/submit_job.py costs

--stage reads <dir>/boot.py (pinned launch.py sha256 + bench dataset) and <dir>/dataset/{launch.py,queue.json}
(label, task count). --launch-file launch_X.py (one dataset, several parallel jobs) reads <dir>/boot_X.py and
<dir>/dataset/launch_X.py instead and passes the name to the runner. Expected hours: 54 tasks -> 4.5 h, 20 -> 2.5 h, else pass --expected-hours. Vertex timeout =
expected + 1.5 h; the runner stops the bench 20 min before that so launch.py can upload its evidence.
"""
import argparse
import base64
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
PROJECT = '<gcp-project>'
REGION = 'us-central1'
MACHINE = 'a2-highgpu-1g'
ACCELERATOR = 'NVIDIA_TESLA_A100'
# nvidia/cuda:12.8.1-devel-ubuntu24.04, index digest sha256:520292dbb4f755fd360766059e62956e9379485d9e073bbd2f6e3c20c270ed66
# (Docker Hub, 2025-03-13). devel = nvcc present, like Colab, for any FlashInfer/Triton JIT; 24.04 = native python3.12.
IMAGE = 'nvidia/cuda:12.8.1-devel-ubuntu24.04'
SERVICE_ACCOUNT = 'gemma-bench-runner@{project}.iam.gserviceaccount.com'
SECRET = 'kaggle-api-token'
COST_TAG = 'gemma-bench'
BOOT_DISK_GB = 300
TIMEOUT_MARGIN_H = 1.5
SOFT_DEADLINE_LEAD_MIN = 20
EXPECTED_HOURS = {54: 4.5, 20: 2.5}
LEDGER_CAP_USD = 175.0  # owner raised the Vertex cap to $175 on 2026-10-21

# us-central1 list prices, read 2026-10-18 (USD/hour unless noted):
#  Vertex pricing https://cloud.google.com/vertex-ai/pricing (custom training): a2-highgpu-1g $4.425248914 on demand,
#    "*This amount includes GPU price"; Spot "billed according to Compute Engine Spot VMs pricing" plus management
#    fees; NVIDIA_TESLA_A100 management fee $0.4400862; pd-ssd $0.000267808 / GiB-hour; 30-second increments.
#  Compute Engine https://cloud.google.com/products/compute/pricing/accelerator-optimized and
#    https://cloud.google.com/spot-vms/pricing : a2-highgpu-1g $3.673385 on demand, current Spot $2.20401
#    (Spot prices "can change up to once every day").
PRICES = {
    'as_of': '2026-10-18',
    'vertex_ondemand_machine': 4.425248914,
    'ce_ondemand_machine': 3.673385,
    'ce_spot_machine': 2.20401,
    'vertex_a100_mgmt_fee': 0.4400862,
    'pd_ssd_gib_hour': 0.000267808,
    'increment_seconds': 30,
}


def hourly(spot=True, disk_gb=BOOT_DISK_GB, prices=PRICES):
    """(low, high) USD/hour. Spot low = CE Spot + documented A100 management fee; high = CE Spot + the full Vertex
    on-demand premium over Compute Engine (conservative, used for every guard)."""
    disk = disk_gb * prices['pd_ssd_gib_hour']
    if not spot:
        v = prices['vertex_ondemand_machine'] + disk
        return v, v
    low = prices['ce_spot_machine'] + prices['vertex_a100_mgmt_fee'] + disk
    high = prices['ce_spot_machine'] + prices['vertex_ondemand_machine'] - prices['ce_ondemand_machine'] + disk
    return low, high


def billed_hours(seconds, prices=PRICES):
    step = prices['increment_seconds']
    return math.ceil(max(0.0, seconds) / step) * step / 3600


def estimate(expected_hours, timeout_hours, spot=True, disk_gb=BOOT_DISK_GB):
    low, high = hourly(spot, disk_gb)
    return {'scheduling': 'SPOT' if spot else 'ON_DEMAND', 'usd_per_hour_low': round(low, 4),
            'usd_per_hour_high': round(high, 4), 'expected_hours': expected_hours,
            'expected_usd_low': round(low * expected_hours, 2), 'expected_usd_high': round(high * expected_hours, 2),
            'timeout_hours': timeout_hours, 'worst_case_usd': round(high * timeout_hours, 2),
            'prices_as_of': PRICES['as_of']}


# ---------------------------------------------------------------- spec --------------------------------------------
def boot_name(launch_file):
    """launch.py -> boot.py; launch_a.py -> boot_a.py (the pin for that launcher)."""
    if launch_file == 'launch.py':
        return 'boot.py'
    m = re.fullmatch(r'launch_([A-Za-z0-9-]{1,40})\.py', launch_file)
    if not m:
        raise SystemExit(f'--launch-file must be launch.py or launch_<x>.py, got {launch_file!r}')
    return f'boot_{m.group(1)}.py'


def read_stage(stage, launch_file='launch.py'):
    stage = Path(stage)
    boot = (stage / boot_name(launch_file)).read_text(encoding='utf-8')
    shas = re.findall(r"hexdigest\(\)=='([0-9a-f]{64})'", boot)
    datasets = re.findall(r"'datasets','download','([a-z0-9-]+/[a-z0-9-]+)'", boot)
    if len(shas) != 1 or len(datasets) != 1:
        raise SystemExit(f'{stage}/{boot_name(launch_file)}: expected one pinned sha256 and one dataset')
    launch = stage / 'dataset' / launch_file
    label = None
    if launch.is_file():
        if hashlib.sha256(launch.read_bytes()).hexdigest() != shas[0]:
            raise SystemExit(f'{launch} does not match the hash boot.py pins; re-stage before submitting')
        m = re.search(r"^LABEL='([^']+)'", launch.read_text(encoding='utf-8'), re.M)
        label = m.group(1) if m else None
    tasks = None
    queue = stage / 'dataset' / 'queue.json'
    if queue.is_file():
        q = json.loads(queue.read_text(encoding='utf-8'))
        tasks = sum(len(q['configs'][p]['tasks']) for p in q['phases'])
    info = {'launch_sha256': shas[0], 'dataset': datasets[0], 'label': label, 'tasks': tasks}
    if launch_file != 'launch.py':
        info['launch_file'] = launch_file
    return info


def label_value(text, limit=63):
    v = re.sub(r'[^a-z0-9_-]+', '-', str(text).lower()).strip('-')
    return v[:limit].rstrip('-') or 'unlabelled'


def runner_payload():
    runner = (HERE / 'run_bench_vertex.py').read_bytes()
    boot = (HERE / 'bootstrap.sh').read_text(encoding='utf-8')
    return base64.b64encode(runner).decode(), hashlib.sha256(runner).hexdigest(), boot


def build_spec(launch_sha256, dataset, label, expected_hours, project=PROJECT, spot=True, image=IMAGE,
               service_account=None, secret=SECRET, disk_gb=BOOT_DISK_GB, margin_hours=TIMEOUT_MARGIN_H,
               tasks=None, launch_file='launch.py'):
    if not re.fullmatch(r'[0-9a-f]{64}', launch_sha256):
        raise SystemExit('launch sha256 must be 64 hex chars')
    timeout_hours = round(expected_hours + margin_hours, 3)
    soft = round(timeout_hours * 60 - SOFT_DEADLINE_LEAD_MIN, 1)
    b64, runner_sha, boot = runner_payload()
    args = ['vertex-bench', '--launch-sha256', launch_sha256, '--dataset', dataset, '--project', project,
            '--secret', secret, '--soft-deadline-minutes', str(soft), '--label', label or '']
    if launch_file != 'launch.py':  # default specs stay byte-identical to earlier ones
        boot_name(launch_file)
        args += ['--launch-file', launch_file]
    labels = {'run': label_value(label or launch_sha256[:12]), 'cost-tag': COST_TAG,
              'launch-sha': launch_sha256[:12], 'scheduling': 'spot' if spot else 'on-demand'}
    if tasks:
        labels['tasks'] = str(tasks)
    spec = {
        'displayName': ('gemma-bench-' + label_value(label or launch_sha256[:12]))[:128],
        'labels': labels,
        'jobSpec': {
            'workerPoolSpecs': [{
                'machineSpec': {'machineType': MACHINE, 'acceleratorType': ACCELERATOR, 'acceleratorCount': 1},
                'replicaCount': '1',
                'diskSpec': {'bootDiskType': 'pd-ssd', 'bootDiskSizeGb': disk_gb},
                'containerSpec': {
                    'imageUri': image,
                    'command': ['bash', '-c', boot],
                    'args': args,
                    'env': [{'name': 'VERTEX_RUNNER_B64', 'value': b64},
                            {'name': 'VERTEX_RUNNER_SHA256', 'value': runner_sha},
                            {'name': 'PYTHONUNBUFFERED', 'value': '1'}],
                },
            }],
            'scheduling': {'strategy': 'SPOT' if spot else 'ON_DEMAND',
                           'timeout': f'{int(round(timeout_hours * 3600))}s',
                           'restartJobOnWorkerRestart': False,
                           'disableRetries': True},
            'serviceAccount': service_account or SERVICE_ACCOUNT.format(project=project),
        },
    }
    return spec, estimate(expected_hours, timeout_hours, spot, disk_gb)


# ---------------------------------------------------------------- API ---------------------------------------------
def access_token():
    """The caller's own credentials; the token is passed in a header only, never printed."""
    try:
        r = subprocess.run(['gcloud', 'auth', 'print-access-token'], capture_output=True, text=True, timeout=60,
                           shell=sys.platform == 'win32')
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        import google.auth
        import google.auth.transport.requests
        creds, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
        creds.refresh(google.auth.transport.requests.Request())
        return creds.token
    except Exception as exc:
        raise SystemExit(f'No Google credentials ({type(exc).__name__}). In Colab: '
                         'from google.colab import auth; auth.authenticate_user()') from None


def api(method, path, body=None, region=REGION, token=None):
    url = f'https://{region}-aiplatform.googleapis.com/v1/{path}'
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={'Authorization': 'Bearer ' + (token or access_token()),
                                          'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            text = resp.read().decode()
            return json.loads(text) if text else {}
    except urllib.error.HTTPError as exc:
        raise SystemExit(f'{method} {path}: HTTP {exc.code} {exc.read().decode(errors="replace")[:1500]}') from None


def parent(project=PROJECT, region=REGION):
    return f'projects/{project}/locations/{region}'


def job_name(job, project=PROJECT, region=REGION):
    return job if job.startswith('projects/') else f'{parent(project, region)}/customJobs/{job}'


def list_jobs(project=PROJECT, region=REGION, token=None, fetch=api):
    jobs, page = [], None
    while True:
        q = '?pageSize=100' + (f'&pageToken={page}' if page else '')
        r = fetch('GET', f'{parent(project, region)}/customJobs{q}', region=region, token=token)
        jobs += [j for j in r.get('customJobs', []) if (j.get('labels') or {}).get('cost-tag') == COST_TAG]
        page = r.get('nextPageToken')
        if not page:
            return jobs


def parse_time(text):
    return dt.datetime.fromisoformat(text.replace('Z', '+00:00')) if text else None


ACTIVE = {'JOB_STATE_QUEUED', 'JOB_STATE_PENDING', 'JOB_STATE_RUNNING', 'JOB_STATE_CANCELLING', 'JOB_STATE_UPDATING'}


def job_cost(job, now=None):
    """Billed time = startTime -> endTime (or now), 30-s increments; queue/provisioning before startTime is free."""
    now = now or dt.datetime.now(dt.timezone.utc)
    start, end = parse_time(job.get('startTime')), parse_time(job.get('endTime'))
    pool = job['jobSpec']['workerPoolSpecs'][0]
    spot = job['jobSpec'].get('scheduling', {}).get('strategy') == 'SPOT'
    disk = int(pool.get('diskSpec', {}).get('bootDiskSizeGb', 100))
    low, high = hourly(spot, disk)
    hours = billed_hours(((end or now) - start).total_seconds()) if start else 0.0
    timeout_h = float(job['jobSpec'].get('scheduling', {}).get('timeout', '604800s').rstrip('s')) / 3600
    remaining = max(0.0, timeout_h - hours) if job.get('state') in ACTIVE else 0.0
    return {'id': job['name'].rsplit('/', 1)[-1], 'run': (job.get('labels') or {}).get('run'),
            'state': job.get('state'), 'start': job.get('startTime'), 'end': job.get('endTime'),
            'hours': round(hours, 3), 'usd_low': round(low * hours, 2), 'usd_high': round(high * hours, 2),
            'worst_remaining_usd': round(high * remaining, 2)}


def ledger(jobs, now=None):
    rows = [job_cost(j, now) for j in jobs]
    return rows, {'jobs': len(rows), 'hours': round(sum(r['hours'] for r in rows), 3),
                  'usd_low': round(sum(r['usd_low'] for r in rows), 2),
                  'usd_high': round(sum(r['usd_high'] for r in rows), 2),
                  'active': sum(r['state'] in ACTIVE for r in rows),
                  'committed_worst_usd': round(sum(r['usd_high'] + r['worst_remaining_usd'] for r in rows), 2)}


# ---------------------------------------------------------------- commands ----------------------------------------
def spec_from_file(path):
    """A spec written by `spec --out` (lets a Colab cell submit with only this file and the JSON uploaded)."""
    doc = json.loads(Path(path).read_text(encoding='utf-8'))
    spec, info = doc['customJob'], doc['stage']
    sched = spec['jobSpec']['scheduling']
    timeout_h = float(sched['timeout'].rstrip('s')) / 3600
    disk = int(spec['jobSpec']['workerPoolSpecs'][0]['diskSpec']['bootDiskSizeGb'])
    est = estimate(doc['estimate']['expected_hours'], round(timeout_h, 3), sched['strategy'] == 'SPOT', disk)
    return info, spec, est


def spec_from_args(a):
    if getattr(a, 'spec_file', None):
        return spec_from_file(a.spec_file)
    launch_file = getattr(a, 'launch_file', None) or 'launch.py'
    info = read_stage(a.stage, launch_file) if a.stage else {'launch_sha256': a.launch_sha256, 'dataset': a.dataset,
                                                             'label': a.label, 'tasks': None}
    if launch_file != 'launch.py':
        info['launch_file'] = launch_file
    if a.label:
        info['label'] = a.label
    if not info['launch_sha256']:
        raise SystemExit('Pass --stage DIR or --launch-sha256')
    hours = a.expected_hours or EXPECTED_HOURS.get(info['tasks'])
    if not hours:
        raise SystemExit(f'No default duration for {info["tasks"]} tasks; pass --expected-hours')
    spec, est = build_spec(info['launch_sha256'], info['dataset'], info['label'], hours, project=a.project,
                           spot=not a.on_demand, image=a.image, service_account=a.service_account,
                           secret=a.secret, disk_gb=a.boot_disk_gb, margin_hours=a.margin_hours, tasks=info['tasks'],
                           launch_file=launch_file)
    return info, spec, est


def print_estimate(info, est):
    print(f"Run {info.get('label')} | {info.get('tasks')} tasks | {info.get('launch_file', 'launch.py')} "
          f"{info['launch_sha256'][:12]} | "
          f"{MACHINE} + 1x A100-40GB {est['scheduling']} in {REGION}")
    print(f"Estimated ${est['usd_per_hour_low']:.2f}-{est['usd_per_hour_high']:.2f}/h -> "
          f"${est['expected_usd_low']:.2f}-{est['expected_usd_high']:.2f} for {est['expected_hours']} h; "
          f"hard cap {est['timeout_hours']} h = at most ${est['worst_case_usd']:.2f} (list prices {est['prices_as_of']}, "
          'before credits; Spot price can change daily).')


def cmd_spec(a):
    info, spec, est = spec_from_args(a)
    text = json.dumps({'stage': info, 'estimate': est, 'customJob': spec}, indent=2)
    if a.out:
        Path(a.out).write_text(text + '\n', encoding='utf-8')
        print_estimate(info, est)
        print('wrote', a.out)
    else:
        print(text)
    return 0


def cmd_submit(a, fetch=api):
    info, spec, est = spec_from_args(a)
    print_estimate(info, est)
    if not a.confirm:
        print('NOT SUBMITTED: re-run with --confirm to create this Vertex AI CustomJob.')
        return 2
    token = access_token()
    rows, total = ledger(list_jobs(a.project, token=token, fetch=fetch))
    if total['active'] and not a.allow_concurrent:
        print(f"NOT SUBMITTED: {total['active']} gemma-bench job(s) still active; pass --allow-concurrent to add one.")
        return 3
    if total['committed_worst_usd'] + est['worst_case_usd'] > a.ledger_cap:
        print(f"NOT SUBMITTED: tagged jobs so far ${total['committed_worst_usd']:.2f} (worst case) + this "
              f"${est['worst_case_usd']:.2f} > ledger cap ${a.ledger_cap:.2f}.")
        return 3
    job = fetch('POST', f'{parent(a.project)}/customJobs', spec, token=token)
    jid = job.get('name', '').rsplit('/', 1)[-1]
    print('SUBMITTED', job.get('name'), job.get('state'))
    print(f'  status:  python eval/vertex/submit_job.py status {jid}')
    print(f'  logs:    gcloud ai custom-jobs stream-logs {jid} --region={REGION} --project={a.project}')
    print(f'  console: https://console.cloud.google.com/vertex-ai/training/custom-jobs?project={a.project}')
    print(f'  cancel:  python eval/vertex/submit_job.py cancel {jid} --confirm')
    return 0


def cmd_status(a, fetch=api):
    job = fetch('GET', job_name(a.job, a.project))
    row = job_cost(job)
    print(json.dumps({**row, 'displayName': job.get('displayName'), 'error': job.get('error'),
                      'labels': job.get('labels')}, indent=1))
    return 0


def cmd_cancel(a, fetch=api):
    name = job_name(a.job, a.project)
    if not a.confirm:
        print(f'NOT CANCELLED: re-run with --confirm to cancel {name}.')
        return 2
    fetch('POST', name + ':cancel', {})
    print('CANCEL requested', name, '(evidence already uploaded by periodic snapshots is kept on Kaggle)')
    return 0


def cmd_costs(a, fetch=api):
    rows, total = ledger(list_jobs(a.project, fetch=fetch))
    for r in sorted(rows, key=lambda r: r['start'] or ''):
        print(f"{r['id']:>20} {r['state'] or '':<22} {r['start'] or '-':<28} {r['end'] or '-':<28} "
              f"{r['hours']:>6.2f} h  ${r['usd_low']:>7.2f}-{r['usd_high']:<7.2f} {r['run']}")
    print(json.dumps(total))
    print(f"Ledger cap ${a.ledger_cap:.2f}: committed worst case ${total['committed_worst_usd']:.2f}. Estimates from list "
          'prices; the Billing console (filter label cost-tag=gemma-bench) is the authority.')
    return 0


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project', default=PROJECT)
    ap.add_argument('--ledger-cap', type=float, default=LEDGER_CAP_USD)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('spec', 'submit'):
        p = sub.add_parser(name)
        p.add_argument('--stage', help='staged screen dir with boot.py and dataset/')
        p.add_argument('--launch-sha256')
        p.add_argument('--dataset', default='raydestar/gemma-day-20261014')
        p.add_argument('--label')
        p.add_argument('--launch-file', default='launch.py', help='launch_X.py: pin from <stage>/boot_X.py')
        p.add_argument('--expected-hours', type=float)
        p.add_argument('--margin-hours', type=float, default=TIMEOUT_MARGIN_H)
        p.add_argument('--on-demand', action='store_true', help='ON_DEMAND instead of SPOT (about 1.5x the price)')
        p.add_argument('--image', default=IMAGE)
        p.add_argument('--service-account')
        p.add_argument('--secret', default=SECRET)
        p.add_argument('--boot-disk-gb', type=int, default=BOOT_DISK_GB)
        if name == 'spec':
            p.add_argument('--out', help='write the job JSON here (upload it to Colab with this script)')
        if name == 'submit':
            p.add_argument('--spec-file', help='a JSON written by `spec --out` (no stage dir needed)')
            p.add_argument('--confirm', action='store_true')
            p.add_argument('--allow-concurrent', action='store_true')
    p = sub.add_parser('status')
    p.add_argument('job')
    p = sub.add_parser('cancel')
    p.add_argument('job')
    p.add_argument('--confirm', action='store_true')
    sub.add_parser('costs')
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    return {'spec': cmd_spec, 'submit': cmd_submit, 'status': cmd_status, 'cancel': cmd_cancel,
            'costs': cmd_costs}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main())
