"""Synthetic CPU checks for the Vertex launcher. No GPU, no inference, no Google/Kaggle network (local mocks only).

Run: python -m pytest eval/vertex/test_vertex.py -q   (or python eval/vertex/test_vertex.py)
Refresh the job-spec snapshot after an intended change: VERTEX_UPDATE_SNAPSHOT=1 python eval/vertex/test_vertex.py
"""
import base64
import contextlib
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import run_bench_vertex as runner  # noqa: E402
import submit_job  # noqa: E402

SNAPSHOT = HERE / 'testdata' / 'job_spec_snapshot.json'
STAGE = ROOT / 'eval/dev-loop/20261018/full54-v5lrft-vs-v5l-hostedcap-r2'
FAKE_SECRET = 'KGAT_fake_value_for_tests_0123456789'
FAKE_ACCESS = 'ya29.fake-metadata-token'
SHA = 'e40190283d8164687c3660b87f7169322e12b21691127b2cb8616f4a7119c8b6'


class MockGoogle(http.server.BaseHTTPRequestHandler):
    """Metadata server + Secret Manager on 127.0.0.1."""
    secret_status = 200
    seen = []

    def log_message(self, *args):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        MockGoogle.seen.append((self.path, dict(self.headers)))
        if self.path == '/computeMetadata/v1/instance/service-accounts/default/token':
            if self.headers.get('Metadata-Flavor') != 'Google':
                return self._send(403, {'error': 'missing Metadata-Flavor'})
            return self._send(200, {'access_token': FAKE_ACCESS, 'expires_in': 3599, 'token_type': 'Bearer'})
        if self.path == '/v1/projects/my-proj/secrets/kaggle-api-token/versions/latest:access':
            if self.headers.get('Authorization') != 'Bearer ' + FAKE_ACCESS:
                return self._send(401, {'error': 'bad token'})
            if MockGoogle.secret_status != 200:
                return self._send(MockGoogle.secret_status, {'error': {'message': 'Permission denied'}})
            data = base64.b64encode((FAKE_SECRET + '\n').encode()).decode()
            return self._send(200, {'name': 'projects/1/secrets/kaggle-api-token/versions/1',
                                    'payload': {'data': data}})
        return self._send(404, {'error': 'unknown path'})


class SecretFetchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), MockGoogle)
        cls.host = f'127.0.0.1:{cls.server.server_address[1]}'
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        MockGoogle.secret_status, MockGoogle.seen = 200, []

    def fetch(self):
        return runner.fetch_secret('my-proj', 'kaggle-api-token', metadata_host=self.host,
                                   endpoint='http://' + self.host)

    def test_reads_secret_via_metadata_token(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            value = self.fetch()
        self.assertEqual(value, FAKE_SECRET)  # trailing newline stripped
        self.assertNotIn(FAKE_SECRET, out.getvalue())
        self.assertNotIn(FAKE_ACCESS, out.getvalue())
        self.assertEqual(MockGoogle.seen[0][1].get('Metadata-Flavor'), 'Google')

    def test_permission_error_is_specific_and_leaks_nothing(self):
        MockGoogle.secret_status = 403
        with self.assertRaises(runner.SecretError) as ctx:
            self.fetch()
        msg = str(ctx.exception)
        self.assertIn('403', msg)
        self.assertIn('secretAccessor', msg)
        self.assertNotIn(FAKE_ACCESS, msg)

    def test_metadata_server_absent(self):
        with self.assertRaises(runner.SecretError) as ctx:
            runner.fetch_secret('my-proj', metadata_host='127.0.0.1:9', endpoint='http://127.0.0.1:9')
        self.assertIn('metadata token', str(ctx.exception))

    def test_rejects_odd_names(self):
        with self.assertRaises(runner.SecretError):
            runner.fetch_secret('my-proj', '../x', metadata_host=self.host)

    def test_redacting_stream(self):
        buf = io.StringIO()
        stream = runner.RedactingStream(buf, [FAKE_SECRET])
        print('token is', FAKE_SECRET, file=stream)
        self.assertNotIn(FAKE_SECRET, buf.getvalue())
        self.assertIn('[REDACTED]', buf.getvalue())


class ShimTests(unittest.TestCase):
    SCRIPT = r'''
import os, sys, threading
sys.path.insert(0, {here!r})
import run_bench_vertex as r
r.install_colab_shim({root!r})
from google.colab import userdata, runtime
os.environ['KAGGLE_API_TOKEN'] = 'abc'
assert userdata.get('KAGGLE_API_TOKEN') == 'abc'
try:
    userdata.get('MISSING_SECRET_XYZ'); raise SystemExit('no error')
except userdata.SecretNotFoundError:
    pass
import google.colab
assert google.colab.__file__.startswith({root!r}), google.colab.__file__
runtime.unassign()                      # main thread: returns
print('MAIN_RETURNED', flush=True)
if {thread}:
    t = threading.Thread(target=runtime.unassign); t.start(); t.join()
    print('SHOULD_NOT_PRINT', flush=True)
sys.exit(0)
'''

    def run_script(self, thread):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / 'unassign.json'
            code = self.SCRIPT.format(here=str(HERE), root=str(Path(tmp) / 'shim'), thread=thread)
            env = {**os.environ, 'VERTEX_UNASSIGN_MARKER': str(marker)}
            r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, timeout=60)
            calls = json.loads(marker.read_text()) if marker.exists() else []
            return r, calls

    def test_userdata_and_main_thread_unassign(self):
        r, calls = self.run_script(False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('MAIN_RETURNED', r.stdout)
        self.assertEqual([c['main_thread'] for c in calls], [True])

    def test_background_unassign_exits_job(self):
        r, calls = self.run_script(True)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertNotIn('SHOULD_NOT_PRINT', r.stdout)
        self.assertEqual([c['main_thread'] for c in calls], [True, False])

    def test_shim_keeps_google_a_namespace_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = (f'import sys; sys.path.insert(0, {str(HERE)!r}); import run_bench_vertex as r; '
                    f'r.install_colab_shim({tmp!r}); import os; '
                    f'assert not os.path.exists(os.path.join({tmp!r}, "google", "__init__.py"))')
            r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)


class LaunchTests(unittest.TestCase):
    def test_hash_pin(self):
        src = b"print('hi')\n"
        self.assertEqual(runner.verify_launch(src, hashlib.sha256(src).hexdigest()), hashlib.sha256(src).hexdigest())
        with self.assertRaises(ValueError):
            runner.verify_launch(src + b'#', hashlib.sha256(src).hexdigest())

    def test_staged_launch_matches_boot_and_names_evidence(self):
        source = (STAGE / 'dataset/launch.py').read_bytes()
        runner.verify_launch(source, SHA)
        self.assertEqual(runner.evidence_slug(source), 'raydestar/gemma-bench-b774ea0bd3')
        # The only Colab APIs launch.py and setup_download.py use are the two the shim provides.
        for name in ('launch.py', 'setup_download.py', 'setup_install.py', 'run_bench.py', 'bench_main_gemma.py'):
            text = (STAGE / 'dataset' / name).read_text(encoding='utf-8')
            for line in text.splitlines():
                if 'google.colab' in line:
                    self.assertRegex(line.strip(), r'^from google\.colab import (runtime|userdata)$', (name, line))

    def test_evidence_exists_only_on_clear_listing(self):
        def fake(stdout, rc=0, stderr=''):
            return lambda *a, **k: subprocess.CompletedProcess(a, rc, stdout, stderr)
        self.assertTrue(runner.evidence_exists('o/s', fake('name size\nsnapshot.zip 12KB\n')))
        self.assertFalse(runner.evidence_exists('o/s', fake('', 1, '404 Client Error: Not Found')))
        self.assertFalse(runner.evidence_exists('o/s', fake('No files found\n')))

        def boom(*a, **k):
            raise OSError('network')
        self.assertFalse(runner.evidence_exists('o/s', boom))

    def test_args_validate(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            runner.parse_args(['--launch-sha256', 'nothex'])
        a = runner.parse_args(['--launch-sha256', SHA, '--project', 'p'])
        self.assertEqual(a.dataset, 'raydestar/gemma-day-20261014')


class LaunchFileTests(unittest.TestCase):
    """--launch-file (2026-10-20): one dataset, two parallel jobs, each with its own pinned launcher."""

    def test_args(self):
        self.assertEqual(runner.parse_args(['--launch-sha256', SHA]).launch_file, 'launch.py')
        self.assertEqual(runner.parse_args(['--launch-sha256', SHA, '--launch-file', 'launch_b.py']).launch_file,
                         'launch_b.py')
        for bad in ('../launch.py', 'evil.py', 'launch_a.sh', 'launch/a.py'):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                runner.parse_args(['--launch-sha256', SHA, '--launch-file', bad])

    def test_download_fetches_the_named_file_and_checks_its_hash(self):
        src = b"LABEL='x'\n"
        calls = []

        def fake_run(cmd, check=False, **k):
            calls.append(cmd)
            Path(cmd[cmd.index('-p') + 1], cmd[cmd.index('-f') + 1]).write_bytes(src)
            return subprocess.CompletedProcess(cmd, 0)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(runner.shutil, 'which', return_value='kaggle'), \
                mock.patch.object(runner.subprocess, 'run', fake_run):
            self.assertEqual(runner.download_launch('o/s', tmp, hashlib.sha256(src).hexdigest(), 'launch_a.py'), src)
            with self.assertRaises(ValueError):
                runner.download_launch('o/s', tmp, '0' * 64, 'launch_a.py')
            with self.assertRaises(ValueError):
                runner.download_launch('o/s', tmp, hashlib.sha256(src).hexdigest(), '../x.py')
        self.assertEqual(calls[0][calls[0].index('-f') + 1], 'launch_a.py')
        self.assertEqual(len(calls), 2)  # the bad name never reaches kaggle

    def test_spec_adds_the_flag_only_when_not_default(self):
        spec, _ = submit_job.build_spec(SHA, 'o/s', 'L', 2.5)
        self.assertNotIn('--launch-file', spec['jobSpec']['workerPoolSpecs'][0]['containerSpec']['args'])
        spec, _ = submit_job.build_spec(SHA, 'o/s', 'L', 2.5, launch_file='launch_a.py')
        args = spec['jobSpec']['workerPoolSpecs'][0]['containerSpec']['args']
        self.assertEqual(args[-2:], ['--launch-file', 'launch_a.py'])
        self.assertEqual(runner.parse_args(args[1:]).launch_file, 'launch_a.py')  # args[0] is bash's $0
        self.assertEqual(submit_job.boot_name('launch_a.py'), 'boot_a.py')
        self.assertEqual(submit_job.boot_name('launch.py'), 'boot.py')
        with self.assertRaises(SystemExit):
            submit_job.boot_name('launch_../x.py')


class TimeScaleTests(unittest.TestCase):
    BY_GPU = {'40GB': 0.61, '80GB': 0.549}

    def test_vertex_a2_highgpu_picks_061(self):
        # nvidia-smi --query-gpu=name,memory.total on a2-highgpu-1g (same SXM4 part as Colab's A100-40GB).
        self.assertEqual(runner.select_time_scale('NVIDIA A100-SXM4-40GB, 40960 MiB', self.BY_GPU), ('40GB', 0.61))
        self.assertEqual(runner.select_time_scale('NVIDIA A100-SXM4-80GB, 81920 MiB', self.BY_GPU), ('80GB', 0.549))
        with self.assertRaises(ValueError):  # a PCIe/odd name with no "40GB" token would stop launch.py
            runner.select_time_scale('NVIDIA A100-PCIE, 40960 MiB', self.BY_GPU)

    def test_staged_queue_and_launch_use_the_same_selector(self):
        queue = json.loads((STAGE / 'dataset/queue.json').read_text())
        self.assertEqual(queue['configs']['full54']['time_scale_by_gpu'], self.BY_GPU)
        launch = (STAGE / 'dataset/launch.py').read_text(encoding='utf-8')
        self.assertIn("hits=[k for k in by_gpu if k in gpu]", launch)
        self.assertIn("'--query-gpu=name,memory.total'", launch)

    def test_driver_cuda_parse(self):
        self.assertEqual(runner.driver_cuda_version('| NVIDIA-SMI 570.86  Driver Version: 570.86  CUDA Version: 12.8 |'),
                         (12, 8))
        self.assertIsNone(runner.driver_cuda_version('no gpu'))


class CostTests(unittest.TestCase):
    def test_hourly_rates(self):
        low, high = submit_job.hourly(True, 300)
        self.assertAlmostEqual(low, 2.20401 + 0.4400862 + 300 * 0.000267808, places=6)
        self.assertAlmostEqual(high, 2.20401 + 4.425248914 - 3.673385 + 300 * 0.000267808, places=6)
        od, _ = submit_job.hourly(False, 300)
        self.assertAlmostEqual(od, 4.425248914 + 0.0803424, places=6)
        self.assertTrue(low < high < od)

    def test_screen_estimates(self):
        full = submit_job.estimate(4.5, 6.0)
        swing = submit_job.estimate(2.5, 4.0)
        self.assertEqual((full['expected_usd_low'], full['expected_usd_high'], full['worst_case_usd']),
                         (12.26, 13.66, 18.22))
        self.assertEqual((swing['expected_usd_low'], swing['expected_usd_high'], swing['worst_case_usd']),
                         (6.81, 7.59, 12.14))

    def test_30_second_increments(self):
        self.assertAlmostEqual(submit_job.billed_hours(1), 30 / 3600)
        self.assertAlmostEqual(submit_job.billed_hours(30), 30 / 3600)
        self.assertAlmostEqual(submit_job.billed_hours(31), 60 / 3600)
        self.assertEqual(submit_job.billed_hours(0), 0)

    def test_ledger(self):
        import datetime as dt
        spec, _ = submit_job.build_spec(SHA, 'raydestar/gemma-day-20261014', 'x', 2.5)
        done = {'name': 'projects/p/locations/us-central1/customJobs/1', 'state': 'JOB_STATE_SUCCEEDED',
                'labels': spec['labels'], 'jobSpec': spec['jobSpec'],
                'startTime': '2026-10-18T00:00:00Z', 'endTime': '2026-10-18T02:00:00Z'}
        live = {**done, 'name': 'projects/p/locations/us-central1/customJobs/2', 'state': 'JOB_STATE_RUNNING',
                'startTime': '2026-10-18T03:00:00Z', 'endTime': None}
        queued = {**done, 'name': 'projects/p/locations/us-central1/customJobs/3', 'state': 'JOB_STATE_PENDING',
                  'startTime': None, 'endTime': None}
        now = dt.datetime(2026, 10, 18, 4, 0, tzinfo=dt.timezone.utc)
        rows, total = submit_job.ledger([done, live, queued], now)
        self.assertEqual([r['hours'] for r in rows], [2.0, 1.0, 0.0])
        self.assertEqual(total['active'], 2)
        _, high = submit_job.hourly(True, 300)
        self.assertAlmostEqual(total['usd_high'], round(high * 2, 2) + round(high * 1, 2), places=2)
        # worst case = billed so far + remaining timeout of the running (3 h) and pending (4 h) jobs
        self.assertAlmostEqual(total['committed_worst_usd'], round(high * 3, 2) + round(high * 3, 2)
                               + round(high * 4, 2), places=1)


def normalized_spec():
    spec, est = submit_job.build_spec(SHA, 'raydestar/gemma-day-20261014', 'screen2-swing20-example', 2.5,
                                      tasks=20)
    container = spec['jobSpec']['workerPoolSpecs'][0]['containerSpec']
    env = {e['name']: e['value'] for e in container['env']}
    runner_bytes = base64.b64decode(env['VERTEX_RUNNER_B64'])
    assert hashlib.sha256(runner_bytes).hexdigest() == env['VERTEX_RUNNER_SHA256']
    assert runner_bytes == (HERE / 'run_bench_vertex.py').read_bytes()
    assert container['command'][2] == (HERE / 'bootstrap.sh').read_text(encoding='utf-8')
    for e in container['env']:
        if e['name'] in ('VERTEX_RUNNER_B64', 'VERTEX_RUNNER_SHA256'):
            e['value'] = '<' + e['name'] + '>'
    container['command'][2] = '<bootstrap.sh>'
    return {'customJob': spec, 'estimate': est}


class SpecTests(unittest.TestCase):
    def test_snapshot(self):
        got = normalized_spec()
        if os.environ.get('VERTEX_UPDATE_SNAPSHOT'):
            SNAPSHOT.parent.mkdir(exist_ok=True)
            SNAPSHOT.write_text(json.dumps(got, indent=1) + '\n')
        self.assertEqual(got, json.loads(SNAPSHOT.read_text()))

    def test_required_settings(self):
        spec, est = submit_job.build_spec(SHA, 'raydestar/gemma-day-20261014', 'L', 4.5)
        pool = spec['jobSpec']['workerPoolSpecs'][0]
        self.assertEqual(pool['machineSpec'], {'machineType': 'a2-highgpu-1g', 'acceleratorType': 'NVIDIA_TESLA_A100',
                                               'acceleratorCount': 1})
        self.assertEqual(pool['diskSpec'], {'bootDiskType': 'pd-ssd', 'bootDiskSizeGb': 300})
        sched = spec['jobSpec']['scheduling']
        self.assertEqual(sched, {'strategy': 'SPOT', 'timeout': '21600s', 'restartJobOnWorkerRestart': False,
                                 'disableRetries': True})
        self.assertEqual(spec['labels']['cost-tag'], 'gemma-bench')
        args = pool['containerSpec']['args']
        self.assertEqual(args[args.index('--soft-deadline-minutes') + 1], '340.0')
        self.assertEqual(est['timeout_hours'], 6.0)

    def test_no_secret_or_k8s_expansion_in_spec(self):
        spec, _ = submit_job.build_spec(SHA, 'raydestar/gemma-day-20261014', 'L', 2.5)
        text = json.dumps(spec)
        self.assertNotIn('KAGGLE', text)  # the runner (base64 inside) reads the token at runtime; no value here
        container = spec['jobSpec']['workerPoolSpecs'][0]['containerSpec']
        self.assertNotIn('$(', ' '.join(container['command'] + container['args']))
        self.assertEqual({e['name'] for e in container['env']},
                         {'VERTEX_RUNNER_B64', 'VERTEX_RUNNER_SHA256', 'PYTHONUNBUFFERED'})

    def test_label_values_are_gcp_safe(self):
        v = submit_job.label_value('Screen2-FULL54_v5l rft/vs v5l' + 'x' * 80)
        self.assertRegex(v, r'^[a-z0-9_-]{1,63}$')

    def test_read_stage(self):
        info = submit_job.read_stage(STAGE)
        self.assertEqual(info, {'launch_sha256': SHA, 'dataset': 'raydestar/gemma-day-20261014',
                                'label': 'screen2-full54-v5l-rft-vs-v5l-bflimits-r2', 'tasks': 54})


class CliRefusalTests(unittest.TestCase):
    def no_network(self, *a, **k):
        raise AssertionError('network used without --confirm')

    def test_submit_refuses_without_confirm(self):
        out = io.StringIO()
        with mock.patch.object(submit_job, 'api', self.no_network), \
                mock.patch.object(submit_job, 'access_token', self.no_network), contextlib.redirect_stdout(out):
            rc = submit_job.main(['submit', '--stage', str(STAGE)])
        self.assertEqual(rc, 2)
        self.assertIn('NOT SUBMITTED', out.getvalue())
        self.assertIn('$12.26-13.66', out.getvalue())

    def test_cancel_refuses_without_confirm(self):
        out = io.StringIO()
        with mock.patch.object(submit_job, 'api', self.no_network), contextlib.redirect_stdout(out):
            rc = submit_job.main(['cancel', '123'])
        self.assertEqual(rc, 2)

    def test_submit_respects_ledger_and_concurrency(self):
        spec, _ = submit_job.build_spec(SHA, 'raydestar/gemma-day-20261014', 'x', 4.5)
        posted = []

        def fake_api(method, path, body=None, region=None, token=None):
            if method == 'POST':
                posted.append(body)
                return {'name': path + '/42', 'state': 'JOB_STATE_PENDING'}
            return {'customJobs': jobs}

        def run(argv):
            out = io.StringIO()
            with mock.patch.object(submit_job, 'access_token', lambda: 'tok'), contextlib.redirect_stdout(out):
                return submit_job.cmd_submit(submit_job.parser().parse_args(argv), fetch=fake_api), out.getvalue()

        big = {'name': 'projects/p/locations/us-central1/customJobs/9', 'state': 'JOB_STATE_SUCCEEDED',
               'labels': {'cost-tag': 'gemma-bench'}, 'jobSpec': spec['jobSpec'],
               'startTime': '2026-10-01T00:00:00Z', 'endTime': '2026-10-02T03:00:00Z'}  # 27 h -> ~$82
        jobs = [big]
        rc, out = run(['submit', '--stage', str(STAGE), '--confirm'])
        self.assertEqual((rc, posted), (3, []))
        self.assertIn('ledger cap', out)
        jobs = [{**big, 'state': 'JOB_STATE_RUNNING', 'endTime': None,
                 'startTime': '2026-10-18T00:00:00Z'}]
        with mock.patch.object(submit_job, 'job_cost', lambda j, now=None: {
                'id': '9', 'run': 'x', 'state': 'JOB_STATE_RUNNING', 'start': 's', 'end': None, 'hours': 1.0,
                'usd_low': 3.0, 'usd_high': 3.0, 'worst_remaining_usd': 15.0}):
            rc, out = run(['submit', '--stage', str(STAGE), '--confirm'])
        self.assertEqual((rc, posted), (3, []))
        self.assertIn('still active', out)
        jobs = []
        rc, out = run(['submit', '--stage', str(STAGE), '--confirm'])
        self.assertEqual(rc, 0)
        self.assertEqual(len(posted), 1)
        self.assertEqual(posted[0]['jobSpec']['scheduling']['strategy'], 'SPOT')

    def test_spec_file_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'job.json'
            with contextlib.redirect_stdout(io.StringIO()):
                submit_job.main(['spec', '--stage', str(STAGE), '--expected-hours', '2.5', '--out', str(path)])
            info, spec, est = submit_job.spec_from_file(path)
            self.assertEqual(est['timeout_hours'], 4.0)
            self.assertEqual(est['worst_case_usd'], 12.14)
            self.assertEqual(info['launch_sha256'], SHA)


FAKE_LAUNCH = r'''
import json, os, threading, time
from pathlib import Path
from google.colab import runtime, userdata
EVIDENCE_DATASET='raydestar/gemma-bench-0000000000'
token = userdata.get('KAGGLE_API_TOKEN')
print('FAKE_LAUNCH token visible to launch:', token == {secret!r}, flush=True)
print('FAKE_LAUNCH accidental print of', token, flush=True)   # must come out redacted
assert os.getcwd() == {content!r}
mode = {mode!r}
if mode == 'hard_cap':
    threading.Thread(target=runtime.unassign, daemon=True).start()
    time.sleep(30)
if mode == 'raise':
    raise RuntimeError('full54: incomplete/infrastructure result')
dest = Path({content!r}) / 'structural-evidence' / 'fake'
dest.mkdir(parents=True)
(dest / 'queue-complete.json').write_text('{{}}')
runtime.unassign()
'''

NVIDIA_SMI = '''#!/bin/sh
case "$1" in
  --query-gpu=*) echo "NVIDIA A100-SXM4-40GB, 40960 MiB, 570.86.15" ;;
  *) echo "| NVIDIA-SMI 570.86.15   Driver Version: 570.86.15   CUDA Version: 12.8 |" ;;
esac
'''

KAGGLE = '''#!/bin/sh
# fake kaggle: "datasets download SLUG -f launch.py -p DIR -q" copies $FAKE_LAUNCH_SRC; "datasets files" -> 404
if [ "$2" = "files" ]; then echo "404 Client Error: Not Found" >&2; exit 1; fi
while [ $# -gt 0 ]; do if [ "$1" = "-p" ]; then cp "$FAKE_LAUNCH_SRC" "$2/launch.py"; fi; shift; done
'''


@unittest.skipUnless(os.name == 'posix', 'end-to-end runner check needs POSIX fake executables (run it in WSL)')
class RunnerEndToEndTests(unittest.TestCase):
    """main() with a fake nvidia-smi/kaggle, the mock metadata/Secret Manager server, and a fake launch.py."""

    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), MockGoogle)
        cls.host = f'127.0.0.1:{cls.server.server_address[1]}'
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def run_main(self, mode, tamper=False):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            content, bins = tmp / 'content', tmp / 'bin'
            bins.mkdir()
            for name, text in (('nvidia-smi', NVIDIA_SMI), ('kaggle', KAGGLE)):
                (bins / name).write_text(text)
                (bins / name).chmod(0o755)
            launch = FAKE_LAUNCH.format(secret=FAKE_SECRET, content=str(content), mode=mode).encode()
            (tmp / 'launch_src.py').write_bytes(launch + (b'#tampered\n' if tamper else b''))
            env = {k: v for k, v in os.environ.items() if k != 'KAGGLE_API_TOKEN'}
            env.update(PATH=f'{bins}:{env["PATH"]}', GCE_METADATA_HOST=self.host,
                       VERTEX_SM_ENDPOINT='http://' + self.host, FAKE_LAUNCH_SRC=str(tmp / 'launch_src.py'))
            r = subprocess.run([sys.executable, str(HERE / 'run_bench_vertex.py'), '--launch-sha256',
                                hashlib.sha256(launch).hexdigest(), '--project', 'my-proj', '--content', str(content),
                                '--min-disk-gb', '0'], capture_output=True, text=True, env=env, timeout=120)
            return r

    def test_complete_run(self):
        r = self.run_main('ok')
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        self.assertIn('FAKE_LAUNCH token visible to launch: True', out)
        self.assertIn('"expected_time_scale": ["40GB", 0.61]', out)
        self.assertNotIn(FAKE_SECRET, out)
        self.assertIn('[REDACTED]', out)

    def test_launch_failure_and_hard_cap_codes(self):
        self.assertEqual(self.run_main('raise').returncode, 1)
        self.assertEqual(self.run_main('hard_cap').returncode, 3)

    def test_hash_mismatch_stops_before_exec(self):
        r = self.run_main('ok', tamper=True)
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)
        self.assertNotIn('FAKE_LAUNCH', r.stdout)

    def test_missing_secret_permission(self):
        MockGoogle.secret_status = 403
        try:
            r = self.run_main('ok')
        finally:
            MockGoogle.secret_status = 200
        self.assertEqual(r.returncode, 5)
        self.assertIn('secretAccessor', r.stdout)


class BootstrapTests(unittest.TestCase):
    def test_bootstrap_shape(self):
        text = (HERE / 'bootstrap.sh').read_text(encoding='utf-8')
        self.assertNotIn('$(', text)  # Vertex/K8s would treat $(...) as a variable reference
        for needed in ('python3.12-venv', 'python3.12-dev', 'build-essential', 'git', 'procps',
                       'sha256sum -c', 'exec /opt/boot/bin/python -u /opt/run_bench_vertex.py "$@"'):
            self.assertIn(needed, text)
        self.assertNotIn('KAGGLE', text)


if __name__ == '__main__':
    unittest.main()
