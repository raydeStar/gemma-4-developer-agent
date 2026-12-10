"""Owner-requested CPU patch controls. Never emit reference or test patch contents."""
import asyncio
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

os.environ.update(CUDA_VISIBLE_DEVICES='', OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true',
                  OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/'dev/loop'))
from runtime_identity import capture


def selected_task(iid):
    from swegemma.models import Task
    policy = json.loads((ROOT/'experiments/process-v1/policy.json').read_text())
    split = json.loads((ROOT/'official/competition/experiment-split-v1.json').read_text())
    blocked = set(policy['excluded_task_ids']) | {r['instance_id'] for k in ['confirmation','singleton_sentinel']
                                               for r in split['splits'][k]}
    plan = json.loads((HERE/'control-plan.json').read_text())
    assert iid in plan['task_ids'] and iid not in blocked
    fields = {f.name for f in dataclasses.fields(Task)}
    with (ROOT/'official/competition/tasks.jsonl').open() as f:
        for line in f:
            # Inspect only the id of other records; protected task payloads stay opaque.
            match = re.search(r'"instance_id"\s*:\s*"([^"]+)"', line)
            if match and match[1] == iid:
                data = json.loads(line)
                return Task(**{k:v for k,v in data.items() if k in fields})
    raise KeyError(iid)


async def grade(iid, arm, output):
    from adk_submission import ModelRegistry
    from swegemma.config import EvalConfig
    from swegemma.sandbox.docker import ContainerConfig, ContainerManager
    from swegemma.harness.verification import verify_task
    output.mkdir(parents=True, exist_ok=False)
    task = selected_task(iid)
    # The existing FastAPI/Rich runner uses this CPU-only image. Both hosts get identical sandboxes.
    manager = ContainerManager(ContainerConfig(image='swebench-sandbox:compat-v1', network_mode='none',
                                               timeout_seconds=280, cpu_quota=100000))
    taskdir = ROOT/('official/local-compat-bundle' if iid.startswith('fastapi_') else 'official/competition')
    config = EvalConfig(tasks_path=taskdir/'tasks.jsonl', snapshots_dir=ROOT/'official/competition/snapshots',
                        results_dir=output, submission_dir=output, models=ModelRegistry(),
                        sandbox='docker', image='swebench-sandbox:compat-v1', timeout_seconds=280)
    start = time.perf_counter()
    result = await verify_task(manager, config, task, config.snapshots_dir/f'{iid}.tgz',
                               agent_patch=task.patch if arm=='gold' else '', start_time=start)
    data = result.model_dump()
    data.pop('agent_patch', None)
    data.update(arm=arm, wall_seconds=time.perf_counter()-start, runtime=capture(),
                verifier_sha256=hashlib.sha256(Path(sys.modules[verify_task.__module__].__file__).read_bytes()).hexdigest())
    (output/'result.json').write_text(json.dumps(data, indent=2, default=str)+'\n')
    print(json.dumps({k:data.get(k) for k in ['instance_id','arm','resolved','test_exit_code','error','wall_seconds']}), flush=True)


if __name__ == '__main__':
    iid, arm, dest = sys.argv[1:]
    assert arm in ('gold','empty')
    group = 'fastapi' if iid.startswith('fastapi_') else 'standard'
    cache = Path('/tmp/gemma4-harness-controls-isolated-20261011')/Path(sys.prefix).name/group
    cache.mkdir(parents=True, exist_ok=True)
    os.environ['TMPDIR'] = str(cache)
    asyncio.run(grade(iid, arm, Path(dest)))
