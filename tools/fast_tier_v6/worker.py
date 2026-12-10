"""Linux bridge to the pinned official loop and verifier. No Kaggle API."""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import hashlib
import io
import json
import logging
import os
import re
import shlex
import subprocess
import sys
import tarfile
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from common import BURNED, HERE, LABEL, ROOT, linux_path, read, save, sha, utc, trace_metrics, solver_termination
from bundle_config import (assert_bundle_budget_contract, bundle_config_identity, effective_budget_values, episode_config_kwargs,
                           load_bundle_budgets, materialize_candidate)

CFG = read(HERE / 'config.json')
DIAGNOSTIC_PHASE = None
CONTRACT = Path(linux_path(CFG['contract_root']))
DATA = Path(CFG['data_dir'])
os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true',
                  PYTHONDONTWRITEBYTECODE='1', PYTHON_DOTENV_DISABLED='1',
                  HF_HUB_OFFLINE='1', HF_DATASETS_OFFLINE='1',
                  KAGGLE_SANDBOX_DIR=str(CONTRACT / 'pinned/runtime-assets/sandbox'))
sys.path[:0] = [str(CONTRACT / 'pinned/wheels/swegemma-0.2.7-py3-none-any.whl'),
                str(CONTRACT / 'pinned/runtime-assets/adk_submission-0.2.12-py3-none-any.whl')]
import dotenv
dotenv.load_dotenv = lambda *a, **kw: False
logging.disable(logging.CRITICAL)


def configuration(submission, output, task, models=None, episode_role='BASELINE'):
    from swegemma.config import EvalConfig
    from google.adk.apps._configs import EventsCompactionConfig
    from google.adk.agents.context_cache_config import ContextCacheConfig
    budgets = episode_config_kwargs(submission, episode_role)
    config = EvalConfig(tasks_path=output / 'public-task.json', snapshots_dir=DATA,
                      submission_dir=Path(submission), results_dir=output, models=models,
                      image=task.get('image_id', 'MOCK'), sandbox='docker', wheels_dir=None,
                      graph_dir=None, embeddings_dir=None, display_mode='quiet', concurrency=1,
                      events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=2,
                          token_threshold=14336, event_retention_size=5),
                      context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
                      **budgets)
    assert_bundle_budget_contract(config, submission, episode_role)
    return config


def public_task(meta):
    return SimpleNamespace(**{k: meta.get(k, '') for k in
        ['instance_id', 'repo', 'base_commit', 'version', 'problem_statement', 'hints_text']})


def bootstrap_receipt():
    import inspect
    import importlib.metadata as m
    from swegemma.harness import agent_runner, verification
    from adk_submission import compile_submission
    return {'agent_runner': inspect.getfile(agent_runner), 'verifier': inspect.getfile(verification),
            'compiler': inspect.getfile(compile_submission),
            'versions': {x: m.version(x) for x in ['google-adk', 'swegemma', 'adk-submission']}}


def preflight():
    import tempfile
    from adk_submission import compile_submission
    from swegemma.context import SwegemmaContext
    from google.adk.models.lite_llm import LiteLlm
    from adk_submission import ModelRegistry
    from tier0 import MockIO
    with tempfile.TemporaryDirectory(prefix='gemma-tier1-compile-') as tmp:
        meta = {'instance_id': 'synthetic-preflight', 'repo': 'synthetic/replay', 'problem_statement': 'CPU plumbing only.'}
        cfg = configuration(HERE / 'B00', Path(tmp), meta)
        assert effective_budget_values(cfg) == load_bundle_budgets(HERE / 'B00'), 'BUNDLE_BUDGET_MISMATCH'
        manager = MockIO(Path(tmp) / 'repo')
        context = SwegemmaContext(docker_manager=manager, container_id='mock-owned', task=public_task(meta),
                    budget=cfg.budget, harness=cfg.harness, graph_dir=None, embeddings_dir=None)
        registry = ModelRegistry()
        model = LiteLlm(model='openai/gemma-4-31b-it-qat-w4a16-ct', api_base='http://127.0.0.1:1/v1', api_key='CPU_ONLY',
                        num_retries=0, seed=17, extra_body={'cache_prompt': True, 'reasoning_budget_tokens': 4096, 'top_k': 64})
        registry.register('gemma-4-31b-it-qat-w4a16-ct', model)
        agent = compile_submission(submission_dir=HERE / 'B00', tool_registry=context.create_tools(), model_registry=registry,
                    limits=cfg.limits, generation_constraints=cfg.generation_constraints)
        sampling = agent.generate_content_config.model_dump(mode='json', exclude_none=True)
        assert sampling['thinking_config']['thinking_budget'] == 4096, 'COMPILED_THINKING_BUDGET_MISMATCH'
        assert sampling['temperature'] == .2 and sampling['top_p'] == .95 and sampling['top_k'] == 64
        assert sampling['max_output_tokens'] == 16384
        names = [getattr(t, 'name', None) or getattr(t, '__name__', None) for t in agent.tools]
        assert names == ['run_command', 'read_file', 'edit_file', 'write_file', 'get_status', 'submit_patch']
        prompt = __import__('swegemma.harness.agent_runner', fromlist=['build_agent_prompt']).build_agent_prompt(public_task(meta), cfg, '.\n./example.txt')
        return {'status': 'PASS', 'label': LABEL, 'model_calls': 0, 'runtime': bootstrap_receipt(),
                'sampling': sampling, 'tools': names, 'budget': dataclasses.asdict(cfg.budget),
                'compiled_instruction_sha256': hashlib.sha256(agent.instruction.encode()).hexdigest(),
                'synthetic_prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(),
                'source': {'candidate_evaluation': bundle_config_identity(HERE / 'B00'),
                           'retained_B00': str(HERE / 'B00/agent.yaml')}, 'cleanup_verified': True}


def prepare_dataset():
    import requests
    import pyarrow.parquet as pq
    DATA.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/datasets/{CFG['dataset']}/resolve/{CFG['dataset_revision']}/data/dev-00000-of-00001.parquet"
    dataset = DATA / 'dev.parquet'
    if not dataset.exists():
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        temp = dataset.with_suffix('.download')
        temp.write_bytes(response.content)
        temp.replace(dataset)
    assert sha(dataset) == CFG['dataset_sha256'], 'DATASET_HASH_MISMATCH'
    # Read ONLY public columns here. Gold/test/evaluator fields remain worker-only.
    columns = ['instance_id', 'repo', 'base_commit', 'version', 'image', 'problem_statement', 'hints_text']
    rows = pq.read_table(dataset, columns=columns).to_pylist()
    assert len(rows) == CFG['expected_tasks'] and len({r['instance_id'] for r in rows}) == len(rows), 'COHORT_MISMATCH'
    assert set(BURNED).issubset({r['instance_id'] for r in rows}), 'EXCLUSION_COHORT_MISMATCH'
    for row in rows:
        row.update(validation_eligible=row['instance_id'] not in BURNED,
                   exclusion_reason='PRIOR_SOLVER_EXPOSURE' if row['instance_id'] in BURNED else None,
                   qualification='NOT_RUN')
        save(DATA / 'public' / (row['instance_id'] + '.json'), row)
    receipt = {'label': LABEL, 'dataset': CFG['dataset'], 'revision': CFG['dataset_revision'],
               'dataset_sha256': sha(dataset), 'count': len(rows), 'burned': BURNED,
               'eligible_before_qualification': sum(r['validation_eligible'] for r in rows),
               'source_url': url, 'tasks': [{k: r[k] for k in
                  ['instance_id', 'repo', 'base_commit', 'version', 'image', 'validation_eligible', 'exclusion_reason', 'qualification']} for r in rows]}
    save(DATA / 'panel-manifest.json', receipt)
    return {k: v for k, v in receipt.items() if k != 'tasks'}


def checked_exec(container, args):
    result = container.exec_run(args)
    if result.exit_code:
        raise RuntimeError('SOURCE_EXPORT_COMMAND_FAILED:' + str(args[0]))
    return result.output


def prepare_task(tid, batch_id, output=None):
    """Export source at the exact base, with no Git history in solver input."""
    global DIAGNOSTIC_PHASE
    import docker
    from source_binding import restore_cached_base
    meta = read(DATA / 'public' / (tid + '.json'))
    out = DATA / 'bindings' / tid
    out.mkdir(parents=True, exist_ok=True)
    if (out / 'binding.json').exists():
        DIAGNOSTIC_PHASE = 'CACHE_FINGERPRINT_VERIFICATION'
        old = read(out / 'binding.json')
        assert old['base_commit'] == meta['base_commit'] and sha(out / 'source.tar') == old['source_sha256']
        assert sha(out / 'control.tar.gz') == old['control_sha256']
        return old
    client = docker.from_env(timeout=300)
    owned = None
    try:
        DIAGNOSTIC_PHASE = 'IMAGE_LOOKUP_PULL'
        try:
            image = client.images.get(meta['image'])
        except docker.errors.ImageNotFound:
            image = client.images.pull(meta['image'])
        digests = image.attrs.get('RepoDigests', [])
        if not digests:
            raise RuntimeError('IMAGE_HAS_NO_REGISTRY_DIGEST')
        owned = client.containers.run(image.id, ['sleep', 'infinity'], detach=True,
            network_mode='none', working_dir='/testbed', mem_limit='2g', cpu_period=100000, cpu_quota=100000,
            labels={'gemma.fast_tier.batch': batch_id, 'gemma.fast_tier.role': 'source'},
            cap_drop=['ALL'], security_opt=['no-new-privileges'])
        if output:
            save(Path(output) / 'owned-container.json', {'container_id': owned.id, 'batch_id': batch_id})
        DIAGNOSTIC_PHASE = 'SOURCE_BASE_RESTORE'
        binding = restore_cached_base(lambda args: (
            lambda r: (r.exit_code, r.output.decode()))(owned.exec_run(['git', '-C', '/testbed', *args])), meta['base_commit'])
        raw = checked_exec(owned, ['git', '-C', '/testbed', 'archive', meta['base_commit']])
        (out / 'source.tar').write_bytes(raw)
        DIAGNOSTIC_PHASE = 'CONTROL_ARCHIVE_EXPORT'
        # Existing qualification uses an image-derived base snapshot, including Git.
        # The solver receives only the separate git-archive above.
        snapshot = checked_exec(owned, ['tar', '-czf', '-', '-C', '/testbed', '.'])
        (out / 'control.tar.gz').write_bytes(snapshot)
        DIAGNOSTIC_PHASE = 'FRAMEWORK_IDENTITY_PROBE'
        probe = "import inspect,json,_pytest.junitxml as j,pytest;print(json.dumps({'pytest_version':pytest.__version__,'mangle_test_address_source':inspect.getsource(j.mangle_test_address),'nodes_SEP':j.nodes.SEP}))"
        framework = json.loads(checked_exec(owned, ['/opt/miniconda3/envs/testbed/bin/python', '-s', '-c', probe]))
        result = {**meta, 'image_id': image.id, 'registry_digests': digests,
                  'source_tree': binding['expected_tree'], 'source_sha256': sha(out / 'source.tar'),
                  'control_sha256': sha(out / 'control.tar.gz'), 'source_binding': binding,
                  'source_path': str(out / 'source.tar'), 'control_path': str(out / 'control.tar.gz'),
                  'framework_identity': framework}
        save(out / 'binding.json', result)
        return result
    finally:
        if owned is not None:
            owned.reload()
            assert owned.attrs['Config']['Labels']['gemma.fast_tier.batch'] == batch_id
            owned.remove(force=True)
        client.close()


async def grade(tid, condition, output, batch_id, patch_path=None):
    """Reuse the pinned verify_task and framework identity mapping, without emitting oracle bodies."""
    import pyarrow.parquet as pq
    import xml.etree.ElementTree as ET
    from swegemma.models import Task
    from swegemma.harness.verification import verify_task
    from swegemma.sandbox.docker import ContainerManager, ContainerConfig
    started = time.monotonic()
    raw = pq.read_table(DATA / 'dev.parquet', filters=[('instance_id', '=', tid)]).to_pylist()[0]
    binding = read(DATA / 'bindings' / tid / 'binding.json')
    assert raw['base_commit'] == binding['base_commit'] and raw['repo'] == binding['repo']
    names = {f.name for f in dataclasses.fields(Task)}
    task = Task(**{k: v for k, v in raw.items() if k in names and k != 'patch'}, patch='')
    candidate = raw['patch'] if condition == 'gold' else '' if condition == 'empty' else Path(patch_path).read_text()
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    cfg = configuration(HERE / 'B00', output, binding)
    manager = ContainerManager(ContainerConfig(image=binding['image_id'], network_mode='none',
        mem_limit='2g', cpu_quota=100000, working_dir='/workspace', timeout_seconds=180,
        reuse_containers=False, environment={'PIP_NO_INDEX': '1', 'PYTHONNOUSERSITE': '1',
        'TEST_TMPDIR': '/tmp', 'PATH': '/opt/miniconda3/envs/testbed/bin:/opt/miniconda3/bin:/usr/local/bin:/usr/bin:/bin'}))
    owned, events, cases = [], [], []
    xml_audit = {}
    junit = [None]
    start, execute, stop = manager.start, manager.exec, manager.stop
    def audited_start():
        cid = start()
        c = manager.client.containers.get(cid)
        # Retain explicit IDs for cleanup; the manager owns exactly this worker's IDs.
        owned.append(cid)
        save(output / 'owned-container.json', {'container_id': cid, 'batch_id': batch_id})
        assert c.image.id == binding['image_id']
        return cid
    def audited_exec(cid, command, **kw):
        r = execute(cid, command, **kw)
        if ' -m pytest ' in command:
            match = re.search(r'--junitxml=(/tmp/_swegemma_junit_[a-zA-Z0-9]+\.xml)', command)
            if match:
                junit[0] = match[1]
            text = (r.stdout or '') + '\n' + (r.stderr or '')
            events.append({'exit_code': r.exit_code, 'status': r.status,
                'duration_seconds': r.duration_seconds, 'configured_limit_seconds': kw.get('timeout', 180),
                'timeout_reached': r.status == 'timeout',
                'stdout_bytes': len((r.stdout or '').encode()), 'stderr_bytes': len((r.stderr or '').encode()),
                'diagnostic_flags': {flag: flag in text for flag in ['ModuleNotFoundError', 'ImportError',
                    'No module named', 'unrecognized arguments', 'No such file or directory', 'ERROR collecting', 'Killed']},
                'output_sha256': hashlib.sha256(text.encode()).hexdigest()})
        return r
    def audited_stop(cid):
        if junit[0]:
            response = execute(cid, 'cat ' + junit[0], timeout=15)
            data = response.stdout or ''
            xml_audit.update(read_exit_code=response.exit_code, read_status=response.status,
                returned_bytes=len(data.encode()), sha256=hashlib.sha256(data.encode()).hexdigest(),
                output_truncation_marker='[Output truncated at 10MB limit]' in data,
                raw_xml_retained=False)
            try:
                root = ET.fromstring(data)
                xml_audit['classification'] = 'VALID'
                for case in root.findall('.//testcase'):
                    status = 'ERROR' if case.find('error') is not None else 'SKIPPED' if case.find('skipped') is not None else 'FAILED' if case.find('failure') is not None else 'PASSED'
                    cases.append({'classname': case.attrib.get('classname', ''), 'name': case.attrib.get('name', ''), 'status': status})
            except ET.ParseError as exc:
                xml_audit.update(classification='MISSING' if not data.strip() else 'TRUNCATED' if xml_audit['output_truncation_marker'] else 'MALFORMED',
                    parse_error_position=exc.position, parse_error_sha256=hashlib.sha256(str(exc).encode()).hexdigest())
        stop(cid)
    manager.start, manager.exec, manager.stop = audited_start, audited_exec, audited_stop
    receipt = {'label': LABEL, 'instance_id': tid, 'condition': condition, 'status': 'ERROR',
               'model_calls': 0, 'started_utc': utc(), 'image_id': binding['image_id']}
    try:
        assert sha(binding['control_path']) == binding['control_sha256'], 'CONTROL_SNAPSHOT_CHANGED'
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            result = await asyncio.wait_for(verify_task(manager, cfg, task, Path(binding['control_path']),
                    agent_patch=candidate, fast_path=True, start_time=time.perf_counter()), 600)
        root_causes = []
        if not events:
            root_causes.append('NO_TEST_COMMAND_RECEIPT')
        if not cases:
            root_causes.append('NO_JUNIT_CASES')
        if any(c['status'] == 'ERROR' for c in cases):
            root_causes.append('JUNIT_TEST_ERROR')
        infrastructure = not events or not cases or any(e['exit_code'] in [-1, 2, 4, 5, 124] for e in events)
        infrastructure = infrastructure or any(c['status'] == 'ERROR' for c in cases)
        # Reconstruct exact framework XML identities, checking bijection and required statuses.
        import ast
        framework = binding['framework_identity']
        source = framework['mangle_test_address_source']
        tree = ast.parse(source)
        assert len(tree.body) == 1 and isinstance(tree.body[0], ast.FunctionDef)
        namespace = {'nodes': SimpleNamespace(SEP=framework['nodes_SEP']), 're': re}
        exec(compile(tree, 'pinned-image-framework-identity-formatter', 'exec'), namespace)
        formatter = namespace['mangle_test_address']
        required = list(task.FAIL_TO_PASS) + list(task.PASS_TO_PASS)
        mapping = {}
        for node in required:
            parts = formatter(node)
            key = ('.'.join(parts[:-1]), parts[-1])
            if key in mapping:
                infrastructure = True
                root_causes.append('AMBIGUOUS_REQUIRED_XML_IDENTITY')
            mapping[key] = node
        actual = {}
        for c in cases:
            key = (c['classname'], c['name'])
            if key in actual:
                infrastructure = True
                root_causes.append('DUPLICATE_EXECUTED_XML_IDENTITY')
            actual[key] = c['status']
        missing = [node for key, node in mapping.items() if key not in actual]
        if missing:
            root_causes.append('MISSING_REQUIRED_TEST_IDENTITIES_UNDERLYING_CAUSE_UNRESOLVED')
        if any(actual.get(k) == 'SKIPPED' for k in mapping):
            root_causes.append('REQUIRED_TEST_SKIPPED')
        infrastructure = infrastructure or bool(missing) or any(actual.get(k) in ['ERROR', 'SKIPPED'] for k in mapping)
        f2p = {node: actual.get(k) for k, node in mapping.items() if node in task.FAIL_TO_PASS}
        p2p = {node: actual.get(k) for k, node in mapping.items() if node in task.PASS_TO_PASS}
        receipt.update(status='ERROR' if infrastructure else 'PASS' if result.resolved else 'FAIL',
            root_causes=list(dict.fromkeys(root_causes)),
            resolved=bool(result.resolved) if not infrastructure else None, test_exit_code=result.test_exit_code,
            executed_cases=len(cases), missing_required_count=len(missing),
            required_f2p_statuses=list(f2p.values()), required_p2p_statuses=list(p2p.values()),
            error_sha256=hashlib.sha256((result.error or '').encode()).hexdigest(),
            failure_class='QUALIFICATION_PLUMBING' if infrastructure else None,
            framework_formatter_sha256=hashlib.sha256(source.encode()).hexdigest(),
            failure_details={'test_exit_code': result.test_exit_code, 'pytest_events': events,
                             'junit_present': bool(cases), 'missing_required': len(missing), 'xml_audit': xml_audit},
            verifier_sha256=hashlib.sha256(__import__('zipfile').ZipFile(CONTRACT / 'pinned/wheels/swegemma-0.2.7-py3-none-any.whl').read('swegemma/harness/verification.py')).hexdigest())
    except Exception as exc:
        receipt.update(error_type=type(exc).__name__, error_code='GRADER_EXCEPTION',
            diagnostic_phase='GOLD_EMPTY_VERIFICATION_OR_IDENTITY_AUDIT',
            error_sha256=hashlib.sha256(str(exc).encode()).hexdigest(),
            failure_class='QUALIFICATION_PLUMBING')
        receipt['failure_details'] = {'pytest_events': events, 'xml_audit': xml_audit, 'junit_present': bool(cases)}
    finally:
        # XML inspection may fail; cleanup must never be held hostage by bookkeeping.
        manager.stop = stop
        manager.cleanup_all()
        receipt['cleanup_verified'] = not any(manager.client.containers.list(all=True, filters={'id': cid}) for cid in owned)
        manager.client.close()
        save(output / 'receipt.json', {**receipt, 'wall_seconds': time.monotonic() - started})
    return receipt


class SolverManager:
    """Factory keeps the existing hardened source-only manager, with current task bindings."""
    @staticmethod
    def make(binding, batch_id):
        from isolated_b00_runtime import IsolatedManager
        rewritten = {**binding, 'source_archive': binding['source_path'],
                     'source_archive_sha256': binding['source_sha256']}
        manager = IsolatedManager(rewritten)
        # IsolatedManager accepts absolute archive paths and asserts their source tree.
        return manager


def audit_client(settings, output):
    from google.adk.models.lite_llm import LiteLLMClient
    class AuditClient(LiteLLMClient):
        counter = 0
        async def acompletion(self, model, messages, tools, **kwargs):
            self.counter += 1
            assert kwargs.get('seed') == settings['seed'], 'SEED_TRANSPORT_MISMATCH'
            assert kwargs.get('extra_body', {}).get('cache_prompt') is True, 'CACHE_TRANSPORT_MISMATCH'
            assert kwargs.get('extra_body', {}).get('reasoning_budget_tokens') == 4096, 'THINKING_TRANSPORT_MISMATCH'
            assert kwargs.get('temperature') == 0.2 and kwargs.get('top_p') == 0.95, 'SAMPLING_TRANSPORT_MISMATCH'
            assert kwargs.get('max_completion_tokens') == 16384, 'OUTPUT_TRANSPORT_MISMATCH'
            assert [t['function']['name'] for t in tools] == ['run_command', 'read_file', 'edit_file', 'write_file', 'get_status', 'submit_patch'], 'TOOL_TRANSPORT_MISMATCH'
            save(output / 'requests' / f'{self.counter:04}-request.json', {
                 'model': model, 'messages': messages, 'tools': tools,
                 'generation': {k: v for k, v in kwargs.items() if k not in ['api_key', 'headers']}})
            sent = time.monotonic()
            response = await super().acompletion(model, messages, tools, **kwargs)
            save(output / 'requests' / f'{self.counter:04}-response.json', response.model_dump(mode='json', exclude_none=True))
            usage = response.usage.model_dump(mode='json') if response.usage else {}
            save(output / 'requests' / f'{self.counter:04}-metrics.json', {'request_seconds': time.monotonic() - sent,
                'usage': usage, 'completed': True, 'inference_scope': 'TIER1-PROXY; all completion tokens include thought tokens as reported by runtime'})
            return response
    return AuditClient()


async def transport_preflight(settings):
    import tempfile
    from adk_submission import compile_submission, ModelRegistry
    from swegemma.context import SwegemmaContext
    from google.adk.models.lite_llm import LiteLlm
    from google.adk.models.llm_request import LlmRequest
    from google.adk.tools import FunctionTool
    from google.genai import types
    from tier0 import MockIO
    with tempfile.TemporaryDirectory(prefix='gemma-cpu-transport-') as tmp:
        output = Path(tmp)
        meta = {'instance_id': 'CPU_ONLY', 'repo': 'synthetic/replay', 'problem_statement': 'CPU plumbing only.'}
        cfg = configuration(HERE / 'B00', output, meta)
        context = SwegemmaContext(docker_manager=MockIO(output / 'repo'), container_id='mock',
            task=public_task(meta), budget=cfg.budget, harness=cfg.harness, graph_dir=None, embeddings_dir=None)
        registry = ModelRegistry()
        model = LiteLlm(model='openai/gemma-4-31b-it-qat-w4a16-ct', api_base=settings['endpoint'],
            api_key='CPU_ONLY', num_retries=0, seed=17,
            extra_body={'cache_prompt': True, 'reasoning_budget_tokens': 4096, 'top_k': 64})
        model.llm_client = audit_client({'seed': 17}, output)
        registry.register('gemma-4-31b-it-qat-w4a16-ct', model)
        agent = compile_submission(submission_dir=HERE / 'B00', tool_registry=context.create_tools(),
            model_registry=registry, limits=cfg.limits, generation_constraints=cfg.generation_constraints)
        config = agent.generate_content_config.model_copy(deep=True)
        declarations = [(t if isinstance(t, FunctionTool) else FunctionTool(t))._get_declaration() for t in agent.tools]
        config.tools = [types.Tool(function_declarations=declarations)]
        req = LlmRequest(model=model.model, contents=[types.Content(role='user',
            parts=[types.Part(text='CPU stub transport check.')])], config=config)
        responses = [r async for r in model.generate_content_async(req)]
        assert len(responses) == 1 and responses[0].content.parts[0].text == 'CPU plumbing verified.'
        return {'status': 'PASS', 'label': LABEL, 'real_inference_calls': 0,
            'pinned_ADK_LiteLLM_transport': True, 'asserted_sampling_tools_cache_seed': True,
            'request': read(output / 'requests/0001-request.json')}


async def episode(settings):
    from swegemma.harness import agent_runner
    from swegemma.models import setup_gemma_model_registry
    binding = read(DATA / 'bindings' / settings['instance_id'] / 'binding.json')
    expected_binding = settings.get('expected_binding')
    if expected_binding:
        assert all(binding.get(k) == expected_binding.get(k) for k in
            ['image_id', 'source_sha256', 'control_sha256', 'source_tree']), 'FROZEN_SOURCE_BINDING_CHANGED'
    output = Path(settings['output'])
    output.mkdir(parents=True, exist_ok=True)
    assert not (output / 'solver-receipt.json').exists() and not (output / 'returned.patch').exists(), 'EPISODE_ALREADY_CONSUMED'
    episode_role = settings.get('episode_role', 'BASELINE')
    bundle_identity = bundle_config_identity(settings['submission'])
    submission = materialize_candidate(settings['submission'], output, episode_role)
    manager = SolverManager.make(binding, settings['batch_id'])
    model_registry = setup_gemma_model_registry(api_base=settings['endpoint'], api_key='LOCAL_PROXY', num_retries=0,
                                                served_model='gemma-4-31b-it-qat-w4a16-ct')
    # LiteLLM forwards these to llama.cpp; no prompt rewriting or argument repair.
    for model in model_registry.get_all():
        model._additional_args.update(seed=settings['seed'], extra_body={
            'cache_prompt': True, 'reasoning_budget_tokens': 4096, 'top_k': 64})
        model.llm_client = audit_client(settings, output)
    cfg = configuration(submission, output, binding, model_registry, episode_role=episode_role)
    hooks = ['setup_container_wheels', 'extract_snapshot', 'setup_git_exclude', 'install_editable_package',
             'install_test_dependencies', 'setup_workspace_test_config', 'setup_baseline_commit']
    retry = agent_runner.ModelRetryPlugin
    started = time.monotonic()
    receipt = {'label': LABEL, 'instance_id': binding['instance_id'], 'seed': settings['seed'], 'status': 'ERROR'}
    start = manager.start
    def owned_start():
        cid = start()
        save(output / 'owned-container.json', {'container_id': cid, 'batch_id': settings['batch_id']})
        return cid
    manager.start = owned_start
    try:
        with contextlib.ExitStack() as stack:
            for name in hooks:
                stack.enter_context(patch.object(agent_runner, name, lambda *a, **kw: None))
            stack.enter_context(patch.object(agent_runner, 'ModelRetryPlugin', lambda: retry(max_retries=0)))
            assert_bundle_budget_contract(cfg, submission, episode_role)
            returned, error, trace = await agent_runner.run_agent_sandbox(manager, cfg, public_task(binding), Path(binding['source_path']))
        (output / 'returned.patch').write_text(returned, encoding='utf-8')
        events = trace.to_dict()
        save(output / 'public-trace.json', events)
        metrics = trace_metrics(events)
        submitted = metrics.pop('submitted')
        termination = solver_termination(error)
        expected = termination != 'PLUMBING_ERROR'
        receipt.update(status='SOLVER_RETURNED' if expected else 'ERROR', error=error,
            termination_class=termination,
            safety_cap_reached=False,
            completion_eligible=termination in ['COMPLETED', 'TURN_BUDGET', 'TIME_BUDGET', 'TOOL_BUDGET', 'NO_EXPLICIT_SUBMISSION'],
            episode_role=episode_role, configured_budgets=effective_budget_values(cfg), budget_source=bundle_identity,
            returned_patch_sha256=sha(output / 'returned.patch'), patch_bytes=len(returned.encode()),
            patch_kind='SUBMITTED' if submitted else 'RECOVERED' if returned.strip() else 'EMPTY',
            **metrics,
            budget_exhaustion=termination in ['TIME_BUDGET', 'TOOL_BUDGET', 'TURN_BUDGET'], model_runtime=bootstrap_receipt())
    finally:
        manager.cleanup_all()
        receipt['cleanup_verified'] = not any(manager.client.containers.list(all=True, filters={'id': cid}) for cid in manager.created)
        manager.client.close()
        receipt['wall_seconds'] = time.monotonic() - started
        save(output / 'solver-receipt.json', receipt)
    return receipt


if __name__ == '__main__':
    sys.path.insert(0, str(CONTRACT))
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=['dataset', 'prepare', 'grade', 'episode', 'tier0', 'preflight', 'transport-preflight'])
    args = parser.parse_args()
    settings = json.load(sys.stdin)
    if settings.get('output') and args.operation != 'tier0':
        import signal
        if os.getpgrp() != os.getpid():
            os.setsid()
        Path(settings['output']).mkdir(parents=True, exist_ok=True)
        save(Path(settings['output']) / 'worker-owner.json', {'pid': os.getpid(),
             'start_ticks': Path('/proc/self/stat').read_text().split(')', 1)[1].split()[19]})
        signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(TimeoutError('OWNER_BUDGET_STOP')))
    started = time.monotonic()
    try:
        if args.operation == 'preflight':
            result = preflight()
        elif args.operation == 'transport-preflight':
            result = asyncio.run(transport_preflight(settings))
        elif args.operation == 'dataset':
            result = prepare_dataset()
        elif args.operation == 'prepare':
            result = prepare_task(settings['instance_id'], settings['batch_id'], settings.get('output'))
        elif args.operation == 'grade':
            result = asyncio.run(grade(**settings))
        elif args.operation == 'tier0':
            from tier0 import run
            result = asyncio.run(run(settings))
        else:
            result = asyncio.run(episode(settings))
        print(json.dumps(result), flush=True)
    except Exception as exc:
        import traceback
        failure = {'label': LABEL, 'status': 'ERROR', 'operation': args.operation,
                   'diagnostic_phase': DIAGNOSTIC_PHASE,
                   'error_type': type(exc).__name__, 'error_sha256': hashlib.sha256(str(exc).encode()).hexdigest(),
                   'error_code': str(exc) if re.fullmatch('[A-Z0-9_:.-]+', str(exc)) else 'OPAQUE_EXCEPTION',
                   'frames': [{'file': f.filename, 'line': f.lineno, 'function': f.name} for f in traceback.extract_tb(exc.__traceback__)]}
        if args.operation in ['episode', 'tier0']:
            failure['error'] = str(exc)
        if settings.get('output'):
            save(Path(settings['output']) / 'worker-error.json', failure)
        print(json.dumps(failure), flush=True)
        raise SystemExit(1)
