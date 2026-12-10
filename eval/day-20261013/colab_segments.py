"""Read two authorized allocation segments without rewriting either source run."""
import hashlib
import json
import re
from pathlib import Path

SETTINGS = ('bundles', 'concurrency', 'task_parallel', 'time_scale', 'model_handle')
ENVIRONMENT = ('gpus', 'package_versions', 'model_handle', 'model_config_sha256')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index(rows):
    keyed = {(row['task'], row['bundle']): row for row in rows}
    if len(keyed) != len(rows):
        raise ValueError('Duplicate result rows; do not choose a preferred attempt')
    return keyed


def combine(original, completion, tasks, bundles, remaining, interrupted):
    """Only the approved, whole missing pairs may enter the second segment."""
    first, second = index(original), index(completion)
    expected = {(task, bundle) for task in tasks for bundle in bundles}
    remaining_keys = {(task, bundle) for task in remaining for bundle in bundles}
    if first.keys() & second.keys():
        raise ValueError('Completion repeats a returned result')
    if set(second) != remaining_keys or set(first) != expected - remaining_keys:
        raise ValueError('Missing, extra or partly repeated task pairs')
    if not set(interrupted) <= set(remaining):
        raise ValueError('Interrupted task is outside the authorized remainder')
    if any(row.get('skipped') for row in [*first.values(), *second.values()]):
        raise ValueError('Skipped rows cannot complete a comparison')
    merged = {**first, **second}
    return [merged[task, bundle] for task in tasks for bundle in bundles]


def recover_interrupted_runtime(workers, console):
    """The group's periodic parent save omits env/server; require surviving source evidence."""
    if not workers:
        raise ValueError('No worker runtime evidence survives')
    reference = {key: workers[0]['env'][key] for key in ENVIRONMENT}
    if any({key: worker['env'].get(key) for key in ENVIRONMENT} != reference for worker in workers):
        raise ValueError('Worker runtime metadata differs')
    startups = re.findall(r'^vLLM ready in ([0-9]+(?:\.[0-9]+)?) s$', console, re.MULTILINE)
    if len(startups) != 1 or float(startups[0]) <= 0:
        raise ValueError('Exactly one successful server startup receipt is required')
    return reference, {'startup_seconds': float(startups[0]), 'source': 'bench.log'}


def read_segment(directory, stage, freeze, interrupted=()):
    directory = Path(directory)
    manifest_path = directory / 'download-receipt.json'
    manifest = json.loads(manifest_path.read_text())
    expected_label = 'locate-guard-heldout-20261013-attempt2' + ('' if interrupted else '-continuation')
    if manifest.get('attempt_label') != expected_label:
        raise ValueError('Unexpected attempt label')
    for entry in manifest['files']:
        path = directory / entry['name']
        if digest(path) != entry['sha256']:
            raise ValueError('Downloaded evidence changed: ' + entry['name'])
    parent_path = directory / 'summary.json'
    parent = json.loads(parent_path.read_text())
    for key in (*SETTINGS, 'tasks', 'max_bench_minutes'):
        if parent['config'].get(key) != stage[key]:
            raise ValueError('Segment settings differ: ' + key)
    if parent.get('errors'):
        raise ValueError('Segment has a worker infrastructure failure')
    if not interrupted and not parent.get('finished'):
        raise ValueError('Completion segment has not finished')
    rows, unfinished, workers = [], [], []
    sources = {str(parent_path): digest(parent_path), str(manifest_path): digest(manifest_path)}
    observed_groups = set()
    for path in sorted(directory.glob('groups/*/summary.json')):
        part = json.loads(path.read_text())
        workers.append(part)
        name = path.parent.name
        sources[str(path)] = digest(path)
        for key in SETTINGS:
            if part['config'].get(key) != stage[key]:
                raise ValueError('Worker settings differ: ' + name + '/' + key)
        for arm, member_key in [('v4-editguard', 'exact_engine_control_members'),
                                ('v4-locate-guard', 'candidate_members')]:
            bundle = path.parent / 'agents' / arm
            actual = {p.relative_to(bundle).as_posix(): digest(p) for p in bundle.rglob('*')
                      if p.is_file() and '__pycache__' not in p.parts}
            if actual != freeze[member_key]:
                raise ValueError('Worker bundle changed: ' + name + '/' + arm)
        if not part.get('finished'):
            if part['runs']:
                raise ValueError('Interrupted worker has returned rows; explicit adjudication required')
            unfinished.extend(part['config']['tasks'])
            continue
        observed_groups.add(name)
        recorded = parent.get('groups', {}).get(name, {})
        if recorded.get('returncode') != 0:
            raise ValueError('Worker did not finish cleanly: ' + name)
        worker_expected = {(task, arm) for task in part['config']['tasks'] for arm in stage['bundles']}
        if set(index(part['runs'])) != worker_expected:
            raise ValueError('Worker has missing or extra rows: ' + name)
        rows.extend(part['runs'])
    if sorted(unfinished) != sorted(interrupted):
        raise ValueError('Interrupted workers differ from the authorized replacement')
    if set(parent.get('groups', {})) != observed_groups:
        raise ValueError('Parent worker ledger differs from source summaries')
    if index(rows) != index(parent['runs']):
        raise ValueError('Parent rows differ from completed worker evidence')
    if interrupted:
        cap_path = directory / 'time-cap.json'
        cap = json.loads(cap_path.read_text())
        if cap != {'status': 'INCOMPLETE', 'reason': '140min allocation guard'}:
            raise ValueError('Original interruption was not the approved allocation cutoff')
        sources[str(cap_path)] = digest(cap_path)
    identity_path = directory / 'runtime-identity.json'
    identity = json.loads(identity_path.read_text())
    sources[str(identity_path)] = digest(identity_path)
    if interrupted and (not parent.get('env') or not parent.get('server')):
        console_path = directory / 'bench.log'
        env, server = recover_interrupted_runtime(workers, console_path.read_text(errors='replace'))
        parent = {**parent, 'env': env, 'server': server,
                  'runtime_metadata_recovered_from': 'all worker environments and one bench.log startup line'}
        sources[str(console_path)] = digest(console_path)
    if not parent.get('server', {}).get('startup_seconds'):
        raise ValueError('No successful server startup receipt')
    if any({key: worker['env'].get(key) for key in ENVIRONMENT} !=
           {key: parent['env'].get(key) for key in ENVIRONMENT} for worker in workers):
        raise ValueError('Parent and worker runtime metadata differ')
    if parent.get('env', {}).get('package_versions') != identity['packages']:
        raise ValueError('Recorded packages differ from runtime identity')
    return parent, rows, identity, sources


def read_completion(prior, current, here, freeze):
    proposal = json.loads((here / 'colab-completion-proposal.json').read_text())
    grant = json.loads((here / 'colab-completion-owner-grant.json').read_text(encoding='utf-8-sig'))
    if (grant.get('owner_reply') != 'Run the remaining 16 pairs once'
            or grant.get('launch_sha256') != proposal['launch_sha256']):
        raise ValueError('Exact completion authorization is missing')
    stage1 = json.loads((here / 'colab-config-v3.json').read_text())
    stage2 = json.loads((here / 'colab-config-v4.json').read_text())
    if any(stage1[key] != stage2[key] for key in SETTINGS):
        raise ValueError('Experiment settings changed between segments')
    if stage2['tasks'] != proposal['completion_tasks']:
        raise ValueError('Completion task order changed')
    first, rows1, identity1, sources1 = read_segment(prior, stage1, freeze,
        proposal['interrupted_pair_replacement'])
    second, rows2, identity2, sources2 = read_segment(current, stage2, freeze)
    if identity1 != identity2:
        raise ValueError('Runtime/parser identity changed between segments')
    for key in ('model_handle', 'model_config_sha256', 'package_versions', 'gpus'):
        if first['env'].get(key) != second['env'].get(key):
            raise ValueError('Model/runtime environment changed: ' + key)
    rows = combine(rows1, rows2, freeze['tasks'], stage1['bundles'],
                   proposal['completion_tasks'], proposal['interrupted_pair_replacement'])
    audit = {'segmented_comparison': True, 'original_outcome': 'INCOMPLETE_ALLOCATION_GUARD',
        'preserved_completed_pairs': len(rows1) // len(stage1['bundles']),
        'completion_pairs': len(rows2) // len(stage1['bundles']),
        'interrupted_pair_replacement': proposal['interrupted_pair_replacement'],
        'original_interrupted_attempts_retained': True,
        'single_uninterrupted_panel': False, 'source_summaries_not_modified': True,
        'original_runtime_metadata_recovery': first.get('runtime_metadata_recovered_from'),
        'server_startups_seconds': [first['server']['startup_seconds'], second['server']['startup_seconds']],
        'source_files': {**sources1, **sources2, **{str(here / name): digest(here / name) for name in
            ('colab-completion-proposal.json', 'colab-completion-owner-grant.json')}}}
    # This is an in-memory analysis view, never a replacement source summary.
    view = {**first, 'runs': rows, 'finished': second['finished'],
        'groups': {**{'original/' + k: v for k, v in first['groups'].items()},
                   **{'completion/' + k: v for k, v in second['groups'].items()}},
        'segmentation': audit}
    return view, audit
