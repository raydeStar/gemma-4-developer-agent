"""Build and freeze an enlarged synthetic fixture for exact range retention."""
from cpu_guard import install
install()
import ast
from datetime import datetime, timezone
import importlib.metadata as md
import inspect
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from common import OUT, ROOT, load, save, members, sha


def main():
    from google.adk.apps import compaction, llm_event_summarizer
    from google.adk.flows.llm_flows import contents
    from swegemma.harness import agent_runner
    from swegemma.tools import workspace
    previous = ROOT/'eval/dev-loop/20261022-1820-bounded-source-prototype'
    old_plan = load(previous/'plan.json')
    assert members(previous/'fixture') == old_plan['fixture_members']
    assert members(ROOT/'submissions/ext-budgetaware-v2') == old_plan['bundle_members']
    files = load(previous/'fixture/files.json')
    ranges = []
    for path in ('packets.py', 'channels.py'):
        prefix = ''.join(f'# OMITTED_PREFIX_{i:03}: ' + 'padding only; never needed by the repair. '*3 + '\n' for i in range(160))
        suffix = ''.join(f'# OMITTED_SUFFIX_{i:03}: unrelated fixture padding.\n' for i in range(160))
        files[path] = prefix + files[path] + suffix
        functions = [node for node in ast.parse(files[path]).body if isinstance(node, ast.FunctionDef)]
        groups = [[functions[0]], functions[1:]] if path == 'packets.py' else [functions]
        for group in groups:
            ranges.append({'filepath': path, 'start_line': group[0].lineno, 'end_line': group[-1].end_lineno})
        assert len(files[path]) > 10000 and len(files[path].splitlines()) > 150
    script = [('run_command', {'command': 'git ls-files'})]
    script += [('read_file', spec) for spec in ranges]
    script += [('read_file', {'filepath': 'advisory.py'}), ('read_file', {'filepath': 'tests/test_delivery.py'})]
    script += [('read_file', {'filepath': f'notes/compat_{i:02}.txt'}) for i in range(14)]
    assert len(script) == 20
    fixture = OUT/'fixture'; fixture.mkdir()
    with tempfile.TemporaryDirectory(prefix='range-fixture-') as td:
        repo = Path(td)
        for name, source in files.items():
            target = repo/name; target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding='utf-8', newline='\n')
        subprocess.run(['git', 'init', '-q', str(repo)], check=True)
        subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Synthetic Fixture', '-c', 'user.email=synthetic@localhost', 'commit', '-qm', 'Synthetic range fixture'], check=True)
        baseline = subprocess.run([sys.executable, '-m', 'pytest', 'tests/test_delivery.py', '-q'], cwd=repo, capture_output=True, text=True)
        assert baseline.returncode == 1 and '5 failed, 1 passed' in baseline.stdout, baseline.stdout + baseline.stderr
        save(OUT/'fixture-baseline.json', {'state': 'EXPECTED_FAIL', 'passed': 1, 'failed': 5, 'inference_calls': 0})
        with tarfile.open(fixture/'toy.tgz', 'w:gz') as archive:
            for path in sorted(repo.rglob('*')):
                # Do not archive pytest caches or compiled Python.
                if path.is_file() and '__pycache__' not in path.parts and '.pytest_cache' not in path.parts:
                    data = path.read_bytes(); info = tarfile.TarInfo(path.relative_to(repo).as_posix())
                    info.size, info.mtime = len(data), 0
                    archive.addfile(info, io.BytesIO(data))
    save(fixture/'files.json', files)
    task = load(previous/'fixture/task.json')
    task['instance_id'] = 'synthetic_compaction_ranges_20261022'
    task['repo'] = 'synthetic/compaction-ranges'
    save(fixture/'task.json', task)
    plan = {
        'created_utc': datetime.now(timezone.utc).isoformat(), 'scope': 'CPU-only range-retention research; not a deployable competition candidate',
        'mechanism': 'Retain exact successful read_file ranges through real compaction without reading or stitching gaps.',
        'schedule': ['control', 'bounded'], 'script': script, 'fixture_ranges': ranges, 'limit_chars': 8000,
        'policy': 'Keep disjoint ranges separately. New overlap supersedes the entire older overlapping range. Conflicting overlapping text or total line count invalidates that file before adding the new observation. Failed/truncated reads invalidate the file. Potential mutations clear all.',
        'compaction': {'compaction_interval': 15, 'overlap_size': 2, 'token_threshold': 14336, 'event_retention_size': 5},
        'compaction_change': 'Current official HARNESS_README freshly downloaded: interval 15, formerly frozen interval 5. Threshold and retained event count unchanged. Both new CPU arms use 15; no hosted parity claim.',
        'limits': old_plan['limits'], 'resources': old_plan['resources'], 'prior_gpu_minutes_today': old_plan['prior_gpu_minutes_today'],
        'bundle_members': old_plan['bundle_members'], 'fixture_members': members(fixture),
        'original_fixture_members': old_plan['fixture_members'],
        'prototype_files': {p.name: sha(p) for p in OUT.glob('*.py')},
        'runtime_files': {inspect.getfile(m): sha(inspect.getfile(m)) for m in [compaction, llm_event_summarizer, contents, agent_runner, workspace]},
        'packages': {k: md.version(k) for k in ['swegemma', 'adk-submission', 'google-adk', 'litellm']},
        'official_document_sha256': sha(OUT/'official-HARNESS_README.md'),
        'acceptance': ['CPU range and compatibility checks pass', 'Actual compaction removes source read events in both arms',
                       'Five exact observations including two disjoint ranges from packets.py remain <=8000 characters with no unseen padding',
                       'Scripted bounded repair grades 6/6 while source-absent control remains 1/6; stale carries cleared'],
        'model_benefit': 'UNTESTED', 'direct_competition_compatibility': 'UNSUPPORTED', 'full_panel': 'PARK'}
    save(OUT/'plan.json', plan)
    print('Range fixture frozen; no unseen lines smuggled into the luggage.')


if __name__ == '__main__':
    main()
