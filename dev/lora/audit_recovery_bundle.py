"""Audit the actual archived bundle without a task, container, or model server.

Compilation and one scripted HTTPX response establish interface facts only.
No successful audit result is an admission to launch recovery collection.
"""
import os
os.environ.update(OTEL_SDK_DISABLED="true", LITELLM_LOCAL_MODEL_COST_MAP="true",
                  CUDA_VISIBLE_DEVICES="")

import asyncio
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import yaml
from adk_submission import compile_submission, ModelRegistry
from google.adk.models.lite_llm import LiteLlm, _function_declaration_to_tool_param
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import FunctionTool
from google.genai import types
from swegemma import context
from swegemma.config import build_submission_limits
from swegemma.harness import agent_runner
from swegemma.tools import base, create_tools, execution, workspace

from recovery_prepared_runtime import PreparedRuntime
from recovery_provider import RecoveryProvider
from test_recovery_wire import FixtureStream

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "eval/lora/recovery-review-20261012"
BUNDLE = ROOT / "submissions/bf-tools36"
ARCHIVE = ROOT / "eval/handoff-20261012/exact-engine-preparation"
MODEL = "gemma-4-31b-it-qat-w4a16-ct"
DESTINATION = BASE / "actual-bundle-audit-20261013"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def schemas(tools):
    result = []
    for tool in tools:
        wrapped = tool if isinstance(tool, FunctionTool) else FunctionTool(tool)
        result.append(_function_declaration_to_tool_param(wrapped._get_declaration()))
    return result


def compiler(registry, tools):
    limits, generation = build_submission_limits()
    return compile_submission(submission_dir=BUNDLE, tool_registry=tools,
                              model_registry=registry, limits=limits,
                              generation_constraints=generation)


async def serialize_actual_agent(agent, destination):
    """Run the compiled ADK agent against one explicit fake response."""
    calls = []
    async def handler(request):
        calls.append(request.content)
        body = {
            "id": "synthetic-actual-bundle-response", "object": "chat.completion",
            "created": 0, "model": MODEL, "prompt_token_ids": [1, 2, 3],
            "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
            "choices": [{"index": 0, "finish_reason": "stop", "token_ids": [4, 5],
                         "message": {"role": "assistant", "content": "Synthetic check complete."}}],
        }
        return httpx.Response(200, stream=FixtureStream(encode(body)),
                              headers={"Content-Type": "application/json"})

    async def unexpected_capture(evidence):
        raise AssertionError("No recovery event belongs in this serialization fixture")

    async with RecoveryProvider(endpoint="http://fixture.invalid/v1/chat/completions",
            model="openai/" + MODEL, api_key="UNUSED_SYNTHETIC_KEY",
            destination=destination / "wire", timeout_seconds=30,
            inner_transport=httpx.MockTransport(handler)) as provider:
        provider.bind_capture(unexpected_capture)
        agent = provider.bind_agent(agent)
        sessions = InMemorySessionService()
        await sessions.create_session(app_name="actual_bundle_cpu", user_id="fixture",
                                      session_id="fixture")
        runner = Runner(agent=agent, app_name="actual_bundle_cpu", session_service=sessions)
        events = [event async for event in runner.run_async(user_id="fixture",
            session_id="fixture", new_message=types.Content(role="user",
                parts=[types.Part(text="Synthetic serialization check; no repository task.")]))]
    if len(calls) != 1 or not provider.client.is_closed():
        raise AssertionError("Serialization must issue exactly one mock request and close")
    payload = json.loads(calls[0])
    if any(part.function_call for event in events if event.content
           for part in (event.content.parts or [])):
        raise AssertionError("This fixture may not execute tools")
    return payload


def main():
    DESTINATION.mkdir(exist_ok=False)
    bindings = {}
    def bind(path, expected=None):
        value = sha(path)
        if expected is not None and value != expected:
            raise ValueError("Frozen source changed: " + str(Path(path).relative_to(ROOT)))
        bindings[str(Path(path).relative_to(ROOT))] = value
        return value

    prior_path = BASE / "initial-image-check-20261012.json"
    bind(prior_path)
    prior = json.loads(prior_path.read_bytes())
    for name, expected in prior["source_hashes"].items():
        bind(ROOT / name, expected)
    installed = dict(prior["installed_source_identities"])
    for name, identity in installed.items():
        if sha(importlib.import_module(name).__file__) != identity["sha256"]:
            raise ValueError("Installed runtime identity changed: " + name)

    plan_path = ARCHIVE / "lora-v9-plan.json"
    bind(plan_path)
    plan = json.loads(plan_path.read_bytes())
    # Five members bind the current directory to the pre-outcome v9 archive.
    member_hashes = {}
    actual_members = {str(p.relative_to(BUNDLE)).replace("\\", "/")
                      for p in BUNDLE.rglob("*") if p.is_file()}
    archived_members = {key.removeprefix("bf-tools36__").replace("-SLASH-", "/"): value
                        for key, value in plan["code_member_sha256"].items()
                        if key.startswith("bf-tools36__")}
    if actual_members != set(archived_members):
        raise ValueError("Bundle member set differs from the frozen archive")
    for relative, expected in archived_members.items():
        member_hashes[relative] = bind(BUNDLE / relative, expected)
        archived = ARCHIVE / "dataset" / ("bf-tools36__" + relative.replace("/", "-SLASH-"))
        bind(archived, expected)

    declaration = yaml.safe_load((BUNDLE / "agent.yaml").read_text().replace(
        "!include ", ""))
    limits = yaml.safe_load((BUNDLE / "eval_config.yaml").read_text())["evaluation"]
    sampling = yaml.safe_load((BUNDLE / "configs/sampling.yaml").read_text())
    registry = ModelRegistry()
    registry.register(MODEL, LiteLlm(model="openai/" + MODEL))
    full_tools = create_tools(SimpleNamespace())
    required_names = declaration["tools"]
    if set(full_tools) != set(required_names):
        raise AssertionError("The actual bundle and installed registry differ")

    sources = {module.__name__: sha(module.__file__)
               for module in (agent_runner, context, workspace, execution, base)}
    manager = SimpleNamespace(root="/synthetic/repository", task_id="synthetic_bundle",
                              base_commit="a" * 40)
    runtime = PreparedRuntime(manager, expected_sources=sources)
    bound = runtime.bind_runner(agent_runner.run_agent_sandbox,
        SimpleNamespace(enable_sandbox_testing=True),
        SimpleNamespace(instance_id=manager.task_id, base_commit=manager.base_commit))
    # Obtain declarations only. No start, setup, command, or tool is executed.
    runtime.setup_steps = list(runtime.SETUP)
    prepared_tools = bound.__globals__["SwegemmaContext"].create_tools(SimpleNamespace())
    try:
        compiler(registry, prepared_tools)
    except Exception as exc:
        prepared_compile = {"succeeded": False, "error_type": type(exc).__name__,
                            "message": str(exc)}
    else:
        raise AssertionError("A six-tool registry unexpectedly compiled the nine-tool bundle")
    missing = sorted(set(required_names) - set(prepared_tools))
    if missing != ["get_code_neighbors", "get_code_subgraph", "search_similar_code"]:
        raise AssertionError("Unexpected prepared-runtime compatibility gap")

    agent = compiler(registry, full_tools)
    full_schemas = schemas(agent.tools)
    prepared_schemas = schemas(prepared_tools.values())
    by_name = {x["function"]["name"]: x for x in full_schemas}
    differences = [x["function"]["name"] for x in prepared_schemas
                   if x != by_name[x["function"]["name"]]]
    (DESTINATION / "official-tools.json").write_bytes(encode(full_schemas))
    (DESTINATION / "prepared-tools.json").write_bytes(encode(prepared_schemas))
    with patch.object(socket.socket, "connect", side_effect=AssertionError("Network forbidden")), \
         patch.object(socket.socket, "connect_ex", side_effect=AssertionError("Network forbidden")), \
         patch.object(httpx.AsyncHTTPTransport, "handle_async_request",
                      side_effect=AssertionError("Real HTTP transport forbidden")):
        payload = asyncio.run(serialize_actual_agent(agent, DESTINATION))
    (DESTINATION / "serialized-request.json").write_bytes(encode(payload))
    wire_names = [item["function"]["name"] for item in payload["tools"]]
    if wire_names != required_names or payload["model"] != MODEL:
        raise AssertionError("Compiled request changed the model or declared tools")
    if (payload.get("temperature") != sampling["temperature"]
            or payload.get("top_p") != sampling["top_p"]
            or payload.get("max_tokens", payload.get("max_completion_tokens"))
            != sampling["max_output_tokens"]):
        raise AssertionError("Sampling differs at the provider boundary")
    if not payload.get("return_token_ids") or payload.get("stream", False):
        raise AssertionError("Evidence transport flags changed")
    if payload["tools"] != full_schemas:
        raise AssertionError("Compiled tool declarations differ from serialized schemas")
    (DESTINATION / "prepared-compile-failure.json").write_bytes(encode(prepared_compile))
    for name in ("swegemma.tools", "swegemma.tools.graph", "swegemma.graph",
                 "swegemma.graph.embedding_utils", "swegemma.cli", "adk_submission",
                 "google.adk.models.lite_llm"):
        module = importlib.import_module(name)
        installed[name] = {"path": module.__file__, "sha256": sha(module.__file__)}
    bind(Path(__file__))
    for path in DESTINATION.rglob("*"):
        if path.is_file():
            bind(path)
    result = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "ACTUAL_BUNDLE_COMPATIBILITY_GAP_CONFIRMED_CPU_ONLY",
        "frozen_bundle_members_matched": member_hashes,
        "installed_registry_compile_succeeded": True,
        "prepared_runtime_compile": prepared_compile,
        "missing_prepared_tools": missing,
        "shared_tool_schema_differences": differences,
        "actual_declared_tools": required_names, "bundle_evaluation_settings": limits,
        "bundle_sampling_settings": sampling,
        "wire_sampling_settings": {k: v for k, v in payload.items()
                                  if k not in ("messages", "tools")},
        "scripted_provider_requests": 1, "executed_tools": 0,
        "prior_workspace_bindings_reverified": len(prior["source_hashes"]),
        "prior_installed_bindings_reverified": len(prior["installed_source_identities"]),
        "findings": [
            "The unchanged nine-tool bundle compiles through the installed compiler.",
            "The prepared six-tool runtime does not compile that bundle.",
            "Graph tools consult host-side JSON/NPZ files and in-process graph/embedding caches.",
            "The current Docker capsule does not bind those host-side lookup candidates or cache state.",
            "Prompt discouragement of graph calls cannot remove declared tools or waive their state.",
            "The older schema-export helper imports an unavailable swegemma.models.registry module in this runtime.",
        ],
        "limits": [
            "The one provider response and its token IDs are scripted, not model or tokenizer evidence.",
            "This check uses the actual compiled ADK agent, not the prepared sandbox loop or a restored continuation.",
            "No graph query or graph asset was opened, changed, or admitted.",
            "Thinking settings on a live server still require engine-side verification.",
            "Fixing the interface alone will not establish full graph-state restoration.",
        ],
        "required_next_work": [
            "Add the real installed graph factories without changing the frozen bundle.",
            "Bind host graph/embedding lookup candidates, absence, selected bytes and cache behavior across capture/restore.",
            "Integrate independent final patch verification against a fresh evaluator environment.",
            "Bind the prospective bundle, engine, teacher, cost cap and five unresolved environment decisions before launch.",
        ],
        "environment_tasks_ready": 11, "frozen_environment_tasks": 16, "ready_repositories": 7,
        "real_task_tests": 0, "real_containers": 0, "model_calls": 0, "paid_calls": 0,
        "gpu_calls": 0, "new_training_admissions": 0, "collection_launchable": False,
        "owner_gpu_hold": "Active", "installed_source_identities": installed,
        "source_hashes": bindings,
    }
    (DESTINATION / "receipt.json").write_bytes(encode(result))
    print(json.dumps({k: result[k] for k in ("state", "missing_prepared_tools",
        "shared_tool_schema_differences", "bundle_evaluation_settings",
        "wire_sampling_settings", "collection_launchable")}, indent=2))


if __name__ == "__main__":
    main()
