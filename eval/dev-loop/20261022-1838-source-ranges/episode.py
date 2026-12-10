"""Run the official agent and verifier once, with retries disabled equally in both arms."""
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
from cpu_guard import install

install()

os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1')

async def run(spec):
    # This prototype is CPU-only: reject any non-loopback provider endpoint.
    from urllib.parse import urlparse
    endpoint = urlparse(spec['base_url'])
    assert endpoint.scheme == 'http' and endpoint.hostname == '127.0.0.1'
    assert spec.get('cpu_scripted_only') is True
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
    if spec.get('preserve_source'):
        from bounded_source import instrument_app_constructor
        agent_runner.App = instrument_app_constructor(agent_runner.App, out/'source-audit.jsonl')
    logging.basicConfig(filename=out/'private-runtime.log',level=logging.WARNING)
    result = {'task':spec['task']['instance_id'],'arm':spec['arm'],'state':'INCOMPLETE','attempt':1}
    result['packages'] = {k:md.version(k) for k in ['swegemma','adk-submission','adk-eval-core','google-adk','litellm']}
    registry = ModelRegistry()
    alias = 'gemma-4-31b-it-qat-w4a16-ct'
    registry.register(alias,LiteLlm(model='openai/'+alias,api_base=spec['base_url'],api_key='local',num_retries=0,timeout=240))
    task = Task(**{k:v for k,v in spec['task'].items() if k in {f.name for f in dataclasses.fields(Task)}})
    cfg = EvalConfig(tasks_path=Path(spec['tasks_path']),snapshots_dir=Path(spec['snapshot']).parent,
        results_dir=out, submission_dir=Path(spec['bundle']), models=registry, sandbox='subprocess',
        timeout_seconds=240, max_tool_calls=28, max_turns=40,max_time_minutes=8,
        display_mode='quiet', graph_dir=str(out/'no-graphs'), embeddings_dir=str(out/'no-embeddings'),
        events_compaction_config=(EventsCompactionConfig(compaction_interval=15,overlap_size=2,token_threshold=14336,event_retention_size=5) if spec['arm'] == 'compacted' else None),
        context_cache_config=ContextCacheConfig(min_tokens=2048,ttl_seconds=1800,cache_intervals=10))
    manager = SubprocessManager(base_dir=Path(spec['sandbox_root'])/'agent',timeout_seconds=240)
    grader = SubprocessManager(base_dir=Path(spec['sandbox_root'])/'grader',timeout_seconds=240)
    start = time.perf_counter()
    try:
        patch,error,trace = await agent_runner.run_agent_sandbox(manager,cfg,task,Path(spec['snapshot']))
        result['agent_seconds'] = time.perf_counter()-start
        result['agent_error'] = error
        trace.save(out/'trace.json')
        (out/'agent.patch').write_text(patch,encoding='utf-8',newline='')
        result['patch_sha256'] = hashlib.sha256(patch.encode()).hexdigest()
        result['patch_nonempty'] = bool(patch)
        verdict = await verify_task(grader,cfg,task,Path(spec['snapshot']),agent_patch=patch,start_time=time.perf_counter())
        result['verdict'] = {'resolved':verdict.resolved, 'test_exit_code':verdict.test_exit_code,'has_error':bool(verdict.error),
            'summary_counts':re.findall(r'\b\d+ (?:passed|failed|errors?|skipped|deselected|xfailed|xpassed)\b',verdict.test_output)[-12:],
            'collection_error':bool(re.search(r'ERROR collecting|errors? during collection|no tests ran',verdict.test_output,re.I)),
            'test_output_sha256':hashlib.sha256(verdict.test_output.encode()).hexdigest()}
        result['state'] = 'VERIFIER_ERROR' if verdict.error or verdict.test_exit_code not in (0,1) or result['verdict']['collection_error'] else ('PASS' if verdict.resolved else 'FAIL')
        if error and error.startswith('Sandbox execution error:'):
            result['state'] = 'AGENT_INFRASTRUCTURE_ERROR'
    except Exception as exc:
        result.update(state='INFRASTRUCTURE_ERROR',error_type=type(exc).__name__,error=str(exc)[:500])
        logging.exception('Even the butler keeps the broken receipts.')
    finally:
        manager.cleanup_all(); grader.cleanup_all()
        result['seconds'] = time.perf_counter()-start
        (out/'result.json').write_text(json.dumps(result,indent=2))
        print(json.dumps({k:result[k] for k in ['task','arm','state','seconds']}),flush=True)

if __name__ == '__main__':
    asyncio.run(run(json.loads(Path(sys.argv[1]).read_text())))
