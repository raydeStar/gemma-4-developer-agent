"""Stage the existing qualified pool without choosing a learner or running tasks.

Only admitted task rows are decoded; other JSONL rows are identified by their
leading ID and skipped. No task text, reference patch or test body is printed.
Remote environment controls and collection fidelity are still required.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from onpolicy_campaign import schedule

ROOT = Path(__file__).resolve().parents[2]
HEADER = re.compile(rb'^\s*\{\s*"instance_id"\s*:\s*("(?:[^"\\]|\\.)*")\s*[,}]')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def selected_rows(paths, admitted):
    found = {}
    for path in paths:
        with Path(path).open('rb') as stream:
            for line in stream:
                if not line.strip():
                    continue
                header = HEADER.match(line)
                if not header:
                    raise ValueError('Task source no longer has a metadata-first layout')
                iid = json.loads(header[1])
                if iid not in admitted:
                    continue
                if iid in found:
                    raise ValueError('Duplicate admitted task source: ' + iid)
                data = json.loads(line)
                if any(data[key] != admitted[iid][key] for key in ('instance_id', 'repo', 'base_commit')):
                    raise ValueError('Task source differs from admitted metadata: ' + iid)
                found[iid] = line if line.endswith(b'\n') else line + b'\n'
    if found.keys() != admitted.keys():
        raise ValueError('Task source is missing admitted IDs')
    return found


def local(relative):
    path = (ROOT / str(relative).replace('\\', '/')).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError('Pool input escapes workspace')
    return path


def frozen_sources(paths):
    bindings = {}
    for path in paths:
        plan_path = path.parent.parent / 'plan.json' if path.parent.name == 'source' else path.parent / 'plan.json'
        plan = json.loads(plan_path.read_text())
        expected = plan['task_file_sha256'] if path.parent.name == 'source' else plan['source_files'][path.name]
        if sha(path) != expected:
            raise ValueError('Task bytes differ from the original qualification plan: ' + str(path))
        bindings[str(path)] = {'plan': str(plan_path), 'sha256': expected}
    return bindings


def audit_staged_sources(manifest_path, destination):
    manifest = json.loads(Path(manifest_path).read_text())
    roster = manifest['roster']
    sources = sorted({local(r['source']) for r in roster})
    paths = [p for source in sources for p in sorted((source / 'source').rglob('tasks-all.jsonl'))]
    bindings = frozen_sources(paths)
    selected = selected_rows(paths, {r['instance_id']: r for r in roster})
    for iid, body in selected.items():
        if (Path(destination) / 'tasks' / (iid + '.jsonl')).read_bytes() != body:
            raise ValueError('Staged task differs from qualified source: ' + iid)
    if frozen_sources(paths) != bindings:
        raise ValueError('Task source changed during audit')
    report = {'qualified_task_bytes_verified': len(selected), 'source_bindings': bindings, 'model_calls': 0}
    with (Path(destination) / 'task-source-bindings.json').open('x') as output:
        json.dump(report, output, indent=2)
    return report


def stage(manifest_path, destination):
    manifest_path, destination = Path(manifest_path).resolve(), Path(destination).resolve()
    manifest = json.loads(manifest_path.read_text())
    schedule(manifest)  # Metadata-only checks, including current reserved-task exclusions.
    roster = manifest['roster']
    if manifest['qualified_tasks'] != len(roster):
        raise ValueError('Qualified denominator changed')
    if destination.exists():
        raise FileExistsError('Preserve the existing staged pool')
    for relative, expected in manifest['exclusion_inputs'].items():
        if sha(local(relative)) != expected:
            raise ValueError('Exclusion input changed; reconcile before staging: ' + relative)
    admitted = {r['instance_id']: r for r in roster}
    sources = sorted({local(r['source']) for r in roster})
    source_files = [p for source in sources for p in sorted((source / 'source').rglob('tasks-all.jsonl'))]
    frozen_sources(source_files)
    tasks = selected_rows(source_files, admitted)
    for row in roster:
        if sha(local(row['snapshot_path'])) != row['snapshot_sha256']:
            raise ValueError('Qualified snapshot changed: ' + row['instance_id'])
        for path, expected in row['control_evidence'].items():
            if sha(local(path)) != expected:
                raise ValueError('Qualified control evidence changed: ' + row['instance_id'])
    used = sorted({row['environment_recipe'] for row in roster})
    locks = {}
    for name in used:
        recipe = manifest['environment_recipes'][name]
        body = recipe['requirements_lock'].encode()
        if hashlib.sha256(body).hexdigest() != recipe['lock_sha256']:
            raise ValueError('Qualified environment lock changed: ' + name)
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Environment recipe path escapes staging')
        locks[name] = body

    destination.mkdir(parents=True, exist_ok=False)
    (destination / 'tasks').mkdir()
    (destination / 'snapshots').mkdir()
    portable = []
    for row in roster:
        iid = row['instance_id']
        task_path = destination / 'tasks' / (iid + '.jsonl')
        task_path.write_bytes(tasks[iid])
        snapshot = destination / 'snapshots' / (iid + '.tgz')
        shutil.copy2(local(row['snapshot_path']), snapshot)
        if sha(snapshot) != row['snapshot_sha256']:
            raise ValueError('Snapshot changed during staging: ' + iid)
        portable.append({**row, 'tasks_path': task_path.relative_to(destination).as_posix(),
                         'tasks_sha256': sha(task_path), 'snapshot_path': snapshot.relative_to(destination).as_posix()})
    environments = {}
    for name, body in locks.items():
        path = destination / 'environments' / name / 'requirements.lock'
        path.parent.mkdir(parents=True)
        path.write_bytes(body)
        environments[name] = {'python': manifest['environment_recipes'][name]['python'],
                             'requirements_lock': path.relative_to(destination).as_posix(), 'sha256': sha(path)}
    # Copy only reservation metadata, never validation examples or their contents.
    metadata = [ROOT / 'eval/heldout/training-exclusions.json', ROOT / 'eval/heldout-v2/training-exclusions.json',
                ROOT / 'experiments/process-v1/policy.json', ROOT / 'official/competition/experiment-split-v1.json']
    metadata += sorted((ROOT / 'eval/heldout-v2/source').glob('expansion-*/training-exclusions.json'))
    metadata += sorted((ROOT / 'eval/heldout-v2/source').glob('repository-alias-exclusions-*.json'))
    for source in metadata:
        target = destination / 'workspace-metadata' / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    report = {'state': 'CPU_STAGED_REMOTE_CONTROLS_REQUIRED', 'learner': None,
              'source_manifest': str(manifest_path), 'source_manifest_sha256': sha(manifest_path),
              'roster': portable, 'qualified_tasks': len(portable),
              'repositories': sorted({r['repo'] for r in portable}), 'environments': environments,
              'source_files': {str(p.relative_to(ROOT)): sha(p) for p in source_files},
              'exclusion_inputs': manifest['exclusion_inputs'],
              'attempts_per_task': manifest['attempts_per_task'], 'max_kept_per_task': manifest['max_kept_per_task'],
              'thought_loss': True, 'model_calls': 0, 'uploaded': False,
              'snapshot_bytes': sum((destination / r['snapshot_path']).stat().st_size for r in portable)}
    (destination / 'manifest.json').write_text(json.dumps(report, indent=2))
    audit_staged_sources(manifest_path, destination)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = stage(args.manifest, args.out)
    print(json.dumps({key: result[key] for key in ('state', 'qualified_tasks', 'snapshot_bytes', 'model_calls', 'uploaded')}))
    print('Same guests, portable luggage; the learner has not been invited yet.')
