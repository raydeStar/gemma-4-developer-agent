"""Freeze initial-image preparation fixture and metadata-plan evidence."""
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'eval/lora/recovery-review-20261012'


def main():
    hashes = {}
    def bind(path, expected=None):
        path = Path(path)
        value = hashlib.sha256(path.read_bytes()).hexdigest()
        if expected is not None and value != expected:
            raise ValueError('Frozen file changed')
        hashes[str(path.relative_to(ROOT))] = value
        return value
    previous = BASE/'continuation-check-20261012.json'
    bind(previous)
    source = json.loads(previous.read_bytes())
    for path, expected in source['source_hashes'].items():
        bind(ROOT/path, expected)
    installed = {**source['installed_source_identities'], **source['additional_adk_source_identities']}
    for name, expected in installed.items():
        path = Path(importlib.import_module(name).__file__)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected['sha256']:
            raise ValueError('Installed runtime changed')
    plans = BASE/'prospective-roster/initial-image-plans-20261012/index.json'
    bind(plans)
    index = json.loads(plans.read_bytes())
    for path, expected in index['source_hashes'].items():
        bind(ROOT/path, expected)
    for iid, expected in index['plan_hashes'].items():
        bind(plans.parent/(iid+'.json'), expected)
    for name in ('recovery_initial_image.py', 'test_recovery_initial_image.py',
                 'plan_recovery_initial_images.py', 'record_initial_image_check.py'):
        bind(ROOT/'dev/lora'/name)
    for name in ('initial-image-first-check-20261012.log', 'initial-image-fixture-check-20261012.log',
                 'initial-image-integration-check-20261012.log'):
        bind(BASE/name)
    log = (BASE/'initial-image-integration-check-20261012.log').read_bytes()
    log = log.decode('utf-16' if log.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8')
    if 'Ran 11 tests' not in log or not log.rstrip().endswith('OK'):
        raise ValueError('Final fixture evidence missing')
    result = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'INITIAL_IMAGE_PREPARATION_SYNTHETICALLY_VERIFIED_AND_PLANNED',
        'previous_goal_turn': 'PROGRESS: installed target continuation loop and dispatch metering passed seventeen CPU tests.',
        'tests': [
            {'scheduled': 11, 'passed': 7, 'failures': 3, 'errors': 1, 'exit_code': 1,
             'cause': 'Fake source create returned a reference rather than image ID; fixture Python executable was not on PATH.'},
            {'scheduled': 11, 'passed': 10, 'failures': 1, 'exit_code': 1,
             'cause': 'Fixture command matching missed the shell-quoted inventory program, leaving its Python executable unmapped.'},
            {'scheduled': 11, 'passed': 11, 'exit_code': 0},
        ],
        'final_distinct_tests_passed': 11,
        'scope': 'Fake Docker API with real temporary POSIX files, original reviewed Git setup, whole fixture filesystem hashing and prepared-image manager startup.',
        'verified': [
            'Preparation starts from a pinned original image, not either evaluator control container.',
            'The preparation API has no evaluator/task body inputs, file-upload operation, test runner, model call or image pull.',
            'Known setup template, base commit, source manifest/config/rootfs and passing-control provenance are bound.',
            'Builder is one CPU/four GiB with no network, mounts or GPU device requests; only its owned container may be removed.',
            'Base Git root/HEAD, clean worktree, sole retained ref, empty reflogs and absence of unreachable Git objects are checked after setup.',
            'Persistent file content hashes/modes/ownership/symlink targets are inventoried, including dependencies outside the repository; file bodies are not printed.',
            'Inventory rejects excessive regular-file bytes and unsupported persistent special files.',
            'Idle builder is paused, committed with its source layers/configuration retained and removed; no unpause retry occurs.',
            'Prepared fixture image can start through the existing prepared-runtime manager without rerunning setup.',
            'Unknown setup exit, source drift, dirty source layer, extra mounts, journal failure and uncertain removal do not yield ready artifacts.',
        ],
        'metadata_planning': {
            'prepared_plans': index['prepared_plans'], 'scheduled_roster_tasks': index['scheduled_roster_tasks'],
            'unresolved_tasks': len(index['unresolved']), 'repositories_with_plans': len(index['repositories_with_plans']),
            'task_body_files_opened': 0, 'evaluator_input_files_opened': 0,
            'plan_directory': str(plans.parent.relative_to(ROOT)),
            'all_failed_prior_attempts_preserved': True, 'roster_replacements': 0,
        },
        'limitations': [
            'No real image was prepared, committed or started in this step; all eleven plans remain unexecuted.',
            'A file inventory provides identity, not a semantic proof that every upstream image file is free of future answers.',
            'Actual preserved dependency artifacts, dirty/ignored state and real Docker lifecycle behavior still need review during an admitted episode.',
            'Reported Docker image sizes and an eight-GiB inventory bound are not proof of physical disk consumption; retain a thirty-two-GiB reserve and check live storage.',
            'The preparation primitive accepts caller-bound metadata; a real launcher still must enforce complete episode admission and one-attempt scheduling.',
            'Actual bundle/engine/teacher/cost, independent final verification and five unresolved environments still block collection.',
            'These fixtures do not repeat task controls, prove environment stability, admit training examples or authorize a collection launch.',
        ],
        'new_real_containers': 0, 'task_test_invocations': 0, 'model_calls': 0,
        'paid_calls': 0, 'gpu_calls': 0, 'new_training_admissions': 0,
        'collection_launchable': False, 'owner_gpu_hold': 'Active',
        'prior_workspace_bindings_reverified': len(source['source_hashes']),
        'prior_installed_bindings_reverified': len(installed),
        'plan_source_bindings_reverified': len(index['source_hashes']),
        'free_c_drive_bytes': shutil.disk_usage('/mnt/c').free,
        'installed_source_identities': installed, 'source_hashes': hashes,
    }
    with (BASE/'initial-image-check-20261012.json').open('x') as output:
        json.dump(result, output, indent=2)
        output.write('\n')
    print(json.dumps({key: result[key] for key in (
        'state', 'final_distinct_tests_passed', 'prior_workspace_bindings_reverified',
        'prior_installed_bindings_reverified', 'plan_source_bindings_reverified', 'collection_launchable')}))


if __name__ == '__main__':
    main()
