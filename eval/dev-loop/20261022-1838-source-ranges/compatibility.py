"""CPU executable check of the released declarative competition surface."""
from cpu_guard import install
install()
import ast
from datetime import datetime, timezone
import inspect
import importlib.metadata as md
import tempfile
from pathlib import Path
import yaml
from pydantic import ValidationError
from adk_submission import compile_submission, ModelRegistry
from adk_submission.registry import CallbackRegistry
from adk_submission.schema import SandboxedAgentConfig
from adk_submission.errors import CallbackNotFoundError, ToolNotFoundError
from google.adk.models.base_llm import BaseLlm
from swegemma.harness import agent_runner
from common import OUT, save, sha


class NoInference(BaseLlm):
    model: str = 'cpu-compiler-only'

    async def generate_content_async(self, llm_request, stream=False):
        raise AssertionError('Compiler compatibility probe must never run inference')
        yield


def main():
    base = {'name': 'cpu_compatibility', 'model': 'gemma-4-31b-it-qat-w4a16-ct', 'instruction': 'CPU compilation only.'}
    models = ModelRegistry(); models.register(base['model'], NoInference())
    checks = []
    for field, value in [('plugins', ['bounded_source']), ('events_compaction_config', {'summarizer': 'bounded_source'}),
                         ('before_model_callback', {'code': 'bounded_source.refresh'})]:
        try:
            SandboxedAgentConfig.model_validate({**base, field: value})
            raise AssertionError('Unexpected accepted host-hook field')
        except ValidationError as exc:
            assert any(error['type'] == 'extra_forbidden' for error in exc.errors())
            checks.append({'probe': field, 'result': 'REJECTED_EXTRA_FIELD'})
    with tempfile.TemporaryDirectory(prefix='source-compat-cpu-') as td:
        folder = Path(td)
        # A bundled Python file must never be implicitly imported by the compiler.
        (folder/'agent.py').write_text("raise AssertionError('Unexpected participant Python import')\n")
        (folder/'agent.yaml').write_text(yaml.safe_dump(base))
        agent = compile_submission(folder, tool_registry={}, model_registry=models)
        checks.append({'probe': 'ordinary_declarative_config_with_python_file', 'result': 'COMPILES_WITHOUT_IMPORTING_PYTHON'})
        callback_config = {**base, 'before_model_callbacks': ['bounded_source.refresh']}
        (folder/'agent.yaml').write_text(yaml.safe_dump(callback_config))
        agent = compile_submission(folder, tool_registry={}, model_registry=models)
        assert not agent.before_model_callback
        checks.append({'probe': 'callback_name_no_host_registry', 'result': 'COMPILES_BUT_CALLBACK_IS_UNSET'})
        try:
            compile_submission(folder, tool_registry={}, model_registry=models, callback_registry=CallbackRegistry())
            raise AssertionError('Unregistered callback resolved unexpectedly')
        except CallbackNotFoundError:
            checks.append({'probe': 'callback_name_empty_host_registry', 'result': 'CALLBACK_NOT_FOUND'})
        (folder/'agent.yaml').write_text(yaml.safe_dump({**base, 'tools': ['bounded_source.refresh']}))
        try:
            compile_submission(folder, tool_registry={}, model_registry=models)
            raise AssertionError('Unregistered tool resolved unexpectedly')
        except ToolNotFoundError:
            checks.append({'probe': 'arbitrary_python_tool_name', 'result': 'TOOL_NOT_FOUND'})
    source = inspect.getsource(agent_runner)
    tree = ast.parse(source)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'compile_submission']
    assert len(calls) == 1
    keywords = [k.arg for k in calls[0].keywords]
    assert 'callback_registry' not in keywords
    checks.append({'probe': 'released_swegemma_compiler_call', 'result': 'NO_CALLBACK_REGISTRY_SUPPLIED', 'keywords': keywords})
    receipt = {'created_utc': datetime.now(timezone.utc).isoformat(), 'checks': checks, 'checks_passed': len(checks),
               'model_calls': 0, 'packages': {k: md.version(k) for k in ['swegemma', 'adk-submission', 'google-adk']},
               'official_doc_sha256': sha(OUT/'official-HARNESS_README.md'),
               'agent_runner_path': inspect.getfile(agent_runner), 'agent_runner_sha256': sha(inspect.getfile(agent_runner)),
               'direct_submission_compatibility': 'UNSUPPORTED_BY_DOCUMENTED_SURFACE_AND_PINNED_COMPILER',
               'limitation': 'Current official document plus pinned released runtime, not a hosted execution or organizer approval.',
               'supported_alternative': 'A skill/run_command can explicitly retrieve exact source in the sandbox, at normal tool cost. This is retrieval after compaction, not automatic source injection.'}
    save(OUT/'compatibility.json', receipt)
    print(f'{len(checks)} CPU compatibility checks passed. A YAML name is not a backstage pass.')


if __name__ == '__main__':
    main()
