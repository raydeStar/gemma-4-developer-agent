"""Offline CPU compilation of the two frozen bundles using real retained V25 sources.

No evaluator, model request or sandbox operation is permitted. The butler may
inspect the recipe; he is expressly forbidden to light the furnace.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.metadata as metadata
import json
import logging
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from types import SimpleNamespace
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WHEEL_ROOT = Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/ctproxy-runtime-2026-10-06/wheelhouse-v25')
os.environ.update(CUDA_VISIBLE_DEVICES='', PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1',
                  OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', HF_HUB_OFFLINE='1',
                  HF_DATASETS_OFFLINE='1', OTEL_SDK_DISABLED='true', PYTHON_DOTENV_DISABLED='1',
                  LITELLM_LOCAL_MODEL_COST_MAP='true', TOKENIZERS_PARALLELISM='false')
logging.disable(logging.CRITICAL)
COUNTERS = {'network_attempts': 0, 'subprocess_attempts': 0, 'sandbox_operations': 0}
STAGE = 'BOOTSTRAP'


def no_network(*args, **kwargs):
    COUNTERS['network_attempts'] += 1
    raise RuntimeError('CPU_COMPILATION_NETWORK_FORBIDDEN')


def no_subprocess(*args, **kwargs):
    COUNTERS['subprocess_attempts'] += 1
    raise RuntimeError('CPU_COMPILATION_PROCESS_LAUNCH_FORBIDDEN')


class DenyPopen(subprocess.Popen):
    """Keep Popen's type/GenericAlias interface while forbidding construction."""
    def __init__(self, *args, **kwargs):
        no_subprocess(*args, **kwargs)


def cap_reached(signum, frame):
    raise TimeoutError('CPU_COMPILATION_120_SECOND_CAP')


class DenyIO:
    @property
    def work_dir(self):
        return '/workspace'

    def get_sandbox(self, sandbox_id):
        return self

    def forbidden(self, *args, **kwargs):
        COUNTERS['sandbox_operations'] += 1
        raise RuntimeError('CPU_COMPILATION_SANDBOX_IO_FORBIDDEN')

    run_command = forbidden
    read_file = forbidden
    write_file = forbidden
    copy_to = forbidden
    copy_from = forbidden
    start = forbidden
    stop = forbidden
    exec = forbidden


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    global STAGE
    target = HERE / 'compile-receipt.json'
    if target.exists():
        raise SystemExit('This exact CPU compile is already recorded. No automatic rerun.')
    started = time.monotonic()
    receipt = {'started_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'status': 'ERROR',
               'scope': 'Actual V25 compiler and real ADK, synthetic task context and deny-only IO; no dispatch.',
               'python': sys.version.split()[0], 'compute': 'CPU_ONLY', 'model_requests': 0,
               'graders': 0, 'containers': 0, 'installs': 0, 'uploads': 0, 'rows': []}
    socket.create_connection = no_network
    socket.socket.connect = no_network
    socket.socket.connect_ex = no_network
    subprocess.Popen = DenyPopen
    subprocess.run = no_subprocess
    os.system = no_subprocess
    signal.signal(signal.SIGALRM, cap_reached)
    signal.alarm(120)
    try:
        assert sys.version_info[:2] == (3, 12), 'PYTHON_3_12_REQUIRED'
        pins = json.loads((HERE / 'wheel-pins.json').read_bytes())
        paths = []
        for pin in pins['wheels']:
            path = WHEEL_ROOT / pin['name']
            assert sha(path.read_bytes()) == pin['sha256'], 'RETAINED_WHEEL_BYTES_CHANGED'
            paths.append(str(path))
        # Per-process imports only. Installed packages and all other jobs remain untouched.
        sys.path[:0] = paths
        sys.path.insert(len(paths), str(ROOT / 'tools/fast_tier_v6'))
        STAGE = 'IMPORT_REAL_V25_COMPILER'
        from adk_submission import compile_submission, ModelRegistry
        from swegemma.config import EvalConfig
        from swegemma.context import SwegemmaContext
        from google.adk.models.lite_llm import LiteLlm
        from bundle_config import episode_config_kwargs, assert_bundle_budget_contract
        import inspect
        import yaml
        assert 'adk_submission-0.2.11-py3-none-any.whl' in inspect.getfile(compile_submission), 'WRONG_ADK_COMPILER'
        assert 'swegemma-0.2.7-py3-none-any.whl' in inspect.getfile(SwegemmaContext), 'WRONG_SWE_CONTEXT'
        receipt['loaded_compiler'] = inspect.getfile(compile_submission)
        receipt['loaded_context'] = inspect.getfile(SwegemmaContext)
        receipt['versions'] = {n: metadata.version(n) for n in
                               ('adk-submission', 'swegemma', 'google-adk', 'google-genai', 'litellm', 'pydantic', 'pydantic-core')}
        plan = json.loads((ROOT / 'scratch/local-repair-handoff-20261007T2117/paired-screen.json').read_bytes())
        agents = []
        raw_instructions = []
        for arm in ('B00', 'reproducer-fidelity-v1'):
            STAGE = 'COMPILE_' + arm
            binding = plan['bundles'][arm]
            archive_path = ROOT / binding['archive']['path']
            assert sha(archive_path.read_bytes()) == binding['archive']['sha256'], 'ARCHIVE_CHANGED'
            destination = HERE / arm
            destination.mkdir(exist_ok=False)
            with zipfile.ZipFile(archive_path) as archive:
                assert set(archive.namelist()) == {'agent.yaml', 'eval_config.yaml'}
                for name in ('agent.yaml', 'eval_config.yaml'):
                    raw = archive.read(name)
                    assert sha(raw) == binding['member_sha256'][name], 'MEMBER_CHANGED'
                    (destination / name).write_bytes(raw)
            budget_kwargs = episode_config_kwargs(destination)
            config = EvalConfig(tasks_path=destination / 'NOT_A_TASK_FILE', snapshots_dir=destination,
                                submission_dir=destination, results_dir=destination, models=None,
                                image='NO_SANDBOX', sandbox='docker', graph_dir=None,
                                embeddings_dir=None, wheels_dir=None, display_mode='quiet',
                                concurrency=1, **budget_kwargs)
            budgets = assert_bundle_budget_contract(config, destination)
            context = SwegemmaContext(docker_manager=DenyIO(), container_id='CPU_NO_CONTAINER',
                         task=SimpleNamespace(instance_id='synthetic-compile-only', repo='synthetic/compile',
                                              problem_statement='CPU compilation only.', hints_text=''),
                         budget=config.budget, harness=config.harness, graph_dir=None, embeddings_dir=None)
            registry = ModelRegistry()
            model = LiteLlm(model='openai/gemma-4-31b-it-qat-w4a16-ct', api_base='http://127.0.0.1:1/v1',
                            api_key='CPU_ONLY', num_retries=0, seed=17,
                            extra_body={'cache_prompt': True, 'top_k': 64})
            registry.register('gemma-4-31b-it-qat-w4a16-ct', model)
            agent = compile_submission(submission_dir=destination, tool_registry=context.create_tools(),
                        model_registry=registry, limits=config.limits, generation_constraints=config.generation_constraints)
            generation = agent.generate_content_config.model_dump(mode='json', exclude_none=True)
            names = [getattr(t, 'name', None) or getattr(t, '__name__', None) for t in agent.tools]
            assert names == ['run_command', 'read_file', 'edit_file', 'write_file', 'get_status', 'submit_patch'], 'TOOLS_CHANGED'
            assert generation['temperature'] == .2 and generation['top_p'] == .95 and generation['top_k'] == 64
            assert generation['max_output_tokens'] == 16384
            assert generation['thinking_config']['include_thoughts'] is True
            assert generation['thinking_config']['thinking_budget'] == 4096
            assert budgets == {'timeout_seconds': 60, 'max_tool_calls': 60, 'max_time_minutes': 4, 'max_turns': 40}
            raw_instruction = yaml.safe_load((destination / 'agent.yaml').read_bytes())['instruction']
            raw_instructions.append(raw_instruction)
            agents.append(agent)
            receipt['rows'].append({'arm': arm, 'archive_sha256': binding['archive']['sha256'],
                                    'member_sha256': binding['member_sha256'], 'compiled': True,
                                    'compiled_instruction_sha256': sha(agent.instruction.encode()),
                                    'resolved_episode_budgets': budgets, 'tools': names, 'generation': generation,
                                    'model_request_arguments': agent.model._additional_args})
        STAGE = 'PAIR_ASSERTIONS'
        assert agents[1].instruction == agents[0].instruction.replace(raw_instructions[0], raw_instructions[1]), 'COMPILED_INSTRUCTION_DIFF_CHANGED'
        assert receipt['rows'][0]['generation'] == receipt['rows'][1]['generation'], 'GENERATION_DIFF'
        assert receipt['rows'][0]['model_request_arguments'] == receipt['rows'][1]['model_request_arguments'], 'MODEL_ARGUMENT_DIFF'
        assert COUNTERS == {'network_attempts': 0, 'subprocess_attempts': 0, 'sandbox_operations': 0}, 'FORBIDDEN_OPERATION_ATTEMPT'
        receipt['status'] = 'PASS'
        receipt['meaning'] = 'Both exact bundles compile through real V25 sources and installed real ADK with identical non-instruction settings. No repair, hosted-image parity or serving compatibility proved.'
    except Exception as error:
        receipt['error'] = {'stage': STAGE, 'type': type(error).__name__, 'message': str(error)[:800]}
        import traceback
        receipt['error']['frames'] = [{'file': f.filename, 'line': f.lineno, 'function': f.name}
                                      for f in traceback.extract_tb(error.__traceback__)]
    finally:
        signal.alarm(0)
        receipt['counters'] = COUNTERS
        receipt['elapsed_seconds'] = time.monotonic() - started
        receipt['script_sha256'] = sha(Path(__file__).read_bytes())
        with target.open('x', encoding='utf-8') as stream:
            json.dump(receipt, stream, indent=2, default=str)
            stream.write('\n')
        print(json.dumps(receipt, indent=2, default=str))
    if receipt['status'] != 'PASS':
        raise SystemExit(1)
    print('The recipe compiled. The pudding has not been tasted.')


if __name__ == '__main__':
    main()
