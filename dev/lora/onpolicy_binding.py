"""Freeze and recheck the compiled learner before attaching an on-policy client."""
import argparse
import asyncio
import hashlib
import inspect
import json
import os
from pathlib import Path
from types import SimpleNamespace
import zipfile

os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')


def sha(body):
    return hashlib.sha256(body).hexdigest()


async def compiled_identity(agent):
    from google.adk.agents import LlmAgent
    from google.adk.models.lite_llm import LiteLlm, _function_declaration_to_tool_param
    from google.adk.tools import FunctionTool
    forbidden = ('parent_agent', 'before_agent_callback', 'after_agent_callback', 'static_instruction',
                 'input_schema', 'output_schema', 'output_key', 'planner', 'code_executor',
                 'before_model_callback', 'after_model_callback', 'on_model_error_callback',
                 'before_tool_callback', 'after_tool_callback', 'on_tool_error_callback')
    if (type(agent) is not LlmAgent or type(agent.model) is not LiteLlm or agent.sub_agents
            or any(getattr(agent, key) is not None for key in forbidden)):
        raise ValueError('Unexpected learner graph or callbacks')
    args = dict(agent.model._additional_args)
    if any(key in args for key in ('client', 'llm_client', 'router', 'fallbacks')):
        raise ValueError('Fingerprint requires the fresh compiled learner')
    for key in ('api_key', 'api_base', 'base_url', 'headers', 'extra_headers'):
        args.pop(key, None)
    texts = {}
    for key in ('instruction', 'global_instruction', 'description'):
        value = getattr(agent, key)
        if not isinstance(value, str):
            raise ValueError('Dynamic instruction is not admitted')
        texts[key + '_sha256'] = sha(value.encode())
    schemas = []
    for tool in agent.tools:
        items = await tool.get_tools(None) if type(tool).__name__ == 'SkillToolset' else [tool]
        for item in items:
            wrapped = item if hasattr(item, '_get_declaration') else FunctionTool(item)
            declaration = wrapped._get_declaration()
            if declaration is not None:
                schemas.append(_function_declaration_to_tool_param(declaration))
    return {'name': agent.name, 'model': agent.model.model, **texts,
            'generation': agent.generate_content_config.model_dump(mode='json', exclude_none=True),
            'additional_args': args, 'include_contents': agent.include_contents,
            'disallow_transfer_to_parent': agent.disallow_transfer_to_parent,
            'disallow_transfer_to_peers': agent.disallow_transfer_to_peers,
            'tools': schemas}


def checker(expected):
    frozen = json.dumps(expected, sort_keys=True)
    async def check(agent):
        if json.dumps(await compiled_identity(agent), sort_keys=True) != frozen:
            raise ValueError('Compiled learner differs from its frozen binding')
    return check


def main():
    from adk_submission import ModelRegistry, compile_submission
    from adk_submission.discovery import discover_declared_models
    from google.adk.models.lite_llm import LiteLlm
    from swegemma.config import build_submission_limits
    from swegemma.tools import create_tools
    parser = argparse.ArgumentParser()
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--served-model-id', help='Optional exact planned Colab served path; remote identity still needs verification.')
    args = parser.parse_args()
    members = {}
    with zipfile.ZipFile(args.archive) as archive:
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            local = args.bundle / entry.filename
            assert local.resolve().is_relative_to(args.bundle.resolve())
            body = archive.read(entry)
            assert local.read_bytes() == body, 'Bundle differs from frozen archive'
            members[entry.filename] = sha(body)
    aliases = list(discover_declared_models(args.bundle))
    assert len(aliases) == 1
    served = args.served_model_id or aliases[0]
    if args.served_model_id:
        assert served == '/content/kaggle_input/models/google/gemma-4/other/' + aliases[0] + '/2', 'Served path differs from declared variant'
    registry = ModelRegistry()
    registry.register(aliases[0], LiteLlm(model='openai/' + served, api_base='http://127.0.0.1:1/v1', api_key='unused'))
    limits, generation = build_submission_limits()
    agent = compile_submission(submission_dir=args.bundle, tool_registry=create_tools(SimpleNamespace()),
                               model_registry=registry, limits=limits, generation_constraints=generation)
    identity = asyncio.run(compiled_identity(agent))
    asyncio.run(checker(identity)(agent))
    sources = {inspect.getmodule(item).__name__: sha(Path(inspect.getsourcefile(item)).read_bytes())
               for item in (ModelRegistry, compile_submission, LiteLlm, create_tools, build_submission_limits)}
    report = {'state': 'OFFLINE_COMPILED_BINDING_ONLY', 'bundle_archive_sha256': sha(args.archive.read_bytes()),
              'declared_model': aliases[0], 'served_model_id': served,
              'members': members, 'compiled': identity, 'compiler_source_hashes': sources,
              'model_calls': 0, 'tools_executed': 0, 'live_fidelity_verified': False,
              'next': 'Pass checker(report[compiled]) to OnPolicyProvider.bind_agent in the exact-engine collector.'}
    with args.out.open('x') as out:
        json.dump(report, out, indent=2)
    print(json.dumps({'state': report['state'], 'tools': len(identity['tools']), 'members': len(members), 'model_calls': 0}))


if __name__ == '__main__':
    main()
