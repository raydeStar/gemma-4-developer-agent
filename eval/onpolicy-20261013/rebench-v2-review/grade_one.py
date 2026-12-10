"""A supplied-patch call to the unmodified swegemma verifier, never an agent run."""
from __future__ import annotations
import asyncio
import hashlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import sys
import time
import xml.etree.ElementTree as ET
from catalog import task_file

os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true',
                  CUDA_VISIBLE_DEVICES='', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
                  MPLBACKEND='Agg')
HERE = Path(__file__).resolve().parent


async def main():
    from adk_submission import ModelRegistry
    from swegemma.config import EvalConfig
    from swegemma.models import load_tasks
    from swegemma.sandbox.subprocess import SubprocessManager
    from swegemma.harness.verification import verify_task
    iid, arm, output = sys.argv[1:]
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    tasks_path = task_file(iid)
    task = next(t for t in load_tasks(tasks_path) if t.instance_id == iid)
    assert md.version('swegemma') == '0.2.11'
    assert sys.version_info[:2] == (3, 12)
    manager = SubprocessManager(base_dir=Path('/home/raydestar/gemma4-onpolicy-rebenchv2-20261013/sandboxes'), timeout_seconds=280)
    # Observe the exact manager instance: subclassing changes harness setup behavior.
    original_exec = manager.exec
    commands = []
    def observed_exec(sandbox_id, command, *, timeout=None):
        start = time.perf_counter()
        result = original_exec(sandbox_id, command, timeout=timeout)
        row = dict(command=command, exit_code=result.exit_code,
                   duration_seconds=round(time.perf_counter()-start,4))
        if ' -m pytest ' in command:
            row['stdout'] = result.stdout
            row['stderr'] = result.stderr
            ws = manager._sandboxes[sandbox_id]['workspace']
            row['workspace'] = str(ws)
            xmls = list(manager._sandboxes[sandbox_id]['tmp'].glob('_swegemma_junit_*.xml'))
            if xmls:
                xml = xmls[0].read_text()
                (output / 'junit.xml').write_text(xml)
                root = ET.fromstring(xml)
                cases = root.findall('.//testcase')
                row['tests'] = len(cases)
                row['failures'] = sum(c.find('failure') is not None for c in cases)
                row['errors'] = sum(c.find('error') is not None for c in cases)
                row['skipped'] = sum(c.find('skipped') is not None for c in cases)
        commands.append(row)
        return result
    manager.exec = observed_exec
    config = EvalConfig(tasks_path=tasks_path, snapshots_dir=HERE/'snapshots',
                        results_dir=output, submission_dir=output, models=ModelRegistry(),
                        sandbox='subprocess', timeout_seconds=280, wheels_dir=None)
    start = time.perf_counter()
    result = await verify_task(manager, config, task, HERE/'snapshots'/f'{iid}.tgz',
                               agent_patch=task.patch if arm=='gold' else '', start_time=start)
    data = result.model_dump()
    data.pop('agent_patch', None)
    data.update(arm=arm, wall_seconds=round(time.perf_counter()-start,4), targeted_test_files=task.test_files,
                runtime={k:md.version(k) for k in ['swegemma','adk-submission','google-adk','litellm','pytest']},
                python=sys.version, network_namespace=os.readlink('/proc/self/ns/net'),
                harness_source_sha256=hashlib.sha256(Path(sys.modules[verify_task.__module__].__file__).read_bytes()).hexdigest(),
                commands=commands)
    (output/'result.json').write_text(json.dumps(data,indent=2,default=str)+'\n')
    print(json.dumps({k:data.get(k) for k in ['task_id','resolved','test_exit_code','wall_seconds','error_message']}),flush=True)


if __name__ == '__main__':
    asyncio.run(main())
