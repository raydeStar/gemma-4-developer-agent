"""Verify the frozen Rich recovery's saved patch on CPU, without an agent run."""
import argparse
import asyncio
import ast
import dataclasses
from datetime import datetime, timezone
import hashlib
import importlib.metadata as md
import json
import logging
import os
from pathlib import Path
import re
import sys
import tarfile
import time

from heldout_exclusions import is_heldout
from prepare_recovery_pilot import header
from source_intake import competition_exclusions

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'eval/lora/recovery-review-20261012/own-base-recovery-review/replay-rich3454'
TASK = 'rich_3454'
IMAGE = 'sha256:b0d4e08e372757ee1d90749392d5baceea373dcb1282a90c3da9d05451a3ed8d'
TRACE = ROOT / 'eval/colab-bench/lora-v9-20261012/results/bf-tools36/traces/trace_rich_3454.json'
SUMMARY = ROOT / 'eval/colab-bench/lora-v9-20261012/summary.json'
SNAPSHOT = ROOT / 'official/competition/snapshots/rich_3454.tgz'
TASKS = ROOT / 'official/competition/tasks.jsonl'
REVIEW = OUT.parent / 'review-r2.json'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def dump_new(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def eligibility():
    assert TASK not in competition_exclusions()
    assert not is_heldout({'task': TASK, 'repo': 'Textualize/rich'})
    with (ROOT / 'eval/lora/sft_v8b_val.jsonl').open('rb') as stream:
        assert TASK not in {header(line)['task'] for line in stream if line.strip()}
    row = next(r for r in json.loads(REVIEW.read_text())['rows'] if r['task'] == TASK)
    assert row['state'] == 'WITHIN_CAP_REVIEW_CANDIDATE'
    assert sha(TRACE) == row['trace_sha256']


def selected_task_data():
    eligibility()
    with TASKS.open('rb') as stream:
        for line in stream:
            match = re.search(rb'"instance_id"\s*:\s*"([^"\\]+)"', line)
            if match and match[1].decode() == TASK:
                data = json.loads(line)
                # The verifier consumes the test specification opaquely; the gold patch is unused.
                data['patch'] = ''
                return data, hashlib.sha256(line).hexdigest()
    raise KeyError(TASK)


def input_paths():
    paths = [Path(__file__), TRACE, SUMMARY, SNAPSHOT, TASKS, REVIEW,
             ROOT/'dev/lora/source_intake.py', ROOT/'dev/lora/heldout_exclusions.py',
             ROOT/'experiments/process-v1/policy.json',
             ROOT/'official/competition/experiment-split-v1.json',
             ROOT/'eval/heldout/training-exclusions.json',
             ROOT/'eval/heldout-v2/training-exclusions.json',
             ROOT/'eval/lora/sft_v8b_val.jsonl']
    paths += sorted((ROOT/'eval/heldout-v2/source').glob('expansion-*/training-exclusions.json'))
    paths += sorted((ROOT/'eval/heldout-v2/source').glob('repository-alias-exclusions-*.json'))
    paths += sorted((ROOT/'official/competition/wheels').glob('*.whl'))
    setup = ROOT/'official/competition/sandbox/setup.py'
    if setup.exists():
        paths.append(setup)
    return paths


def prepare():
    import docker
    from swegemma.harness import verification
    eligibility()
    assert not OUT.exists(), 'Keep the original attempt; no automatic repeat.'
    client = docker.from_env()
    try:
        assert client.images.get(IMAGE).id == IMAGE
    finally:
        client.close()
    task, task_hash = selected_task_data()
    trace = json.loads(TRACE.read_text())
    target = trace['steps'][10]['tool_calls'][0]
    args = target['arguments']
    assert target['function_name'] == 'edit_file' and args['filepath'] == 'rich/highlighter.py'
    with tarfile.open(SNAPSHOT) as archive:
        source = archive.extractfile('./rich/highlighter.py').read()
    original = source.decode('utf-8')
    assert original.count(args['old_string']) == 1
    corrected = original.replace(args['old_string'], args['new_string'], 1).encode('utf-8')
    ast.parse(source)
    ast.parse(corrected)
    run = next(r for r in json.loads(SUMMARY.read_text())['runs']
               if r['task'] == TASK and r['bundle'] == 'bf-tools36')
    patch = run['patch']
    blobs = re.search(r'^index ([0-9a-f]+)\.\.([0-9a-f]+)', patch, re.M).groups()
    blob = lambda b: hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
    assert blob(source).startswith(blobs[0]) and blob(corrected).startswith(blobs[1])
    assert patch.count('diff --git ') == 1 and patch.startswith('diff --git a/rich/highlighter.py b/rich/highlighter.py\n')
    OUT.mkdir()
    (OUT/'agent.patch').write_text(patch, encoding='utf-8', newline='')
    plan = {
        'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'FROZEN_CPU_REVERIFICATION',
        'task': TASK, 'base_commit': task['base_commit'], 'task_row_sha256': task_hash,
        'arms_in_order': ['empty', 'saved_agent_patch'], 'attempts_per_arm': 1,
        'timeout_seconds_per_command': 300, 'cpu_quota': 100000, 'network_mode': 'none',
        'image_id': IMAGE, 'model_calls': 0, 'gpu': False, 'training_admission': False,
        'inputs': {str(p.relative_to(ROOT)): sha(p) for p in input_paths()},
        'agent_patch_sha256': sha(OUT/'agent.patch'),
        'verifier_sha256': sha(verification.__file__),
        'runtime': {k: md.version(k) for k in ['swegemma','adk-submission','google-adk','litellm']},
        'static_grounding': {
            'snapshot_source_sha256': hashlib.sha256(source).hexdigest(),
            'corrected_source_sha256': hashlib.sha256(corrected).hexdigest(),
            'baseline_git_blob': blob(source), 'corrected_git_blob': blob(corrected),
            'old_string_occurrences': 1, 'source_and_corrected_ast_parse': True,
            'saved_patch_blob_prefixes_match': True,
            'earlier_state_changes': 'Trace writes and executes test_url_at.py; full filesystem boundary was not archived.',
        },
        'limits': ['Local Docker is an independent verifier, not Colab environment equivalence.',
                   'Parsed ATIF calls are not raw model output; no full boundary replay is claimed.',
                   'A final repair pass cannot establish training benefit or promotion eligibility.'],
    }
    dump_new(OUT/'plan.json', plan)
    print(json.dumps({'state': plan['state'], 'task': TASK, 'static_grounding': plan['static_grounding']}), flush=True)


async def run():
    os.environ.update(CUDA_VISIBLE_DEVICES='', OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true',
                      OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    import docker
    from adk_submission import ModelRegistry
    from swegemma.config import EvalConfig
    from swegemma.models import Task
    from swegemma.sandbox.docker import ContainerConfig, ContainerManager
    from swegemma.harness.verification import verify_task
    plan = json.loads((OUT/'plan.json').read_text())
    for relative, expected in plan['inputs'].items():
        assert sha(ROOT/relative) == expected, relative
    assert sha(OUT/'agent.patch') == plan['agent_patch_sha256']
    assert sha(sys.modules[verify_task.__module__].__file__) == plan['verifier_sha256']
    assert {k: md.version(k) for k in plan['runtime']} == plan['runtime']
    data, task_hash = selected_task_data()
    assert task_hash == plan['task_row_sha256']
    task = Task(**{k:v for k,v in data.items() if k in {f.name for f in dataclasses.fields(Task)}})
    client = docker.from_env()
    try:
        assert client.images.get(IMAGE).id == IMAGE
        before = {c.id for c in client.containers.list(all=True)}
    finally:
        client.close()
    dump_new(OUT/'execution-start.json', {'at_utc': datetime.now(timezone.utc).isoformat(),
             'plan_sha256': sha(OUT/'plan.json'), 'containers_before': sorted(before)})
    cache = Path('/tmp/gemma-own-rich3454-replay-20261012')
    cache.mkdir(exist_ok=False)
    os.environ['TMPDIR'] = str(cache)
    logging.basicConfig(filename=OUT/'verification.log', level=logging.WARNING)
    rows = []
    for arm in plan['arms_in_order']:
        dest = OUT/arm
        dest.mkdir(exist_ok=False)
        manager = ContainerManager(ContainerConfig(image=IMAGE, network_mode='none', timeout_seconds=300, cpu_quota=100000))
        config = EvalConfig(tasks_path=TASKS, snapshots_dir=SNAPSHOT.parent, results_dir=dest,
                            submission_dir=dest, models=ModelRegistry(), sandbox='docker',
                            image=IMAGE, timeout_seconds=300)
        start = time.perf_counter()
        try:
            result = await verify_task(manager, config, task, SNAPSHOT,
                agent_patch='' if arm == 'empty' else (OUT/'agent.patch').read_text(), start_time=start)
            counts = re.findall(r'\b\d+ (?:passed|failed|errors?|skipped|deselected|xfailed|xpassed)\b', result.test_output)
            row = {'arm': arm, 'resolved': result.resolved, 'test_exit_code': result.test_exit_code,
                   'error': result.error, 'test_count_mentions': counts,
                   'collection_failure': bool(re.search(r'ERROR collecting|errors during collection', result.test_output)),
                   'test_output_sha256': hashlib.sha256(result.test_output.encode()).hexdigest()}
        except Exception as exc:
            row = {'arm': arm, 'state': 'INFRA_ERROR', 'exception_type': type(exc).__name__}
            logging.exception('CPU replay failed; the ledger keeps its bruises.')
        row['wall_seconds'] = round(time.perf_counter()-start, 3)
        dump_new(dest/'result.json', row)
        rows.append(row)
        print(json.dumps(row), flush=True)
    client = docker.from_env()
    try:
        remaining = sorted({c.id for c in client.containers.list(all=True)}-before)
    finally:
        client.close()
    expected = (rows[0].get('resolved') is False and rows[0].get('test_exit_code') == 1
                and not rows[0].get('collection_failure') and not rows[0].get('error')
                and any(re.fullmatch(r'[1-9]\d* failed', s) for s in rows[0].get('test_count_mentions', []))
                and rows[1].get('resolved') is True and rows[1].get('test_exit_code') == 0
                and not rows[1].get('error') and not remaining)
    dump_new(OUT/'receipt.json', {'at_utc': datetime.now(timezone.utc).isoformat(),
             'state': 'INDEPENDENT_FINAL_REPAIR_VERIFIED' if expected else 'NOT_VERIFIED',
             'rows': rows, 'new_containers_remaining': remaining, 'model_calls': 0,
             'training_admission': False, 'full_action_boundary_replay': False,
             'plan_sha256': sha(OUT/'plan.json')})
    print('CPU replay complete; a verified patch is useful evidence, not a coronation.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['prepare', 'run'])
    args = parser.parse_args()
    prepare() if args.mode == 'prepare' else asyncio.run(run())
