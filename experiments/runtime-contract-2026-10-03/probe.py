"""Actual official bridge/ADK/harness paths with synthetic model and sandbox.

Run one profile per fresh process. No TCP, model server, subprocess tool or task.
The imaginary sandbox has impeccable housekeeping: it cannot execute anything.
"""
from __future__ import annotations

import argparse
import asyncio
import copy
import dataclasses
import hashlib
import importlib.metadata
import inspect
import json
import logging
import os
import socket
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--profile", choices=("archived", "v28"), required=True)
parser.add_argument("--receipt", required=True)
args = parser.parse_args()
wheel_dir = ROOT / "official/wheelhouse" if args.profile == "archived" else HERE / "wheels-v28"
bridge_version = "0.2.11" if args.profile == "archived" else "0.2.12"
profile_wheels = [wheel_dir / f"adk_submission-{bridge_version}-py3-none-any.whl",
                  wheel_dir / "swegemma-0.2.7-py3-none-any.whl"]
sys.path[:0] = [str(path) for path in profile_wheels]
sys.dont_write_bytecode = True
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["DO_NOT_TRACK"] = "1"
logging.basicConfig(level=logging.ERROR)

blocked_operations = []
original_connect = socket.socket.connect


def guarded_connect(sock, address):
    if sock.family in (socket.AF_INET, socket.AF_INET6):
        blocked_operations.append({"kind": "tcp", "address": str(address)})
        raise RuntimeError("Synthetic probe forbids TCP")
    return original_connect(sock, address)


class ForbiddenPopen(subprocess.Popen):
    def __init__(self, *a, **kw):
        blocked_operations.append({"kind": "subprocess"})
        raise RuntimeError("Synthetic sandbox forbids command execution")


socket.socket.connect = guarded_connect
subprocess.Popen = ForbiddenPopen

from adk_submission import ModelRegistry, compile_submission
from adk_submission.resolvers import generation
from google.adk.agents import LlmAgent
from google.adk.apps._configs import EventsCompactionConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.models import lite_llm
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import PrivateAttr
from swegemma.budget import EvaluationBudget
from swegemma.config import EvalConfig, build_submission_limits
from swegemma.context import SwegemmaContext
from swegemma.harness import agent_runner

MODEL = "gemma-4-31b-it-qat-w4a16-ct"
PATCH_TEXT = "diff --git a/toy.py b/toy.py\n--- a/toy.py\n+++ b/toy.py\n@@ -1 +1 @@\n-old\n+synthetic\n"
TOY_TEXT = "first\nsecond\nthird\n"
cases = []
request_capture = {}


def safe_dump(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return safe_dump(dataclasses.asdict(value))
    if isinstance(value, dict):
        return {str(k): safe_dump(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [safe_dump(v) for v in value]
    return value


async def record(name, boundary, fn, predicate):
    try:
        observed = fn()
        if inspect.isawaitable(observed):
            observed = await observed
        passed = bool(predicate(observed))
        cases.append({"id": name, "boundary": boundary, "status": "PASS" if passed else "FAIL",
                      "observed": safe_dump(observed)})
    except Exception as exc:
        cases.append({"id": name, "boundary": boundary, "status": "ERROR",
                      "exception": f"{type(exc).__name__}: {exc}"})


class ScriptedModel(BaseLlm):
    _script: list = PrivateAttr(default_factory=list)
    _requests: list = PrivateAttr(default_factory=list)
    _calls: int = PrivateAttr(default=0)
    _capture_key: str = PrivateAttr(default="standalone")

    def __init__(self, script, model=MODEL):
        super().__init__(model=model)
        self._script = script

    async def generate_content_async(self, llm_request, stream=False):
        self._requests.append(safe_dump(llm_request.contents))
        request_capture.setdefault(self._capture_key, []).append(safe_dump(llm_request.contents))
        index = self._calls
        self._calls += 1
        item = self._script[index] if index < len(self._script) else {"text": "synthetic-final KEEP_MARKER"}
        if "call" in item:
            parts = [types.Part(function_call=types.FunctionCall(
                name=item["call"], args=item.get("args", {}), id=f"fixture-{self._calls}"))]
        else:
            parts = [types.Part(text=item["text"])]
        yield LlmResponse(content=types.Content(role="model", parts=parts),
                          partial=False, turn_complete=True,
                          usage_metadata=types.GenerateContentResponseUsageMetadata(
                              prompt_token_count=50, candidates_token_count=3, total_token_count=53))


class FakeManager:
    def __init__(self):
        self.commands = []

    def get_sandbox(self, sandbox_id):
        return self

    def exec(self, *a, **kw):
        command = a[-1] if a else kw.get("command", "")
        self.commands.append(str(command))
        stdout = PATCH_TEXT if "git diff" in str(command) else TOY_TEXT if "cat " in str(command) else ""
        return SimpleNamespace(stdout=stdout, stderr="", exit_code=0)

    async def exec_async(self, *a, **kw):
        return self.exec(*a, **kw)

    def copy_from(self, sandbox_id, source_path, local_path):
        # No container exists; the butler supplies only the declared toy text.
        Path(local_path).write_text(TOY_TEXT, encoding="utf-8")


def model_registry(model):
    registry = ModelRegistry()
    registry.register(MODEL, model)
    return registry


def compile_b00():
    ctx = SwegemmaContext(task_id="synthetic-contract", repo="synthetic/toy")
    limits, constraints = build_submission_limits()
    agent = compile_submission(ROOT / "submissions/e0-neutral", tool_registry=ctx.create_tools(),
                               model_registry=model_registry(ScriptedModel([])), limits=limits,
                               generation_constraints=constraints)
    return {"model": agent.model.model, "tools": [tool.__name__ if hasattr(tool, "__name__") else tool.name
                                                   for tool in agent.tools],
            "generation": safe_dump(agent.generate_content_config),
            "instruction": agent.instruction}


def thinking(cfg):
    model = SimpleNamespace(_additional_args={"extra_body": {"sentinel": "unchanged"}})
    before = copy.deepcopy(model._additional_args)
    result = generation.apply_thinking_config_to_model(model, {"thinking_config": cfg})
    return {"args": result._additional_args, "input_unchanged": model._additional_args == before,
            "cloned": result is not model}


async def reasoning_conversion(with_tool):
    import litellm
    message = {"role": "assistant", "content": "visible-answer" if not with_tool else None,
               "reasoning_content": "reasoning-marker"}
    if with_tool:
        message["tool_calls"] = [{"id": "fixture-call", "type": "function",
                                  "function": {"name": "read_file", "arguments": '{"filepath":"toy.py"}'}}]
    response = litellm.ModelResponse(choices=[{"index": 0, "message": message,
                                              "finish_reason": "tool_calls" if with_tool else "stop"}])
    converted = lite_llm._model_response_to_generate_content_response(response)
    content = converted.content
    serialized = await lite_llm._content_to_message_param(content, provider="openai", model="openai/synthetic")
    return {"parts": safe_dump(content.parts), "outgoing": safe_dump(serialized)}


async def completion_schema():
    request = __import__("google.adk.models.llm_request", fromlist=["LlmRequest"]).LlmRequest(
        model="openai/synthetic", config=types.GenerateContentConfig(seed=17),
        contents=[types.Content(role="model", parts=[types.Part(text="reasoning-marker", thought=True),
                  types.Part(function_call=types.FunctionCall(name="read_file", args={"filepath": "toy.py"}, id="c1"))]),
                  types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
                      name="read_file", id="c1", response={"status": "ok", "content": TOY_TEXT}))])])
    result = await lite_llm._get_completion_inputs(request, "openai/synthetic")
    schema = lite_llm._schema_to_dict(types.Schema(any_of=[types.Schema(type=types.Type.INTEGER),
                                                          types.Schema(type=types.Type.NULL)]))
    return {"messages": safe_dump(result[0]), "generation_parameters": safe_dump(result[3]),
            "nullable_schema": safe_dump(schema)}


async def harness(script, *, case, tool_calls=60, turns=40, compaction=False):
    manager = FakeManager()
    model = ScriptedModel(script)
    model._capture_key = case
    summary_model = ScriptedModel([{"text": "summary KEEP_MARKER; toy.py inspected; continue tools"}] * 20)
    summary_model._capture_key = f"{case}:summary"
    logs = HERE / "synthetic-logs" / args.profile / Path(args.receipt).stem / case
    logs.mkdir(parents=True, exist_ok=True)
    config = EvalConfig(tasks_path=logs / "unused", snapshots_dir=logs, results_dir=logs,
                        submission_dir=ROOT / "submissions/e0-neutral", models=model_registry(model),
                        graph_dir=None, embeddings_dir=None, display_mode="quiet",
                        budget=EvaluationBudget(time_minutes=1, tool_calls=tool_calls, turns=turns))
    if compaction:
        config.events_compaction_config = EventsCompactionConfig(
            compaction_interval=2, overlap_size=1, token_threshold=30, event_retention_size=1,
            summarizer=LlmEventSummarizer(llm=summary_model))
    task = SimpleNamespace(instance_id=f"synthetic_{case}", repo="synthetic/toy",
                           problem_statement="Inspect toy.py, preserve KEEP_MARKER and submit the synthetic patch.",
                           hints_text="", base_commit="synthetic")
    ctx = SwegemmaContext(docker_manager=manager, container_id="imaginary", task=task,
                         budget=config.budget, harness=config.harness, graph_dir=None, embeddings_dir=None)
    async def sandbox_exec_stub(docker, sandbox_id, command, **kw):
        return manager.exec(sandbox_id, command, **kw)
    setup_names = ["setup_container_wheels", "extract_snapshot", "setup_git_exclude",
                   "install_editable_package", "install_test_dependencies", "setup_workspace_test_config",
                   "setup_baseline_commit", "disable_test_runners_in_sandbox"]
    from contextlib import ExitStack
    with ExitStack() as stack:
        for name in setup_names:
            stack.enter_context(patch.object(agent_runner, name, lambda *a, **kw: None))
        stack.enter_context(patch.object(agent_runner, "sandbox_start", AsyncMock(return_value="imaginary")))
        stop = stack.enter_context(patch.object(agent_runner, "sandbox_stop", AsyncMock()))
        stack.enter_context(patch.object(agent_runner, "sandbox_exec", sandbox_exec_stub))
        patch_text, error, trace = await agent_runner.run_agent_sandbox(
            manager, config, task, logs / "never-opened-snapshot", context=ctx)
        # Compilation clones the fake model, so find counts through trace/context.
        events = trace.entries
        return {"returned_patch": patch_text, "error": error,
                "context_patch": ctx.submitted_patch, "patch_submitted": ctx.patch_submitted,
                "tool_calls_used": ctx.tool_calls_used, "counted_llm_calls": ctx.llm_calls_used,
                "sandbox_stop_calls": stop.await_count, "trace": safe_dump(events),
                "simulated_commands": manager.commands,
                "summary_calls": summary_model._calls,
                "model_requests": request_capture.get(case, []),
                "summary_requests": request_capture.get(f"{case}:summary", [])}


def file_response_has_content(result, expected):
    for entry in result["trace"]:
        if entry.get("event_type") == "tool_response" and entry.get("tool_name") == "read_file":
            payload = json.loads(entry["tool_result"])
            if payload.get("content") == expected:
                return True
    return False


async def main():
    expected_tools = ["run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch"]
    await record("compile_b00", "Actual compiler, fake registered model, unchanged YAML", compile_b00,
                 lambda r: r["model"] == MODEL and r["tools"] == expected_tools
                 and r["generation"]["max_output_tokens"] == 16384
                 and r["generation"]["thinking_config"]["include_thoughts"] is True)
    await record("thinking_enabled_no_mutation", "Actual bridge function, plain cloned model",
                 lambda: thinking({"include_thoughts": True}),
                 lambda r: r["input_unchanged"] and r["cloned"]
                 and r["args"]["extra_body"]["chat_template_kwargs"]["enable_thinking"] is True)
    await record("thinking_disabled", "Actual bridge function",
                 lambda: thinking({"include_thoughts": False}),
                 lambda r: r["args"]["extra_body"]["chat_template_kwargs"]["enable_thinking"] is False)
    await record("numeric_thinking_budget", "Actual bridge forwards a positive budget",
                 lambda: thinking({"thinking_budget": 4096}),
                 lambda r: r["args"].get("extra_body", {}).get("thinking_token_budget") == 4096)
    await record("private_thought_semantics", "Positive budget with thoughts hidden should still generate",
                 lambda: thinking({"thinking_budget": 4096, "include_thoughts": False}),
                 lambda r: r["args"].get("extra_body", {}).get("chat_template_kwargs", {}).get("enable_thinking") is True)
    await record("reasoning_text_roundtrip", "Actual ADK response/request conversion, synthetic completion",
                 lambda: reasoning_conversion(False),
                 lambda r: any(p.get("thought") and p.get("text") == "reasoning-marker" for p in r["parts"])
                 and r["outgoing"].get("reasoning") == "reasoning-marker"
                 and r["outgoing"].get("content") == "visible-answer")
    await record("reasoning_tool_roundtrip", "Actual conversion retains call ID/args and thought alias",
                 lambda: reasoning_conversion(True),
                 lambda r: any(p.get("function_call", {}).get("id") == "fixture-call" for p in r["parts"])
                 and r["outgoing"].get("reasoning") == "reasoning-marker"
                 and json.loads(r["outgoing"]["tool_calls"][0]["function"]["arguments"]) == {"filepath": "toy.py"})
    await record("completion_inputs_and_nullable_schema", "Actual ADK completion-input/schema serialization",
                 completion_schema,
                 lambda r: r["nullable_schema"].get("type") == "integer"
                 and r["nullable_schema"].get("nullable") is True
                 and r["generation_parameters"].get("seed") == 17
                 and any(m.get("reasoning") == "reasoning-marker" for m in r["messages"]))
    normal = [{"call": "read_file", "args": {"filepath": "toy.py", "start_line": 1, "end_line": 2}},
              {"call": "submit_patch"}, {"text": "completed KEEP_MARKER"}]
    await record("normal_tool_and_patch", "Full public harness + actual ADK, fake model/sandbox",
                 lambda: harness(normal, case="normal"),
                 lambda r: r["returned_patch"] == PATCH_TEXT and r["error"] is None and r["sandbox_stop_calls"] == 1)
    string_int = [{"call": "read_file", "args": {"filepath": "toy.py", "start_line": "1", "end_line": "2"}},
                  {"call": "submit_patch"}, {"text": "completed"}]
    await record("numeric_string_tool_argument", "Actual ADK tool dispatch and official read_file wrapper",
                 lambda: harness(string_int, case="numeric_string"),
                 lambda r: r["error"] is None and file_response_has_content(r, "first\nsecond"))
    malformed = [{"call": "read_file", "args": {"filepath": "toy.py", "start_line": "oops"}},
                 {"call": "submit_patch"}, {"text": "completed"}]
    await record("malformed_optional_argument_recovers", "Actual tool validation; error followed by successful submit",
                 lambda: harness(malformed, case="malformed"),
                 lambda r: r["error"] is None and r["returned_patch"] == PATCH_TEXT
                 and "FileReadError" in json.dumps(r["trace"]))
    missing = [{"call": "read_file", "args": {}}, {"call": "submit_patch"}, {"text": "completed"}]
    await record("missing_required_argument_recovers", "Actual ADK missing-parameter handling",
                 lambda: harness(missing, case="missing_required"),
                 lambda r: r["error"] is None and r["returned_patch"] == PATCH_TEXT)
    unknown = [{"call": "undeclared_synthetic_tool"}, {"call": "submit_patch"}, {"text": "completed"}]
    await record("unknown_tool_recovers", "Actual undeclared-tool exception handling",
                 lambda: harness(unknown, case="unknown"),
                 lambda r: r["error"] is None and r["returned_patch"] == PATCH_TEXT)
    late_unknown = [{"call": "submit_patch"}, {"call": "undeclared_synthetic_tool"}, {"text": "completed"}]
    await record("submitted_patch_survives_exception", "Actual harness capture/exception boundary",
                 lambda: harness(late_unknown, case="late_unknown"),
                 lambda r: r["context_patch"] == PATCH_TEXT and r["returned_patch"] == PATCH_TEXT)
    reads = [{"call": "read_file", "args": {"filepath": "toy.py"}}] * 4 + [{"text": "completed"}]
    await record("turn_budget_terminates", "Actual harness RunConfig and exception fallback",
                 lambda: harness(reads, case="turn_limit", turns=2),
                 lambda r: r["error"] is not None and "turn" in r["error"].lower()
                 and r["counted_llm_calls"] <= 2 and r["returned_patch"] == PATCH_TEXT)
    await record("tool_budget_terminates_promptly", "Actual harness loop plus official tool budget gate",
                 lambda: harness(reads, case="tool_limit", tool_calls=2),
                 lambda r: r["error"] is not None and r["tool_calls_used"] <= 2
                 and r["counted_llm_calls"] <= 3)
    compaction_script = [{"call": "read_file", "args": {"filepath": "toy.py"}}] * 4 + [
        {"call": "submit_patch"}, {"text": "completed KEEP_MARKER"}]
    await record("compaction_and_tool_continuation", "Actual ADK manager and fake LLM summarizer; synthetic token counts",
                 lambda: harness(compaction_script, case="compaction", compaction=True),
                 lambda r: r["summary_calls"] > 0 and r["returned_patch"] == PATCH_TEXT
                 and r["error"] is None and "KEEP_MARKER" in json.dumps(r["trace"]))
    hashes = []
    for path in profile_wheels:
        with path.open("rb") as stream:
            hashes.append({"path": path.relative_to(ROOT).as_posix(),
                           "sha256": hashlib.file_digest(stream, "sha256").hexdigest()})
    result = {"profile": args.profile, "run_at_utc": datetime.now(timezone.utc).isoformat(),
              "plan_sha256": hashlib.sha256((HERE / "PLAN.md").read_bytes()).hexdigest(),
              "addendum_sha256": hashlib.sha256((HERE / "PLAN_ADDENDUM.md").read_bytes()).hexdigest(),
              "probe_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "fixture_correction_sha256": hashlib.sha256((HERE / "FIXTURE_CORRECTION_R3.md").read_bytes()).hexdigest(),
              "python": sys.version, "loaded_bridge": generation.__file__,
              "loaded_harness": agent_runner.__file__, "profile_wheels": hashes,
              "dependencies": {name: importlib.metadata.version(name) for name in
                               ["google-adk", "google-genai", "litellm", "pydantic", "adk-eval-core"]},
              "cases": cases, "blocked_operations": blocked_operations,
              "inference_calls": 0, "real_sandbox_commands": 0}
    with (HERE / args.receipt).open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, default=str)
        stream.write("\n")
    print(json.dumps({"profile": args.profile, "counts": {s: sum(c["status"] == s for c in cases)
                       for s in ["PASS", "FAIL", "ERROR"]}, "cases": [(c["id"], c["status"], c.get("exception"))
                       for c in cases], "blocked_operations": blocked_operations}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
