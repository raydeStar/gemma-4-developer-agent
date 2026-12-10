"""Compile the two frozen choices without calling a model or a tool."""
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

os.environ['OTEL_SDK_DISABLED'] = 'true'
os.environ['LITELLM_LOCAL_MODEL_COST_MAP'] = 'true'
os.environ['CUDA_VISIBLE_DEVICES'] = ''

from adk_submission import ModelRegistry, compile_submission
from google.adk.models.lite_llm import LiteLlm
from swegemma.config import build_submission_limits
from swegemma.tools import create_tools

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
plan = json.loads((HERE / 'timeout-fit-plan.json').read_text())
output = HERE / 'timeout-fit-compile.json'
assert not output.exists()
limits, generation = build_submission_limits()
registry = ModelRegistry()
alias = 'gemma-4-31b-it-qat-w4a16-ct'
registry.register(alias, LiteLlm(model='openai/' + alias, api_base='http://127.0.0.1:1/v1', api_key='unused-static-check'))
rows = []
for choice in plan['candidate_choices'].values():
    directory = ROOT / choice['directory']
    actual = {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in directory.rglob('*') if p.is_file()}
    assert actual == choice['members']
    agent = compile_submission(directory, create_tools(SimpleNamespace()), registry,
                               limits=limits, generation_constraints=generation)
    names = [getattr(t, 'name', type(t).__name__) for t in agent.tools]
    assert agent.name == 'swe_agent' and len(names) == 10
    assert 'SkillToolset' in names
    assert '28 tool calls, 5 minutes' in agent.instruction
    rows.append({'candidate': choice['directory'], 'members': actual, 'compiled': True,
                 'tools': names, 'model_calls': 0, 'tool_executions': 0})
with output.open('x') as stream:
    json.dump({'network': 'unshare -Urn', 'gpu_visible': False, 'rows': rows}, stream, indent=2)
print('Both budget choices compile. The clock may now judge them; the compiler cannot.')
