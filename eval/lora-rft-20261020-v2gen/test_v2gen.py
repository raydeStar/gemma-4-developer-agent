"""CPU tests for the v2 RFT generation stage (no network, no GPU). Run after stage_v2gen.py:

    python -m pytest eval/lora-rft-20261020-v2gen/test_v2gen.py -q
"""
import ast
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = HERE / 'dataset'
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'eval/vertex'))
sys.path.insert(0, str(ROOT / 'eval/dev-loop'))
sys.path.insert(0, str(ROOT / 'dev/lora'))
import stage_v2gen  # noqa: E402
import submit_job  # noqa: E402
from screen_report import evidence_slug  # noqa: E402

BUNDLE = ROOT / 'submissions/ext-budgetaware-v2'
SOURCE = ROOT / 'eval/lora-rft-20261016/dataset-v2'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def launch(x):
    return (DATA / f'launch_{x}.py').read_text(encoding='utf-8')


def attempt_of(text):
    lines = [line for line in text.splitlines() if line.startswith('ATTEMPT=')]
    assert len(lines) == 1, lines
    return ast.literal_eval(lines[0].split('=', 1)[1])


class StageHashTests(unittest.TestCase):
    def test_members_cover_every_file_and_match(self):
        members = json.loads((DATA / 'members.json').read_text(encoding='utf-8'))
        files = {p.name for p in DATA.iterdir()}
        self.assertTrue(all(p.is_file() for p in DATA.iterdir()), 'dataset must be flat')
        self.assertEqual(set(members), files - {'members.json', 'dataset-metadata.json'})
        for name, digest in members.items():
            self.assertEqual(sha(DATA / name), digest, name)
        self.assertLess(len(files), 190)  # per-file fallback and Kaggle listing stay unpaginated

    def test_boot_cells_pin_their_launchers(self):
        members = json.loads((DATA / 'members.json').read_text(encoding='utf-8'))
        for x in ('a', 'b'):
            info = submit_job.read_stage(HERE, f'launch_{x}.py')
            self.assertEqual(info, {'launch_sha256': members[f'launch_{x}.py'],
                                    'dataset': 'raydestar/gemma-lora-rft-v2gen-20261020',
                                    'label': f'lora-rft-v2gen-{x}-vertex-20261020', 'tasks': 202,
                                    'launch_file': f'launch_{x}.py'})
        self.assertNotEqual(members['launch_a.py'], members['launch_b.py'])
        self.assertFalse((DATA / 'launch.py').exists(), 'no default launcher: each job must name its attempt')

    def test_metadata_private_new_slug(self):
        meta = json.loads((DATA / 'dataset-metadata.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['id'], 'raydestar/gemma-lora-rft-v2gen-20261020')
        self.assertTrue(meta['isPrivate'])

    def test_common_files_identical_to_1016_generation(self):
        old = json.loads((SOURCE / 'members.json').read_text(encoding='utf-8'))
        for name in [n for n in old if n.startswith('pool__')] + list(stage_v2gen.COMMON):
            self.assertEqual(sha(DATA / name), old[name], name)
        self.assertEqual(sorted(n for n in old if n.startswith('pool__')),
                         sorted(p.name for p in DATA.glob('pool__*')))

    def test_restaging_is_deterministic(self):
        before = json.loads((DATA / 'members.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as tmp:
            info = stage_v2gen.stage(tmp)
            after = json.loads((Path(tmp) / 'dataset/members.json').read_text(encoding='utf-8'))
        self.assertEqual(before, after)
        self.assertEqual(info['attempts']['a']['launch_sha256'], before['launch_a.py'])


class BundleIdentityTests(unittest.TestCase):
    def test_v2a_v2b_are_byte_identical_copies_of_v2(self):
        src = {p.relative_to(BUNDLE).as_posix(): p.read_bytes() for p in BUNDLE.rglob('*')
               if p.is_file() and p.name != 'SOURCE.md'}
        self.assertEqual(set(src), {'agent.yaml', 'eval_config.yaml', 'configs/sampling.yaml', 'prompts/system.md'})
        for alias in ('v2-a', 'v2-b'):
            staged = {p.name.split('__', 1)[1].replace('-SLASH-', '/'): p.read_bytes()
                      for p in DATA.glob(alias + '__*')}
            self.assertEqual(staged, src, alias)

    def test_source_md_hashes(self):
        pinned = stage_v2gen.bundle_files()
        self.assertEqual(hashlib.sha256(pinned['agent.yaml']).hexdigest(),
                         '680799291cc7d156d06fb7bfb5577f683ccc0d555b00e8ddb662d577f9bfa5e4')


class SelectionTests(unittest.TestCase):
    def test_each_launcher_selects_one_bundle_at_six_streams(self):
        queue = json.loads((DATA / 'queue.json').read_text(encoding='utf-8'))
        self.assertEqual(queue['phases'], ['generation'])  # build_rft_set.py maps traces via /generation/
        staged = queue['configs']['generation']
        self.assertEqual(staged['bundles'], ['v2-a', 'v2-b'])
        self.assertEqual(json.loads((DATA / 'bench_config.json').read_text(encoding='utf-8')), staged)
        for x, alias in (('a', 'v2-a'), ('b', 'v2-b')):
            text = launch(x)
            attempt = attempt_of(text)
            self.assertEqual(attempt, {'bundles': [alias], 'group_parallel': 6})
            self.assertEqual(text.count("config={**queue['configs'][phase],**ATTEMPT}\n"), 1)
            self.assertNotIn("config=queue['configs'][phase]\n", text)
            config = {**staged, **attempt}  # what the launcher writes to generation-config.json
            self.assertEqual(config['bundles'], [alias])
            self.assertEqual(len(config['tasks']), 202)
            self.assertEqual((config['concurrency'], config['group_parallel'], config['time_scale'],
                              config['max_bench_minutes'], config['task_source']), (2, 6, 1.6, 460, 'heldout'))
            self.assertEqual(config['bench_dataset'], 'raydestar/gemma-lora-rft-v2gen-20261020')
            self.assertIn(f"BENCH_DATASET='{config['bench_dataset']}'", text)
            self.assertIn(f"HELDOUT_DATASET='{config['bench_dataset']}'", text)

    def test_launchers_differ_only_in_attempt_lines(self):
        a, b = launch('a').splitlines(), launch('b').splitlines()
        self.assertEqual(len(a), len(b))
        diff = [(x, y) for x, y in zip(a, b) if x != y]
        self.assertEqual(len(diff), 4)
        self.assertEqual({x.split('=')[0].split(':')[0][:8] for x, _ in diff}, {'"""LoRA ', 'LABEL', 'ATTEMPT',
                                                                                'EVIDENCE'})

    def test_pool_tasks_are_the_manifest_and_not_reserved(self):
        from heldout_exclusions import is_heldout
        manifest = json.loads((DATA / 'pool__pool-manifest.json').read_text(encoding='utf-8'))
        tasks = json.loads((DATA / 'queue.json').read_text(encoding='utf-8'))['configs']['generation']['tasks']
        self.assertEqual(sorted(tasks), sorted(manifest['task_ids']))
        self.assertFalse([t for t in tasks if is_heldout({'task': t, 'repo': t.rsplit('_', 1)[0]})])
        self.assertFalse([t for t in tasks if t.startswith('fastapi')])

    def test_per_file_bench_download_and_evidence_slug(self):
        import prepare_screen
        for x in ('a', 'b'):
            text = launch(x)
            self.assertEqual(text.count(prepare_screen.BENCH_DOWNLOAD_ROBUST), 1)
            self.assertNotIn(prepare_screen.BENCH_DOWNLOAD, text)
            slug = evidence_slug(f'lora-rft-v2gen-{x}-vertex-20261020')
            self.assertEqual(text.count(f"EVIDENCE_DATASET='{slug}'"), 1)
            self.assertIn('threading.Thread(target=checkpoint_loop,daemon=True).start()', text)
            self.assertNotIn("'raydestar/gemma-colab-bench'", text)  # no shared evidence dataset any more
            for line in text.splitlines():
                if 'google.colab' in line:
                    self.assertRegex(line.strip(), r'^from google\.colab import (runtime|userdata)$')
        import run_bench_vertex
        self.assertEqual(run_bench_vertex.evidence_slug(launch('a').encode()),
                         evidence_slug('lora-rft-v2gen-a-vertex-20261020'))


class EvidenceTests(unittest.TestCase):
    """Run launch_a.py's spliced evidence functions on a fake /content tree."""

    def namespace(self, content):
        text = launch('a')
        start, end = text.index('# --- evidence'), text.index('# --- end evidence ---')
        ns = {'__name__': 'evidence_test'}
        exec(compile(text[start:end], 'evidence', 'exec'), ns)
        ns.update(CONTENT=content, WORK=content / 'working', EVBOX=content / 'evidence-upload',
                  DEST=content / 'structural-evidence/L', MARK=content / 'structural-attempt.json', LABEL='L',
                  START=time.monotonic())
        return ns

    def test_full_zip_keeps_traces_and_drops_adapters_and_big_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            content = Path(tmp)
            gen = content / 'working/generation'
            group = gen / 'groups/flask_4575'
            trace = group / 'results/v2-a/traces/trace_flask_4575.json'
            trace.parent.mkdir(parents=True)
            trace.write_text('{"steps": []}')
            (group / 'results/v2-a/logs').mkdir(parents=True)
            (group / 'results/v2-a/logs/flask_4575.log').write_text('log')
            run = {'task': 'flask_4575', 'bundle': 'v2-a', 'resolved': True,
                   'trace_path': '/content/working/generation/groups/flask_4575/results/v2-a/traces/'
                                 'trace_flask_4575.json'}
            (group / 'summary.json').write_text(json.dumps({'runs': [run]}))
            (gen / 'summary.json').write_text(json.dumps({'runs': [run]}))
            adapter = group / 'agents/v2-a/adapters/x/adapter_config.json'
            adapter.parent.mkdir(parents=True)
            adapter.write_text('{}')
            (gen / 'weights.safetensors').write_bytes(b'0' * 10)
            (content / 'structural-attempt.json').write_text('{}')
            (content / 'structural-generation.log').write_text('x' * 2000)
            (content / 'generation-config.json').write_text('{}')
            (content / 'structural-evidence/L').mkdir(parents=True)
            ns = self.namespace(content)
            ns['MAX_EVIDENCE_BYTES'] = 1000
            path, manifest = ns['build_full_zip'](ns['fresh'](content / 'evidence-upload/full'))
            names = set(zipfile.ZipFile(path).namelist())
            self.assertIn('working/generation/groups/flask_4575/results/v2-a/traces/trace_flask_4575.json', names)
            self.assertIn('working/generation/summary.json', names)
            self.assertIn('working/generation/groups/flask_4575/results/v2-a/logs/flask_4575.log', names)
            self.assertNotIn('working/generation/weights.safetensors', names)
            self.assertFalse([n for n in names if '/agents/v2-a/adapters/' in n])
            self.assertIn('structural-generation.log.tail', names)  # over the cap: tail kept, sha in manifest
            reasons = {m['path']: m['reason'] for m in manifest}
            self.assertEqual(reasons['working/generation/weights.safetensors'], 'adapter weights')
            self.assertEqual(reasons['structural-generation.log'], 'over size cap')
            # build_rft_set.local_trace maps the notebook path onto the extracted working/generation dir.
            from build_rft_set import local_trace
            out = content / 'extract'
            zipfile.ZipFile(path).extractall(out)
            self.assertTrue(local_trace(out / 'working/generation', run['trace_path']).is_file())

            snap = ns['build_snapshot']('t')
            snames = set(zipfile.ZipFile(snap).namelist())
            self.assertIn('working/generation/groups/flask_4575/summary.json', snames)
            self.assertFalse([n for n in snames if '/traces/' in n], 'snapshots stay small: no traces')
            status = json.loads((content / 'structural-evidence/L/run-status.json').read_text())
            self.assertEqual(status['per_bundle'], {'v2-a': {'returned': 1, 'resolved': 1, 'exceptions': 0,
                                                             'skipped': 0}})

    def test_1016_generation_evidence_fits(self):
        """The 10-16 v5l attempts (same pool, 6 streams): ~41 MB per attempt, ~11 MB zipped, largest file < 1 MB."""
        work = ROOT / 'eval/lora-rft-20261016/gen-a/full/working'
        if not work.is_dir():
            self.skipTest('10-16 evidence not downloaded')
        sizes = [p.stat().st_size for p in work.rglob('*') if p.is_file()]
        self.assertLess(max(sizes), 50 * 1024 * 1024)
        self.assertLess(sum(sizes), 200 * 1024 * 1024)


class VertexSpecTests(unittest.TestCase):
    def test_spec_passes_launch_file(self):
        for x in ('a', 'b'):
            info = submit_job.read_stage(HERE, f'launch_{x}.py')
            spec, est = submit_job.build_spec(info['launch_sha256'], info['dataset'], info['label'], 6.0,
                                              margin_hours=2.0, tasks=info['tasks'], launch_file=f'launch_{x}.py')
            args = spec['jobSpec']['workerPoolSpecs'][0]['containerSpec']['args']
            self.assertEqual(args[args.index('--launch-file') + 1], f'launch_{x}.py')
            self.assertEqual(args[args.index('--dataset') + 1], 'raydestar/gemma-lora-rft-v2gen-20261020')
            self.assertEqual(args[args.index('--soft-deadline-minutes') + 1], '460.0')
            self.assertEqual(spec['jobSpec']['scheduling']['timeout'], '28800s')
            self.assertEqual(spec['labels']['run'], f'lora-rft-v2gen-{x}-vertex-20261020')
            self.assertEqual(est['worst_case_usd'], round(submit_job.hourly()[1] * 8.0, 2))


if __name__ == '__main__':
    unittest.main()
