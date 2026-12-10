"""Prepare metadata-only image plans; never decode task/evaluator bodies or run Docker."""
from datetime import datetime, timezone
import json
from pathlib import Path

from heldout_exclusions import is_heldout
from source_intake import competition_exclusions
from recovery_container_capsule import encode, write_new
from recovery_prepared_runtime import digest, repository_root

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'eval/lora/recovery-review-20261012'
ROSTER = BASE/'prospective-roster'
OUT = ROSTER/'initial-image-plans-20261012'


def main():
    bindings = {}
    def bind(path, expected=None):
        path = Path(path)
        actual = digest(path.read_bytes())
        if expected is not None and expected != actual:
            raise ValueError('Metadata binding changed: '+str(path.relative_to(ROOT)))
        bindings[str(path.relative_to(ROOT))] = actual
        return actual
    def read(path):
        bind(path)
        return json.loads(Path(path).read_bytes())
    roster = read(ROSTER/'roster.json')
    roster_plan = read(ROSTER/'plan.json')
    bind(ROSTER/'plan.json', roster['plan_sha256'])
    for path, expected in roster_plan['input_sha256'].items():
        bind(ROOT/path, expected)
    staged = read(ROSTER/'input-staging/result.json')
    template = read(ROSTER/'input-staging/setup-template-review.json')['template']
    initial = read(BASE/'collection-environment-closeout-20261012.json')
    latest = read(ROSTER/'environment-remediation-v3-20261012/closeout.json')
    if (staged['state'] != 'SOURCE_VERIFIED_INPUTS_STAGED_NOT_EXECUTED'
            or latest['scheduled_roster_tasks'] != 16
            or len(roster['selected']) != 16 or len(roster['repositories']) != 8
            or latest['current_tasks_with_passing_controls'] != 11
            or latest['remaining_owned_containers']):
        raise ValueError('Frozen roster/control state changed')
    stage_by_id = {row['instance_id']: row for row in staged['rows']}
    eligible = set(latest['current_passing_task_ids'])
    banned = competition_exclusions()
    control_bindings = {**initial['evidence_sha256'], **latest['evidence_sha256']}
    rows, unresolved = [], []
    # Admit metadata before considering any task-specific plan. There is no task
    # body decoder, image pull or Docker import anywhere in this script.
    for task in roster['selected']:
        iid = task['instance_id']
        if iid in banned or is_heldout({'instance_id': iid, 'repo': task['repository']}):
            raise ValueError('Reserved identity cannot enter preparation plans')
        if iid not in eligible:
            unresolved.append({'task_id': iid, 'repository': task['repository'],
                               'state': 'NO_PREPARATION_PLAN_INITIAL_CONTROLS_UNRESOLVED'})
            continue
        matches = [path for path in control_bindings if path.endswith('/'+iid+'/result.json')]
        accepted = []
        for relative in matches:
            bind(ROOT/relative, control_bindings[relative])
            receipt = read(ROOT/relative)
            if receipt.get('controls_passed') is True:
                accepted.append((relative, receipt))
        if len(accepted) != 1:
            raise ValueError('Passing initial-control receipt is ambiguous')
        relative, control = accepted[0]
        if control.get('remaining_owned_containers') or not all(row['container_removed'] for row in control['rows']):
            raise ValueError('Initial controls have unresolved container ownership')
        stage = stage_by_id[iid]
        expected_setup = template.replace('BOUND_BASE_COMMIT', task['parent_commit'])
        if digest(expected_setup.encode()) != stage['pre_commands_sha256']:
            raise ValueError('Task setup differs from reviewed template')
        identity_path = ROSTER/'image-identities'/f'{iid}.receipt.json'
        manifest_path = ROSTER/'image-identities'/f'{iid}.manifest.json'
        config_path = ROSTER/'environment-metadata'/f'{iid}.json'
        identity = read(identity_path)
        bind(manifest_path, identity['image_digest'].removeprefix('sha256:'))
        config = read(config_path)
        if identity['state'] != 'MANIFEST_RESOLVED' or config['config_sha256'] != identity['config_digest'].removeprefix('sha256:'):
            raise ValueError('Pinned image metadata changed')
        control_plan_path = (ROOT/relative).parent/'plan.json'
        control_plan = read(control_plan_path)
        if (control_plan['base_commit'] != task['parent_commit']
                or control_plan['workdir'] != task['workdir']
                or control_plan['image'] != 'aweaiteam/scaleswe@'+identity['image_digest']):
            raise ValueError('Passing control used a different environment')
        for path, expected in control_plan['source_hashes'].items():
            bind(ROOT/path, expected)
        rows.append({
            'state': 'INITIAL_IMAGE_PREPARATION_BOUND_NOT_EXECUTED',
            'task_id': iid, 'repository': task['repository'], 'base_commit': task['parent_commit'],
            'root': repository_root(task['workdir']), 'source_image': control_plan['image'],
            'owner': 'gemma-recovery-initial-image-20261012',
            'setup_template_sha256': digest(template.encode()),
            'source_setup_sha256': stage['pre_commands_sha256'],
            'initial_controls_passed': True, 'control_receipt': relative,
            'control_receipt_sha256': bindings[relative], 'control_plan_sha256': bind(control_plan_path),
            'manifest_path': str(manifest_path.relative_to(ROOT)),
            'manifest_sha256': bindings[str(manifest_path.relative_to(ROOT))],
            'config_metadata_path': str(config_path.relative_to(ROOT)),
            'config_metadata_sha256': bindings[str(config_path.relative_to(ROOT))],
            'agent_input_sha256': stage['files']['agent-input.json']['sha256'],
            'agent_input_bytes': stage['files']['agent-input.json']['bytes'],
            'agent_input_not_copied_into_image': True,
            'maximum_image_bytes': 8589934592, 'minimum_free_disk_bytes': 32212254720,
            'max_concurrent_builders': 1, 'cpu_cores': 1, 'memory_bytes': 4294967296,
            'automatic_retry': False, 'network': 'none', 'gpu_devices': 0,
            'image_pull_allowed': False, 'evaluator_upload_allowed': False,
            'initial_controls_repeat_allowed': False, 'collection_admission': False,
        })
    if {row['task_id'] for row in unresolved} != set(latest['remaining_unready_task_ids']):
        raise ValueError('Unresolved roster membership changed')
    for name in ('recovery_initial_image.py', 'test_recovery_initial_image.py',
                 'plan_recovery_initial_images.py', 'collection_image_identity.py',
                 'recovery_prepared_runtime.py', 'recovery_container_capsule.py'):
        bind(ROOT/'dev/lora'/name)
    OUT.mkdir(exist_ok=False)
    for row in rows:
        row['preparation_code_sha256'] = bindings['dev/lora/recovery_initial_image.py']
        write_new(OUT/(row['task_id']+'.json'), encode(row))
    index = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'INITIAL_IMAGE_PLANS_PREPARED_NOT_EXECUTED',
        'scheduled_roster_tasks': 16, 'prepared_plans': len(rows), 'unresolved': unresolved,
        'repositories_with_plans': sorted({row['repository'] for row in rows}),
        'task_body_files_opened': 0, 'evaluator_input_files_opened': 0,
        'containers_created': 0, 'tests_run': 0, 'model_calls': 0, 'gpu_calls': 0,
        'prior_control_containers_reused': 0, 'new_training_admissions': 0,
        'collection_launchable': False, 'owner_gpu_hold': 'Active',
        'plan_hashes': {row['task_id']: digest((OUT/(row['task_id']+'.json')).read_bytes()) for row in rows},
        'remaining_requirements': [
            'Bind the complete actual episode and its immutable bundle/engine/teacher/cost before launching.',
            'Decide the five unresolved environments without silently replacing or shrinking the frozen roster.',
            'Inventory actual prepared image contents; source-image provenance alone does not prove all upstream files are free of answers.',
            'Verify real image commit/restore and final repair independently; fixture passes do not satisfy those gates.',
            'Check actual disk availability and retain every failed preparation; no automatic retry or garbage collection.',
        ],
        'source_hashes': bindings,
    }
    write_new(OUT/'index.json', encode(index))
    print(json.dumps({key: index[key] for key in (
        'state', 'prepared_plans', 'scheduled_roster_tasks', 'task_body_files_opened',
        'evaluator_input_files_opened', 'containers_created', 'collection_launchable')}))


if __name__ == '__main__':
    main()
