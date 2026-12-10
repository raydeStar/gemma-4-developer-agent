"""Construct and bind the unchanged bf-tools36 learner before any episode.

Compilation here creates declarations only. No tool, sandbox or model is run.
Provider wrappers recheck the actual compiled agent before attaching transport.
"""
from dataclasses import asdict
import inspect
from pathlib import Path
from types import SimpleNamespace

from adk_submission import ModelRegistry, compile_submission
from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm, _function_declaration_to_tool_param
from google.adk.tools import FunctionTool
from swegemma.config import EvalConfig, build_submission_limits
from swegemma.tools import create_tools

from recovery_container_capsule import digest, encode
from recovery_continuation import ContinuationProvider
from recovery_episode import configuration
from recovery_provider import RecoveryProvider

ROOT = Path(__file__).resolve().parents[2]
ALIAS = "gemma-4-31b-it-qat-w4a16-ct"
MODEL = "openai/" + ALIAS
MEMBERS = {
    "DERIVED_FROM.md": "8e3ca27c00defcd0111b6e0221912fa0fd8903a3d1ab85bf6c5664c2ac57b363",
    "agent.yaml": "680799291cc7d156d06fb7bfb5577f683ccc0d555b00e8ddb662d577f9bfa5e4",
    "configs/sampling.yaml": "571a934e89911734927533f1d36cbcc7b8d493592febe63b217e911cf7ed4926",
    "eval_config.yaml": "3e89e9c6cf3f7c3620b37eba728de2d0055439d69a09aa5fa0ec7d2678297aae",
    "prompts/system.md": "a3902c80dc1fb44a6b0c7bde394b2ecfe998f90ad3f7360fd52797d2d5cd2d80",
}
GENERATION = {"temperature": 0.2, "top_p": 0.95, "max_output_tokens": 8192,
              "thinking_config": {"include_thoughts": True, "thinking_budget": 4096}}
EXTRA = {"extra_body": {"chat_template_kwargs": {"enable_thinking": True}, "thinking_token_budget": 4096}}
FORBIDDEN = (
    "parent_agent", "before_agent_callback", "after_agent_callback", "static_instruction",
    "input_schema", "output_schema", "output_key", "planner", "code_executor",
    "before_model_callback", "after_model_callback", "on_model_error_callback",
    "before_tool_callback", "after_tool_callback", "on_tool_error_callback",
)


def make_config(destination, *, graph_dir, embeddings_dir, bundle=None):
    destination = Path(destination)
    registry = ModelRegistry()
    registry.register(ALIAS, LiteLlm(model=MODEL))
    limits, generation = build_submission_limits()
    return EvalConfig(tasks_path=destination/"never-read-task-list.jsonl",
        snapshots_dir=destination/"never-extracted-snapshots", results_dir=destination/"harness",
        submission_dir=Path(bundle) if bundle else ROOT/"submissions/bf-tools36",
        models=registry, sandbox="subprocess", timeout_seconds=240, max_tool_calls=36,
        max_turns=80, max_time_minutes=8, display_mode="quiet", graph_dir=str(graph_dir),
        embeddings_dir=str(embeddings_dir), limits=limits, generation_constraints=generation)


def check_registry(config):
    registry = config.models
    if type(registry) is not ModelRegistry or registry.list_available() != [ALIAS]:
        raise ValueError("Exactly the base learner alias is required")
    model = registry.get(ALIAS)
    if type(model) is not LiteLlm or model.model != MODEL or model._additional_args:
        raise ValueError("Model registry overrides or preattached clients are not admitted")


def agent_identity(agent):
    if (type(agent) is not LlmAgent or agent.sub_agents
            or any(getattr(agent, name) is not None for name in FORBIDDEN)
            or any(not isinstance(getattr(agent, name), str) for name in
                   ("instruction", "global_instruction", "description"))
            or type(agent.model) is not LiteLlm or agent.model.model != MODEL
            or agent.model._additional_args != EXTRA):
        raise ValueError("Compiled learner structure or model overrides changed")
    generation = agent.generate_content_config.model_dump(mode="json", exclude_none=True)
    if generation != GENERATION:
        raise ValueError("Compiled learner sampling/thinking settings changed")
    schemas = []
    for tool in agent.tools:
        wrapped = tool if isinstance(tool, FunctionTool) else FunctionTool(tool)
        schemas.append(_function_declaration_to_tool_param(wrapped._get_declaration()))
    return {"name": agent.name, "model": agent.model.model,
        "instruction_sha256": digest(agent.instruction.encode()),
        "global_instruction_sha256": digest(agent.global_instruction.encode()),
        "description_sha256": digest(agent.description.encode()),
        "generation": generation, "additional_args": agent.model._additional_args,
        "include_contents": agent.include_contents,
        "disallow_transfer_to_parent": agent.disallow_transfer_to_parent,
        "disallow_transfer_to_peers": agent.disallow_transfer_to_peers,
        "tools": schemas}


def learner_binding(config):
    check_registry(config)
    settings = configuration(config)
    if settings["submission"] != MEMBERS:
        raise ValueError("Learner bundle differs from the frozen five-member archive")
    agent = compile_submission(submission_dir=config.submission_dir, tool_registry=create_tools(SimpleNamespace()),
        model_registry=config.models, limits=config.limits, generation_constraints=config.generation_constraints)
    compiled = agent_identity(agent)
    check_registry(config)  # The compiler must leave the caller's registry fresh.
    modules = (compile_submission, ModelRegistry, ModelRegistry.__mro__[1], LiteLlm,
               LlmAgent, FunctionTool, EvalConfig, build_submission_limits, create_tools)
    sources = {inspect.getmodule(item).__name__: digest(Path(inspect.getsourcefile(item)).read_bytes())
               for item in modules}
    return {"configuration": settings, "compiled_agent": compiled,
            "compiler_and_model_sources": sources, "model_registry": {"alias": ALIAS, "model": MODEL, "overrides": {}},
            "tools_executed": 0, "model_calls": 0, "live_fidelity_verified": False}


def check_compiled_agent(agent, expected):
    if agent_identity(agent) != expected:
        raise ValueError("Actual compiled agent differs from the pre-episode binding")


def bound_provider_types(expected):
    """Return provider classes closed over the immutable expected JSON bytes."""
    import json
    frozen = encode(expected)
    class BoundRecoveryProvider(RecoveryProvider):
        def bind_agent(self, agent):
            check_compiled_agent(agent, json.loads(frozen))
            return super().bind_agent(agent)
    class BoundContinuationProvider(ContinuationProvider):
        def bind_agent(self, agent):
            check_compiled_agent(agent, json.loads(frozen))
            return super().bind_agent(agent)
    return BoundRecoveryProvider, BoundContinuationProvider
