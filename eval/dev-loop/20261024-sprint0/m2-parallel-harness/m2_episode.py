"""One M2 episode through the official runner (swegemma 0.2.11 / ADK 1.36.1), retries off, scorer compaction.

Derived from eval/dev-loop/20261022-1417-activation-screen/episode.py. Changes: budgets come from the bundle's own
eval_config.yaml (as scripts/inference.py does), and after the agent returns we record asyncio tasks still alive
(leaked ParallelAgent branches) before and after a 20 s grace period.
"""
import asyncio
import dataclasses
import hashlib
import importlib.metadata as md
import json
import logging
import os
from pathlib import Path
import re
import sys
import time

import yaml

os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')


def live_tasks():
    me = asyncio.current_task()
    return sorted(repr(t.get_coro())[:160] for t in asyncio.all_tasks() if t is not me and not t.done())


async def run(spec):
    from adk_submission import ModelRegistry
    from adk_submission.resolvers.generation import install_litellm_reasoning_patch
    from google.adk.models.lite_llm import LiteLlm
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig
    from swegemma.config import EvalConfig
    from swegemma.models import Task
    from swegemma.sandbox.subprocess import SubprocessManager
    from swegemma.harness import agent_runner
    from swegemma.harness.verification import verify_task
    from adk_eval_core.plugins import ModelRetryPlugin
    import litellm
    litellm.num_retries = 0
    agent_runner.ModelRetryPlugin = lambda: ModelRetryPlugin(max_retries=0)
    install_litellm_reasoning_patch()
    out = Path(spec['out']); out.mkdir(parents=True, exist_ok=False)
    logging.basicConfig(filename=out / 'private-runtime.log', level=logging.WARNING)
    budget = yaml.safe_load((Path(spec['bundle']) / 'eval_config.yaml').read_text())['evaluation']
    result = {'task': spec['task']['instance_id'], 'scenario': spec['scenario'], 'state': 'INCOMPLETE',
              'budget': budget, 'packages': {k: md.version(k) for k in
                                             ['swegemma', 'adk-submission', 'adk-eval-core', 'google-adk', 'litellm']}}
    registry = ModelRegistry()
    alias = 'gemma-4-31b-it-qat-w4a16-ct'
    registry.register(alias, LiteLlm(model='openai/' + alias, api_base=spec['base_url'], api_key='local',
                                     num_retries=0, timeout=240))
    task = Task(**{k: v for k, v in spec['task'].items() if k in {f.name for f in dataclasses.fields(Task)}})
    cfg = EvalConfig(tasks_path=Path(spec['tasks_path']), snapshots_dir=Path(spec['snapshot']).parent,
        results_dir=out, submission_dir=Path(spec['bundle']), models=registry, sandbox='subprocess',
        timeout_seconds=budget['timeout_seconds'], max_tool_calls=budget['max_tool_calls'],
        max_turns=budget['max_turns'], max_time_minutes=budget['max_time_minutes'],
        display_mode='quiet', graph_dir=str(out / 'no-graphs'), embeddings_dir=str(out / 'no-embeddings'),
        events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=2, token_threshold=14336,
                                                        event_retention_size=5),
        context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10))
    manager = SubprocessManager(base_dir=Path(spec['sandbox_root']) / 'agent', timeout_seconds=240)
    grader = SubprocessManager(base_dir=Path(spec['sandbox_root']) / 'grader', timeout_seconds=240)
    start = time.perf_counter()
    try:
        result['agent_start_epoch'] = time.time()
        patch, error, trace = await agent_runner.run_agent_sandbox(manager, cfg, task, Path(spec['snapshot']))
        result['agent_end_epoch'] = time.time()
        result['agent_seconds'] = time.perf_counter() - start
        result['agent_error'] = error
        result['live_tasks_at_return'] = live_tasks()
        await asyncio.sleep(20)
        result['live_tasks_after_20s'] = live_tasks()
        try:
            trace.save(out / 'trace.json')
            result['trace_saved'] = True
        except Exception as exc:
            result['trace_saved'] = f'{type(exc).__name__}: {exc}'[:300]
        (out / 'agent.patch').write_text(patch, encoding='utf-8', newline='')
        result['patch_sha256'] = hashlib.sha256(patch.encode()).hexdigest()
        result['patch_nonempty'] = bool(patch)
        result['patch_files'] = re.findall(r'^diff --git a/(\S+)', patch, re.M)
        verdict = await verify_task(grader, cfg, task, Path(spec['snapshot']), agent_patch=patch,
                                    start_time=time.perf_counter())
        result['verdict'] = {'resolved': verdict.resolved, 'test_exit_code': verdict.test_exit_code,
                             'has_error': bool(verdict.error),
                             'summary_counts': re.findall(r'\b\d+ (?:passed|failed|errors?|skipped|deselected)\b',
                                                          verdict.test_output)[-12:]}
        result['state'] = 'PASS' if verdict.resolved else 'FAIL'
    except Exception as exc:
        result.update(state='INFRASTRUCTURE_ERROR', error_type=type(exc).__name__, error=str(exc)[:800])
        logging.exception('M2 episode failed')
    finally:
        manager.cleanup_all(); grader.cleanup_all()
        result['seconds'] = time.perf_counter() - start
        (out / 'result.json').write_text(json.dumps(result, indent=2))
        print(json.dumps({k: result.get(k) for k in ['task', 'scenario', 'state', 'agent_error', 'seconds']}),
              flush=True)


if __name__ == '__main__':
    asyncio.run(run(json.loads(Path(sys.argv[1]).read_text())))
