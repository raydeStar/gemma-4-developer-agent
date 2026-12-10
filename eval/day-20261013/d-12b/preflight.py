"""Offline compile: only the model alias may differ from the sealed 31B control."""
import hashlib
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')
sys.path.insert(0, str(ROOT / 'dev/lora'))
from export_tool_schemas import declarations


def main():
    from adk_submission import ModelRegistry, compile_submission
    from adk_submission.discovery import discover_declared_models
    from google.adk.models.lite_llm import LiteLlm, _function_declaration_to_tool_param
    from swegemma.config import build_submission_limits
    from swegemma.tools import create_tools
    plan = json.loads((HERE / 'plan.json').read_text())
    bundle = HERE / plan['config']['bundles'][0]
    bundle.mkdir(exist_ok=False)
    for name, entry in plan['derivation'].items():
        source = HERE / 'dataset' / (bundle.name + '__' + name.replace('/', '-SLASH-'))
        assert hashlib.sha256(source.read_bytes()).hexdigest() == entry['candidate']
        path = bundle / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(source.read_bytes())
    schemas = []
    for path in [ROOT / 'submissions/v4-editguard', bundle]:
        aliases = list(discover_declared_models(path))
        assert len(aliases) == 1
        registry = ModelRegistry()
        registry.register(aliases[0], LiteLlm(model='openai/' + aliases[0], api_base='http://127.0.0.1:1/v1', api_key='unused'))
        limits, generation = build_submission_limits()
        agent = compile_submission(submission_dir=path, tool_registry=create_tools(SimpleNamespace()),
                                   model_registry=registry, limits=limits, generation_constraints=generation)
        schemas.append([_function_declaration_to_tool_param(d) for d in declarations(agent)])
    assert schemas[0] == schemas[1]
    (HERE / 'tools.json').write_text(json.dumps(schemas[1], indent=2))
    report = {'state': 'OFFLINE_PREFLIGHT_PASSED', 'model_calls': 0, 'compiled_arms': 2,
              'tool_count': len(schemas[1]), 'exact_tool_schemas_equal': True,
              'agent_yaml_change': 'model alias only', 'other_members_unchanged': True,
              'launch_sha256': hashlib.sha256((HERE / 'dataset/launch.py').read_bytes()).hexdigest(),
              'plan_sha256': hashlib.sha256((HERE / 'plan.json').read_bytes()).hexdigest()}
    assert report['launch_sha256'] == plan['launch_sha256']
    (HERE / 'preflight.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == '__main__': main()
