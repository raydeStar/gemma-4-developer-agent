"""Convert Codex's staged 202-task LoRA pool into the bench's held-out layout. CPU only; uploads nothing.

    python eval/lora-rft-20261016/build_pool_dataset.py [--out eval/lora-rft-20261016/pool]

Input: eval/dev-loop/20261014-morning/lora-inputs/ (verified first with dev/lora/onpolicy_environments.inspect_pool,
which re-hashes every task file, snapshot, lock and metadata file and re-applies the held-out exclusions).

Output (what dev/kaggle-bench/dataset/bench_heldout.py reads with task_source='heldout'):
    tasks.jsonl                      202 rows, byte-identical to the staged per-task rows
    snapshots/<iid>.tgz              hard links to the staged snapshots (copies if linking fails)
    env/<name>/requirements.lock     one per environment recipe; <name> is the task-id prefix for the
                                     majority recipe of that prefix, otherwise the recipe's own name
    env/task-environments.json       routes the minority-recipe tasks (and any prefix collision)
    task-metadata.json               per-task .dist-info files, base64 + sha256 (one file, so Kaggle
                                     never expands or paginates it); bench builds a per-task env from it
    workspace_sitecustomize.py       the held-out src-layout shim (eval/heldout/workspace_sitecustomize.py)
    pool-manifest.json               size + sha256 of every file, routing, counts, remote snapshot sources
"""
import argparse
import base64
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
INPUTS = ROOT / 'eval/dev-loop/20261014-morning/lora-inputs'
SHIM = ROOT / 'eval/heldout/workspace_sitecustomize.py'
EXPANDED = ROOT / 'eval/dev-loop/20261014-morning/lora-cpu-driver/expanded-members.json'
# Codex already published the staged inputs privately; Kaggle expanded inputs.tar to inputs/... and kept each
# snapshot .tgz intact (expanded-members.json records their hashes; one was downloaded back and matched).
SNAPSHOT_DATASET = 'raydestar/gemma-lora-cpu-20261014'
sys.path.insert(0, str(ROOT / 'dev/lora'))


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def safe_name(text):
    name = re.sub(r'[^A-Za-z0-9_.-]', '-', text)
    if not name or name in ('.', '..'):
        raise ValueError(f'Unsafe environment name: {text!r}')
    return name


def plan_environments(roster):
    """Map each task to an env directory name; one default env per id prefix, as bench_heldout expects."""
    groups = defaultdict(list)
    for row in roster:
        prefix = row['instance_id'].split('_')[0]
        groups[prefix, row['repo'], row['environment_recipe']].append(row['instance_id'])
    env_of, recipe_of = {}, {}
    for prefix in sorted({key[0] for key in groups}):
        keys = sorted((k for k in groups if k[0] == prefix), key=lambda k: (-len(groups[k]), k[2]))
        for rank, key in enumerate(keys):
            # The majority recipe keeps the prefix name; others (a second recipe, or another repository that
            # shares the prefix) get a distinct name and an explicit route.
            base = key[2].rsplit('/', 1)[-1]
            name = prefix if rank == 0 else safe_name(base if base.startswith(prefix + '-') else f'{prefix}-{base}')
            if name in recipe_of and recipe_of[name] != key[2]:
                name = safe_name(f'{prefix}-{key[1]}-{base}')
            if name in recipe_of and recipe_of[name] != key[2]:
                raise ValueError(f'Environment name collision: {name}')
            recipe_of[name] = key[2]
            for iid in groups[key]:
                env_of[iid] = name
    overrides = {iid: name for iid, name in sorted(env_of.items()) if name != iid.split('_')[0]}
    return env_of, recipe_of, overrides


def place(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)


def build(out, inputs=INPUTS, verify=True):
    from onpolicy_environments import inspect_pool, inside
    inputs, out = Path(inputs).resolve(), Path(out).resolve()
    if verify:
        manifest, metadata = inspect_pool(inputs)
    else:  # synthetic tests only
        manifest = json.loads((inputs / 'manifest.json').read_text())
        metadata = json.loads((inputs / 'base-metadata/manifest.json').read_text())
    from heldout_exclusions import is_heldout
    roster = manifest['roster']
    if any(is_heldout(r) for r in roster):
        raise ValueError('A reserved held-out task reached the training pool')
    if out.exists():
        raise FileExistsError(f'{out} exists; build into a fresh directory')
    out.mkdir(parents=True)
    env_of, recipe_of, overrides = plan_environments(roster)

    lines = []
    for row in roster:
        text = inside(inputs, row['tasks_path']).read_bytes()
        rows = [json.loads(line) for line in text.decode('utf-8').splitlines() if line.strip()]
        if len(rows) != 1 or rows[0]['instance_id'] != row['instance_id'] or rows[0]['repo'] != row['repo'] \
                or rows[0]['base_commit'] != row['base_commit']:
            raise ValueError('Staged task row does not match the roster: ' + row['instance_id'])
        lines.append(text.rstrip(b'\r\n') + b'\n')
    (out / 'tasks.jsonl').write_bytes(b''.join(lines))

    for row in roster:
        place(inside(inputs, row['snapshot_path']), out / 'snapshots' / f"{row['instance_id']}.tgz")
    for name, recipe in sorted(recipe_of.items()):
        source = inside(inputs, manifest['environments'][recipe]['requirements_lock'])
        (out / 'env' / name).mkdir(parents=True)
        shutil.copyfile(source, out / 'env' / name / 'requirements.lock')
    (out / 'env/task-environments.json').write_text(json.dumps(overrides, indent=2, sort_keys=True) + '\n')

    staged = {}
    for row in roster:
        iid = row['instance_id']
        staged[iid] = {}
        for name, expected in sorted(metadata['bindings'][iid]['files'].items()):
            blob = inside(inputs / 'base-metadata' / iid, name).read_bytes()
            if hashlib.sha256(blob).hexdigest() != expected:
                raise ValueError(f'Metadata changed: {iid}: {name}')
            staged[iid][name] = {'sha256': expected, 'base64': base64.b64encode(blob).decode('ascii')}
    (out / 'task-metadata.json').write_text(json.dumps(staged, sort_keys=True) + '\n')
    shutil.copyfile(SHIM, out / 'workspace_sitecustomize.py')

    expanded = json.loads(EXPANDED.read_text()) if EXPANDED.exists() else {}
    remote = {}
    for row in roster:
        path = 'inputs/' + row['snapshot_path']
        if expanded and expanded.get(path) != row['snapshot_sha256']:
            raise ValueError('Published snapshot hash differs from the roster: ' + row['instance_id'])
        remote[f"snapshots/{row['instance_id']}.tgz"] = {'dataset': SNAPSHOT_DATASET, 'path': path}
    files = {p.relative_to(out).as_posix(): {'size': p.stat().st_size, 'sha256': sha(p)}
             for p in sorted(out.rglob('*')) if p.is_file()}
    for row in roster:
        if files[f"snapshots/{row['instance_id']}.tgz"]['sha256'] != row['snapshot_sha256']:
            raise ValueError('Snapshot changed while linking: ' + row['instance_id'])
    by_repo = Counter(r['repo'] for r in roster)
    pool = {'state': 'POOL_BUILT_REMOTE_CONTROLS_REQUIRED', 'tasks': len(roster),
            'task_ids': [r['instance_id'] for r in roster],
            'source_manifest_sha256': sha(inputs / 'manifest.json'),
            'counts_by_repo': dict(sorted(by_repo.items())),
            'environments': {n: {'recipe': r, 'tasks': sum(v == n for v in env_of.values())}
                             for n, r in sorted(recipe_of.items())},
            'task_environment_overrides': overrides, 'remote_snapshots': remote,
            'files': files, 'snapshot_bytes': sum(v['size'] for k, v in files.items() if k.startswith('snapshots/')),
            'model_calls': 0, 'uploaded': False}
    (out / 'pool-manifest.json').write_text(json.dumps(pool, indent=2) + '\n')
    return pool


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=HERE / 'pool')
    parser.add_argument('--inputs', type=Path, default=INPUTS)
    args = parser.parse_args()
    result = build(args.out, args.inputs)
    print(json.dumps({'tasks': result['tasks'], 'repos': len(result['counts_by_repo']),
                      'environments': len(result['environments']), 'overrides': result['task_environment_overrides'],
                      'files': len(result['files']), 'snapshot_bytes': result['snapshot_bytes']}))
    print('Pool built; nothing uploaded. The examiners still sit.')
