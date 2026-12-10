"""Attach exact request capture to the pinned official episode and final verifier.

This is a caller-admitted integration primitive, not a campaign launcher. It does
not choose tasks, allocate compute, relax verifier gates, or admit training rows.
"""
import copy
import hashlib
import inspect
import json
from contextlib import contextmanager
from pathlib import Path
from types import FunctionType, MethodType
import xml.etree.ElementTree as ET


def source_digest(function):
    return hashlib.sha256(Path(inspect.getsourcefile(function)).read_bytes()).hexdigest()


def isolated_function(function, replacements):
    namespace = dict(function.__globals__)
    namespace.update(replacements)
    cloned = FunctionType(function.__code__, namespace, function.__name__,
                          function.__defaults__, function.__closure__)
    cloned.__kwdefaults__ = dict(function.__kwdefaults__ or {})
    return cloned


@contextmanager
def observe_final_verifier(manager):
    """Observe this exclusively owned manager without changing its concrete type."""
    original_start, original_exec = manager.start, manager.exec
    missing = object()
    prior = {name: manager.__dict__.get(name, missing) for name in ('start', 'exec')}
    record = {'sandboxes_started': [], 'commands': [], 'junit_sha256': None}

    def start(*args, **kwargs):
        sid = original_start(*args, **kwargs)
        record['sandboxes_started'].append(sid)
        return sid

    def execute(sid, command, *args, **kwargs):
        result = original_exec(sid, command, *args, **kwargs)
        is_verifier = len(record['sandboxes_started']) == 2 and sid == record['sandboxes_started'][1]
        if is_verifier and ' -m pytest ' in command:
            record['commands'].append({'command': command, 'exit_code': result.exit_code,
                'stdout_sha256': hashlib.sha256((result.stdout or '').encode()).hexdigest(),
                'tests': 0, 'skipped': 0, 'errors': 0, 'failures': 0, 'junit_observed': False})
        if is_verifier and command.startswith('cat /tmp/_swegemma_junit_') and record['commands']:
            body = result.stdout or ''
            record['junit_sha256'] = hashlib.sha256(body.encode()).hexdigest()
            try:
                tree = ET.fromstring(body)
                suites = [node for node in tree.iter('testsuite') if not list(node.iter('testsuite'))[1:]]
                if not suites:
                    raise ValueError('No JUnit suite')
                counts = {name: sum(int(node.get(name, '0')) for node in suites) for name in ('tests', 'skipped', 'errors', 'failures')}
                if any(value < 0 for value in counts.values()):
                    raise ValueError('Negative JUnit count')
                record['commands'][-1].update(counts, junit_observed=True)
            except (ET.ParseError, ValueError):
                record['commands'][-1]['junit_observed'] = False
        return result

    manager.start, manager.exec = start, execute
    try:
        yield record
    finally:
        for name, value in prior.items():
            if value is missing:
                delattr(manager, name)
            else:
                setattr(manager, name, value)


def save_attempt(root, destination, *, task, attempt, identity, collected):
    """Save failures too; a successful capture cannot overrule a failed test."""
    root, destination = Path(root).resolve(), Path(destination).resolve()
    if not destination.is_relative_to(root):
        raise ValueError('Attempt destination escapes evidence root')
    destination.mkdir(parents=True, exist_ok=False)
    result = collected['result']
    patch = (result.agent_patch or '').encode()
    patch_path = destination / 'agent.diff'
    patch_path.write_bytes(patch)
    observation = collected['verifier_observation']
    commands = observation['commands']
    error = result.error_message
    verification = {'resolved': bool(result.resolved), 'test_exit_code': result.test_exit_code,
                    'error_message': error, 'commands': commands, 'junit_sha256': observation['junit_sha256'],
                    'official_sources': collected['sources']}
    result_path = destination / 'result.json'
    result_path.write_text(json.dumps(verification, indent=2))
    tests = commands[0]['tests'] if len(commands) == 1 else 0
    clean = (len(observation['sandboxes_started']) == 2 and len(set(observation['sandboxes_started'])) == 2 and
             result.resolved is True and result.test_exit_code == 0 and not error and len(commands) == 1 and
             commands[0]['junit_observed'] and tests > commands[0]['skipped'] and
             commands[0]['errors'] == 0 and commands[0]['failures'] == 0)
    capture = collected['wire_capture']
    if clean and capture and capture['complete']:
        outcome = 'PASS'
    elif result.resolved:
        outcome = 'ERROR'  # An unproven pass must not sneak into training.
    elif 'timeout' in (error or '').lower():
        outcome = 'TIMEOUT'
    elif result.test_exit_code < 0:
        outcome = 'ERROR'
    else:
        outcome = 'FAIL'
    record = {'task': task, 'attempt': attempt, 'identity': identity, 'outcome': outcome,
              'agent_patch_path': str(patch_path.relative_to(root)), 'agent_patch_sha256': hashlib.sha256(patch).hexdigest(),
              'final_verification': {'path': str(result_path.relative_to(root)),
                  'sha256': hashlib.sha256(result_path.read_bytes()).hexdigest(), 'tests': tests,
                  'resolved': bool(result.resolved), 'test_exit_code': result.test_exit_code,
                  'agent_patch_sha256': hashlib.sha256(patch).hexdigest()},
              'wire_capture': capture, 'live_fidelity_verified': False, 'training_admission': False}
    (destination / 'attempt.json').write_text(json.dumps(record, indent=2))
    return record


def captured_runner(original, *, provider, check_compiled_identity, expected_source_sha256):
    if source_digest(original) != expected_source_sha256:
        raise ValueError('Official runner source changed')
    real_runner = original.__globals__['Runner']
    retry_plugin = original.__globals__['ModelRetryPlugin']
    box = {'runners': 0, 'bindings': 0, 'harness_retries': None}

    class BindBeforeFirstRequest:
        def __init__(self, **kwargs):
            if box['runners']:
                raise ValueError('One capture provider may serve only one episode')
            box['runners'] += 1
            self.agent = kwargs['app'].root_agent
            self.runner = real_runner(**kwargs)

        async def run_async(self, **kwargs):
            if not box['bindings']:
                await provider.bind_agent(self.agent, check_compiled_identity)
                box['bindings'] += 1
            async for event in self.runner.run_async(**kwargs):
                yield event

    def no_retry():
        plugin = retry_plugin(max_retries=0)
        box['harness_retries'] = plugin.max_retries
        return plugin

    return isolated_function(original, {'Runner': BindBeforeFirstRequest, 'ModelRetryPlugin': no_retry}), box


async def collect_task(evaluator, task, *, provider, check_compiled_identity,
                       expected_sources, admitted_metadata, attempt):
    """Run one admitted task through the unmodified official evaluate/verify flow.

The caller must validate pool exclusions, resource limits, the snapshot and the
prepared environment before decoding the task. The returned verifier result is
not by itself the richer saved test evidence required by training admission.
"""
    from swegemma.evaluate import Evaluator, verify_task
    from swegemma.harness.agent_runner import run_agent_sandbox
    if type(evaluator) is not Evaluator or evaluator.config.concurrency != 1:
        raise ValueError('Expected one fresh sequential official evaluator')
    if getattr(evaluator.evaluate_task, '__func__', None) is not Evaluator.evaluate_task:
        raise ValueError('Unexpected evaluator override')
    if type(attempt) is not int or attempt < 1:
        raise ValueError('An explicit positive attempt index is required')
    observed = {'runner': source_digest(run_agent_sandbox),
                'evaluator': source_digest(Evaluator.evaluate_task),
                'verifier': source_digest(verify_task)}
    if observed != expected_sources:
        raise ValueError('Official evaluator or verifier source changed')
    if any(getattr(task, key) != admitted_metadata[key] for key in ('instance_id', 'repo', 'base_commit')):
        raise ValueError('Task differs from its admitted metadata')
    if provider.bound or provider.active or provider.sealed:
        raise ValueError('Expected an unused capture provider')
    runner, counters = captured_runner(run_agent_sandbox, provider=provider,
        check_compiled_identity=check_compiled_identity, expected_source_sha256=observed['runner'])
    proxy = copy.copy(evaluator)

    async def run(self, task, snapshot_path, task_index, total_tasks, **kwargs):
        return await runner(self.docker, self.config, task, snapshot_path,
                            task_index=task_index, total_tasks=total_tasks, **kwargs)

    proxy._run_agent_sandbox = MethodType(run, proxy)
    result, finished, capture, error_kind = None, False, None, None
    with (provider.destination / 'episode-start.json').open('x') as out:
        json.dump({'task': task.instance_id, 'attempt': attempt, 'identity': provider.identity,
                   'sources': observed, 'state': 'STARTED'}, out, indent=2)
    try:
        with observe_final_verifier(proxy.docker) as observation:
            async with provider:
                result = await proxy.evaluate_task(task=task, task_index=1, total_tasks=1)
                finished = True
    except BaseException as exc:
        error_kind = type(exc).__name__
        raise
    finally:
        # Failed attempts get a durable incomplete receipt too. No vanishing acts.
        if provider.client.is_closed() and not provider.sealed:
            capture = provider.seal(task=task.instance_id, attempt=attempt, episode_finished=finished)
        with (provider.destination / 'episode-finish.json').open('x') as out:
            json.dump({'task': task.instance_id, 'attempt': attempt, 'state': 'RETURNED' if finished else 'ERROR',
                       'error_type': error_kind, 'wire_capture': capture, 'automatic_retry': False}, out, indent=2)
    return {'result': result, 'wire_capture': capture, 'sources': observed, 'binding_counters': counters,
            'verifier_observation': observation,
            'official_final_verification': 'Unmodified Evaluator.evaluate_task delegates to its official verify_task when a patch is available.',
            'live_fidelity_verified': False, 'training_admission': False}
