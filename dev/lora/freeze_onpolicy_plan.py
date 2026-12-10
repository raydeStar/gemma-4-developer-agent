"""Freeze the qualified local pool and CPU preparation; never launch paid work."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

from heldout_exclusions import is_heldout

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'eval/onpolicy-20261013'
DAY = ROOT / 'eval/day-20261013'
WORK = {'test-source-review': Path('/home/raydestar/gemma4-onpolicy-public-20261013'),
        'rebench-v2-review': Path('/home/raydestar/gemma4-onpolicy-rebenchv2-20261013')}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative_path(value):
    path = Path(str(value).replace('\\', '/'))
    assert not path.is_absolute() and '..' not in path.parts
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    audit = json.loads(args.audit.read_text())
    assert audit['state'] == 'CONTROL_POOL_READY' and not audit['audit_failures']
    roster = audit['admitted_metadata']
    assert 200 <= len(roster) <= 300 and len({r['instance_id'] for r in roster}) == len(roster)
    assert not any(is_heldout(row) for row in roster)
    exclusions, environments, selected, training_inventory, training_repositories = {}, {}, [], {}, set()
    for source in {row['source'] for row in roster}:
        intake = json.loads((ROOT / relative_path(source) / 'intake.json').read_text())
        for rel, digest in intake['exclusion_inputs'].items():
            assert sha(ROOT / relative_path(rel)) == digest, 'Exclusion ledger changed since intake'
            if rel in exclusions:
                assert exclusions[rel] == digest
            exclusions[rel] = digest
        source_dir = ROOT / relative_path(source)
        for roster_path in [source_dir / 'source/metadata.json', *sorted((source_dir / 'source').glob('expansion-*/metadata.json'))]:
            for item in json.loads(roster_path.read_text()):
                if not item['prefilter_reasons']:
                    training_inventory[item['source_instance_id']] = {key: item[key] for key in
                        ('instance_id', 'source_instance_id', 'repo', 'base_commit')}
                    training_repositories.add(item['repo'].lower())
        canonical_files = [source_dir / 'canonical-repository-check.json', *sorted((source_dir / 'source').glob('expansion-*/canonical-checks.json'))]
        for canonical_file in canonical_files:
            if canonical_file.exists():
                for item in json.loads(canonical_file.read_text()):
                    training_repositories.add(item['canonical'].lower())
    for row in roster:
        source = ROOT / relative_path(row['source'])
        snapshot = source / 'snapshots' / (row['instance_id'] + '.tgz')
        assert sha(snapshot) == row['snapshot_sha256']
        for rel, digest in row['control_evidence'].items():
            assert sha(ROOT / relative_path(rel)) == digest
        metadata_path = WORK[source.name] / 'envs' / row['instance_id'] / 'metadata-ready.json'
        metadata = json.loads(metadata_path.read_text())
        assert metadata['snapshot_sha256'] == row['snapshot_sha256']
        parent = Path(metadata['parent'])
        lock = parent / 'requirements.lock'
        if not lock.exists():
            lock = source / 'env' / parent.name / 'requirements.lock'
        key = source.name + '/' + parent.name
        environments[key] = {'local_parent': str(parent), 'lock_path': str(lock), 'lock_sha256': sha(lock),
                             'requirements_lock': lock.read_text(), 'python': '3.12',
                             'portability': 'Rebuild on Colab and repeat environment fidelity checks; local qualification is not remote runtime proof.'}
        selected.append(dict(row, environment_recipe=key, metadata_receipt_sha256=sha(metadata_path),
                             snapshot_path=str(snapshot.relative_to(ROOT))))
    freeze = json.loads((DAY / 'a-freeze.json').read_text())
    archive = DAY / 'v4-locate-guard.zip'
    assert sha(archive) == freeze['archive_sha256']
    binding_path = BASE / 'compiled-locate-binding-async.json'
    binding = json.loads(binding_path.read_text())
    assert binding['bundle_archive_sha256'] == freeze['archive_sha256']
    assert binding['members'] == freeze['candidate_members']
    tools_path = ROOT / 'eval/lora/tools_v4-locate-guard.json'
    assert json.loads(tools_path.read_text()) == binding['compiled']['tools']
    control_runtime = json.loads((DAY / 'colab-attempt2-return-v12/runtime-source-identity.json').read_text())
    pinned = {}
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name, parse_wheel_filename
    for line in (DAY / 'colab-attempt2-return-v12/pip_freeze.txt').read_text().splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        if '==' in line:
            name, version = line.split('==', 1)
            pinned[canonicalize_name(name)] = version
        elif ' @ ' in line:
            requirement = Requirement(line)
            wheel = Path(unquote(urlsplit(requirement.url).path)).name
            if wheel.endswith('.whl'):
                name, version, _, _ = parse_wheel_filename(wheel)
                assert canonicalize_name(requirement.name) == name
                pinned[name] = str(version)
    packages = ['vllm', 'torch', 'swegemma', 'adk-submission', 'adk-eval-core', 'google-adk', 'litellm', 'transformers']
    runtime = {'packages': {name: pinned[name] for name in packages},
               'sources': {name: row['sha256'] for name, row in control_runtime['sources'].items()},
               'source': 'Observed same-day A exact-engine control; recheck before paid generation.'}
    readout = json.loads((DAY / 'd-12b/readout-213400.json').read_text())['control_31b']
    assert readout['returned'] == 54
    mean_hours = sum(row['wall_seconds'] for row in readout['rows']) / 54 / 3600
    rate = 6.77
    estimates = {str(attempts): {str(concurrency): round((len(roster) * attempts * mean_hours / concurrency + 0.5) * rate, 2)
                               for concurrency in [3, 6]} for attempts in [2, 3, 4]}
    args.out.mkdir(parents=False, exist_ok=False)
    consumption_path = args.out / 'training-consumption.json'
    consumption_path.write_text(json.dumps({'at_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'All staged training candidates, including rejected and still-unattempted controls; keep out of future heldout selection.',
        'instance_ids': sorted(r['instance_id'] for r in training_inventory.values()),
        'source_instance_ids': sorted(training_inventory), 'repositories_and_aliases': sorted(training_repositories),
        'selected_qualified_tasks': len(roster), 'candidate_inventory': list(training_inventory.values()),
        'historical_ledgers_modified': False}, indent=2))
    runtime_path = args.out / 'runtime-requirements.json'
    runtime_path.write_text(json.dumps(runtime, indent=2))
    manifest = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'CPU_PREPARATION_COMPLETE_PAID_LAUNCH_NOT_READY',
                'roster': selected, 'qualified_tasks': len(selected), 'control_audit': {'path': str(args.audit), 'sha256': sha(args.audit)},
                'exclusion_inputs': exclusions, 'environment_recipes': environments,
                'training_consumption': {'path': str(consumption_path), 'sha256': sha(consumption_path)},
                'identity': {'model': binding['compiled']['model'].removeprefix('openai/'),
                             'bundle_sha256': sha(archive), 'runtime_sha256': sha(runtime_path), 'tools_sha256': sha(tools_path)},
                'compiled_binding': {'path': str(binding_path), 'sha256': sha(binding_path)},
                'bundle': str(archive), 'tools': str(tools_path), 'attempts_per_task': 3, 'max_kept_per_task': 2,
                'learner_selection': 'Retains the owner-requested v4-locate-guard for preparation. A rejected it for upload; no promotion or replacement is implied.',
                'thought_loss': True, 'capture': 'Exact per-request model tokens; unsuccessful/missing attempts stay in denominators.',
                'generation_estimate': {'original_budget_cu': 50, 'rate_cu_per_hour': rate, 'setup_hours': 0.5,
                    'mean_31b_control_task_hours': mean_hours, 'units_by_attempt_count_and_concurrency': estimates,
                    'limitations': 'Measured on a different task panel. Scaling by concurrency is illustrative and not a guaranteed price.'},
                'training': {'rank': 16, 'learning_rate': 5e-5, 'epochs': 1, 'budget_cu': 20},
                'evaluation': {'budget_cu': 20, 'pairing': 'Exact-engine base versus adapter on v1, v2 if ready',
                    'gate': 'Adapter beats base without more timeouts; report repeated/invalid calls and long generations.'},
                'remaining_before_paid_launch': ['Integrate provider with official episode runner and final patch verification.',
                    'Verify collector fidelity and port the qualified environments on the exact remote engine.',
                    'Resolve cost: the planned three attempts exceed the original 50-unit generation budget.'],
                'teacher_pipeline': 'Stopped; artifacts retained.', 'other_model_sft': 'Stopped.',
                'lane_c_model_calls': 0, 'lane_c_paid_compute_launched': False}
    path = args.out / 'manifest.json'
    path.write_text(json.dumps(manifest, indent=2))
    print(json.dumps({'state': manifest['state'], 'qualified': len(roster), 'environment_recipes': len(environments),
                      'planned_generation_estimate_cu': estimates['3'], 'manifest': str(path), 'sha256': sha(path)}))


if __name__ == '__main__':
    main()
