"""One admitted collection attempt against an existing local engine.

Called by onpolicy_campaign with a prepared request after remote admission. It
cannot start a model server, allocate a GPU, retry an episode or admit training.
"""
import asyncio
import hashlib
import inspect
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit


def file_sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def validate_inputs(request):
    """Check metadata and file identity before decoding any admitted task content."""
    context, route, task = request['context'], request['route'], request['task']
    identity = request['identity']
    root, destination = Path(request['evidence_root']).resolve(), Path(request['destination']).resolve()
    if destination == root or not destination.is_relative_to(root):
        raise ValueError('Attempt destination escapes campaign')
    endpoint = urlsplit(context['endpoint'])
    if (endpoint.scheme != 'http' or endpoint.hostname not in ('127.0.0.1', 'localhost', '::1')
            or endpoint.path != '/v1/chat/completions' or endpoint.username or endpoint.password
            or endpoint.query or endpoint.fragment):
        raise ValueError('Collection must use the existing local model endpoint')
    if task['status'] != 'kept' or type(request['attempt']) is not int or request['attempt'] < 1:
        raise ValueError('Unadmitted attempt')
    from heldout_exclusions import is_heldout
    if is_heldout(task):
        raise ValueError('Reserved material is not collection input')
    if Path(sys.prefix).resolve() != Path(route['environment_root']).resolve():
        raise ValueError('Worker interpreter differs from qualified environment')
    for path, expected in ((route['tasks_path'], route['tasks_sha256']),
                           (route['snapshot_path'], task['snapshot_sha256']),
                           (context['bundle_archive'], identity['bundle_sha256']),
                           (context['tools_file'], identity['tools_sha256']),
                           (context['runtime_identity_file'], identity['runtime_sha256'])):
        if file_sha(path) != expected:
            raise ValueError('Prepared collection input changed: ' + str(path))
    snapshot = Path(route['snapshot_path']).resolve()
    if (snapshot.parent != Path(route['snapshots_dir']).resolve()
            or snapshot.name not in (task['instance_id'] + '.tgz', task['instance_id'] + '.tar.gz')):
        raise ValueError('Snapshot route differs from official task lookup')
    binding = json.loads(Path(context['binding_file']).read_text())
    if (binding['bundle_archive_sha256'] != identity['bundle_sha256']
            or binding['served_model_id'] != identity['model']):
        raise ValueError('Compiled binding differs from campaign')
    bundle = Path(context['bundle_directory']).resolve()
    for name, expected in binding['members'].items():
        path = (bundle / name).resolve()
        if not path.is_relative_to(bundle) or file_sha(path) != expected:
            raise ValueError('Compiled bundle changed')
    return root, destination, binding


async def run_one(request):
    root, destination, binding = validate_inputs(request)
    os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')
    import httpx
    import yaml
    from adk_submission import ModelRegistry, compile_submission
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig
    from google.adk.models.lite_llm import LiteLlm
    from swegemma.config import EvalConfig, build_submission_limits
    from swegemma.evaluate import Evaluator
    from swegemma.models import load_tasks
    from swegemma.tools import create_tools
    from onpolicy_binding import checker
    from onpolicy_episode import collect_task, save_attempt
    from onpolicy_provider import OnPolicyProvider

    context, route, identity = request['context'], request['route'], request['identity']
    actual_sources = {inspect.getmodule(item).__name__: file_sha(inspect.getsourcefile(item))
                      for item in (ModelRegistry, compile_submission, LiteLlm, create_tools, build_submission_limits)}
    if actual_sources != binding['compiler_source_hashes']:
        raise ValueError('Remote compiler differs from the frozen compiler')
    tasks = load_tasks(Path(route['tasks_path']))
    if len(tasks) != 1:
        raise ValueError('Each worker receives exactly one admitted task')
    task = tasks[0]
    if any(getattr(task, key) != request['task'][key] for key in ('instance_id', 'repo', 'base_commit')):
        raise ValueError('Task content differs from admitted metadata')
    base_url = context['endpoint'].rsplit('/', 1)[0].removesuffix('/chat')
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=10) as client:
        response = await client.get(base_url + '/models')
        response.raise_for_status()
        if identity['model'] not in {m['id'] for m in response.json()['data']}:
            raise ValueError('Expected model is not served by the existing engine')
    models = ModelRegistry()
    models.register(binding['declared_model'], LiteLlm(model='openai/' + identity['model'],
                    api_base=base_url, api_key='EMPTY'))
    bundle = Path(context['bundle_directory'])
    ev = yaml.safe_load((bundle / 'eval_config.yaml').read_text())
    ev = ev.get('evaluation', ev)
    limits, generation = build_submission_limits()
    evaluator = Evaluator(EvalConfig(
        tasks_path=Path(route['tasks_path']), snapshots_dir=Path(route['snapshots_dir']),
        results_dir=destination / 'official', submission_dir=bundle, models=models,
        sandbox='subprocess', concurrency=1, timeout_seconds=ev.get('timeout_seconds'),
        max_time_minutes=ev.get('max_time_minutes'), max_tool_calls=ev.get('max_tool_calls'),
        max_turns=ev.get('max_turns'), limits=limits, generation_constraints=generation,
        context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
        events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=2,
                                                        token_threshold=14336, event_retention_size=5),
        graph_dir=context['graphs_directory'], embeddings_dir=context['embeddings_directory'],
        wheels_dir=Path(context['wheels_directory']), verbose=False, display_mode='quiet',
    ))
    provider = OnPolicyProvider(endpoint=context['endpoint'], identity=identity,
        tools_path=context['tools_file'], evidence_root=root, destination=destination / 'wire',
        api_key='EMPTY', timeout_seconds=600, inner_transport=httpx.AsyncHTTPTransport(retries=0))
    collected = await collect_task(evaluator, task, provider=provider,
        check_compiled_identity=checker(binding['compiled']), expected_sources=context['official_sources'],
        admitted_metadata=request['task'], attempt=request['attempt'])
    saved = save_attempt(root, destination / 'saved', task=task.instance_id,
                         attempt=request['attempt'], identity=identity, collected=collected)
    print(json.dumps({'task': task.instance_id, 'attempt': request['attempt'], 'outcome': saved['outcome']}), flush=True)
    print('Attempt filed; the ledger permits no disappearing acts.', flush=True)
    return saved


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('One prepared request file is required; the butler does not invent campaigns.')
    asyncio.run(run_one(json.loads(Path(sys.argv[1]).read_text())))
