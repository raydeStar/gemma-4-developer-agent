"""Actual unchanged bundle through capture, graph restore and continuation."""
import os
os.environ.update(OTEL_SDK_DISABLED="true", LITELLM_LOCAL_MODEL_COST_MAP="true",
                  CUDA_VISIBLE_DEVICES="")
import asyncio
import copy
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

import httpx
from adk_submission import ModelRegistry
from google.adk.models.lite_llm import LiteLlm
from swegemma import context
from swegemma.config import EvalConfig, build_submission_limits
from swegemma.harness import agent_runner
from swegemma.models import Task
from swegemma.tools import base, execution, workspace

from recovery_container_capsule import restore, encode
from recovery_correction import (one_action, render_correction, execute_correction,
                                 continuation_payload)
from recovery_continuation import ContinuationProvider
from recovery_graph_runtime import (GraphPreparedRuntime, capture_with_graph_state,
                                   restored_graph_context, continue_with_graph_state,
                                   restore_observation_order)
from recovery_graph_state import GraphState, source_identities
from recovery_prepared_runtime import PreparedContainerManager, digest
from recovery_provider import RecoveryProvider
from recovery_runner_v2 import collect_agent
from render_sft import load_tokenizer
import test_recovery_container_capsule as capsule_fixture
import test_recovery_correction as correction_fixture
import test_recovery_continuation as continuation_fixture
import test_recovery_graph_state as graph_fixture
from test_recovery_wire import FixtureStream

ROOT = Path(__file__).resolve().parents[2]
MODEL = "gemma-4-31b-it-qat-w4a16-ct"


class ActualBundleGraphTests(unittest.TestCase):
    def test_unchanged_bundle_preserves_graph_state_full_prefix_and_remaining_budget(self):
        capsule_fixture.CapsuleTests.setUp(self)
        manager = capsule_fixture.FixtureManager(self.container, owner="fixture-owner",
            task_id="synthetic_prepared", image_id=self.container.attrs["Image"], root=str(self.root),
            base_commit=self.commit, timeout_seconds=240,
            expected_config_sha256=PreparedContainerManager.config_sha256(self.container.attrs))
        task = Task(instance_id="synthetic_prepared", repo="test/mock_repo_prepared",
                    base_commit=self.commit, problem_statement="Synthetic full graph recovery only.")
        graphs, embeddings, graph_path, embedding_path = graph_fixture.assets(
            self.directory, task.repo, task.base_commit)
        graph = GraphState(repo=task.repo, base_commit=task.base_commit, graph_dir=graphs,
                           embeddings_dir=embeddings, expected_sources=source_identities())
        registry = ModelRegistry()
        registry.register(MODEL, LiteLlm(model="openai/" + MODEL))
        limits, generation = build_submission_limits()
        cfg = EvalConfig(tasks_path=self.directory/"tasks.jsonl", snapshots_dir=self.directory,
            results_dir=self.directory/"results", submission_dir=ROOT/"submissions/bf-tools36",
            models=registry, sandbox="subprocess", timeout_seconds=240, max_tool_calls=36,
            max_turns=80, max_time_minutes=8, display_mode="quiet", graph_dir=graphs,
            embeddings_dir=embeddings, limits=limits, generation_constraints=generation)
        sources = {module.__name__: digest(Path(module.__file__).read_bytes())
                   for module in (agent_runner, context, workspace, execution, base)}
        runtime = GraphPreparedRuntime(manager, expected_sources=sources, graph_state=graph)
        complete = continuation_fixture.completion
        responses = [
            complete("base-neighbors", "get_code_neighbors", {"node": "pkg.alpha"}),
            complete("base-similarity", "search_similar_code", {"query": "pkg.alpha", "k": 2}),
            complete("base-subgraph", "get_code_subgraph", {"nodes": ["pkg.alpha", "pkg.beta"]}),
            complete("base-error", "edit_file", {"filepath": "source.py",
                "old_string": "missing", "new_string": "corrected = True"}),
        ]
        calls = []
        async def handler(request):
            calls.append(request.content)
            self.assertLessEqual(len(calls), len(responses))
            return httpx.Response(200, stream=FixtureStream(encode(responses[len(calls)-1])),
                                  headers={"Content-Type": "application/json"})
        async def capture(ctx, record):
            return capture_with_graph_state(ctx, self.client, self.capsule,
                graph_destination=self.directory/"graph-capsule", record=record,
                bindings={"scope": "synthetic-only"}, max_image_bytes=16*1024*1024, minimum_free_bytes=0)
        async def collect():
            async with RecoveryProvider(endpoint="http://fixture.invalid/v1/chat/completions",
                model="openai/"+MODEL, api_key="UNUSED_FIXTURE_SECRET", destination=self.directory/"base-wire",
                timeout_seconds=30, inner_transport=httpx.MockTransport(handler)) as provider:
                return await collect_agent(manager, cfg, task, self.directory/"never-extracted.tar",
                    on_boundary=capture, expected_runner_sha256=sources[agent_runner.__name__],
                    provider=provider, prepared_runtime=runtime)
        with patch.object(socket.socket, "connect", side_effect=AssertionError("Network forbidden")), \
             patch.object(httpx.AsyncHTTPTransport, "handle_async_request",
                          side_effect=AssertionError("Real network forbidden")):
            captured = asyncio.run(collect())
        self.assertEqual(captured["stop_reason"], "WIRE_BOUNDARY_CAPTURED_NOT_SENT")
        self.assertEqual(captured["provider_requests_sent"], 4)
        self.assertEqual(captured["serialized_requests"], 5)
        self.assertEqual(captured["tool_calls_used"], 4)
        self.assertTrue(self.container.removed)
        first = json.loads(calls[0])
        self.assertEqual(len(first["tools"]), 9)
        official_schemas = json.loads((ROOT / "eval/lora/recovery-review-20261012/"
            "actual-bundle-audit-20261013/official-tools.json").read_bytes())
        self.assertEqual(first["tools"], official_schemas)
        self.assertEqual(first["thinking_token_budget"], 4096)
        self.assertEqual(first["max_completion_tokens"], 8192)
        self.assertEqual(len(graph.journal), 3)
        graph_manifest = json.loads((self.directory/"graph-capsule/manifest.json").read_bytes())
        graph_sha = digest((self.directory/"graph-capsule/manifest.json").read_bytes())
        original_cache = graph.cache_sha256()
        graph_path.unlink()
        embedding_path.unlink()
        restored_graph = GraphState.restore(self.directory/"graph-capsule", expected_manifest_sha256=graph_sha)
        self.assertEqual(restored_graph.cache_sha256(), original_cache)
        self.assertEqual(len(restored_graph.journal), 3)
        self.assertEqual(len(graph_manifest["files"]), 12)
        original_create = self.client.containers.create
        def create(*args, **kwargs):
            value = original_create(*args, **kwargs)
            value.__class__ = correction_fixture.MappedContainer
            return value
        self.client.containers.create = create
        capsule_sha = captured["capture_receipt"]["manifest_sha256"]
        resumed, _ = restore(self.client, self.capsule, self.directory/"restored",
            expected_manifest_sha256=capsule_sha, owner="resumed", manager_type=capsule_fixture.FixtureManager)
        self.addCleanup(lambda: None if resumed.closed else resumed.stop(resumed.container.id))
        resumed_runtime = GraphPreparedRuntime(resumed, expected_sources=sources, graph_state=restored_graph)
        restored_graph.restored_manifest_sha256 = "0" * 64
        before_commands = len(resumed.events)
        with self.assertRaisesRegex(ValueError, "not bound"):
            restored_graph_context(resumed_runtime, cfg, task, capsule=self.capsule, manifest_sha256=capsule_sha)
        self.assertEqual(len(resumed.events), before_commands)
        restored_graph.restored_manifest_sha256 = graph_sha
        ctx, tools, budget = restored_graph_context(resumed_runtime, cfg, task,
            capsule=self.capsule, manifest_sha256=capsule_sha)
        self.assertEqual(resumed.timeout_seconds, 240)
        self.assertEqual(len(tools), 9)
        with self.assertRaisesRegex(ValueError, "single-use"):
            restored_graph_context(resumed_runtime, cfg, task, capsule=self.capsule, manifest_sha256=capsule_sha)
        payload = ctx.recovery_boundary["payload"]
        raw = encode(complete("correct-once", "edit_file", {"filepath": "source.py",
            "old_string": "initial = True", "new_string": "corrected = True"}))
        action = one_action(raw, tools=tools, payload=payload)
        rendered = render_correction(load_tokenizer(), payload, action)
        correction = asyncio.run(execute_correction(ctx, tools, budget, action,
            self.directory/"correction", rendered=rendered, raw_teacher_response=raw,
            capsule_manifest_sha256=capsule_sha))
        self.assertEqual(correction["state"], "CORRECTION_EXECUTED")
        self.assertTrue(correction["verification"]["effect_verified"])
        self.assertFalse(correction["verification"]["final_repair_verified"])
        self.assertEqual(budget.calls_used, 4)
        self.assertEqual(ctx.tool_calls_used, 5)
        active_clock = ctx.agent_start_time
        following = [
            complete("resume-neighbors", "get_code_neighbors", {"node": "pkg.alpha"}),
            complete("resume-similarity", "search_similar_code", {"query": "pkg.alpha", "k": 2}),
            complete("resume-submit", "submit_patch", {}),
            complete(text="Done."),
        ]
        resumed_calls = []
        async def next_handler(request):
            resumed_calls.append(request.content)
            self.assertLessEqual(len(resumed_calls), len(following))
            return httpx.Response(200, stream=FixtureStream(encode(following[len(resumed_calls)-1])),
                                  headers={"Content-Type": "application/json"})
        expected_first = continuation_payload(payload, action, correction)
        async def continuation():
            async with ContinuationProvider(endpoint="http://fixture.invalid/v1/chat/completions",
                model="openai/"+MODEL, api_key="UNUSED_FIXTURE_SECRET", destination=self.directory/"continued-wire",
                timeout_seconds=30, inner_transport=httpx.MockTransport(next_handler), ctx=ctx, budget=budget,
                first_payload=expected_first) as provider:
                return await continue_with_graph_state(ctx, cfg, task, budget, correction, runtime=resumed_runtime,
                    provider=provider, destination=self.directory/"continued",
                    expected_runner_sha256=sources[agent_runner.__name__])
        with patch.object(socket.socket, "connect", side_effect=AssertionError("Network forbidden")), \
             patch.object(httpx.AsyncHTTPTransport, "handle_async_request",
                          side_effect=AssertionError("Real network forbidden")):
            result = asyncio.run(continuation())
        if not resumed_calls:
            wire_directory = self.directory / "continued-wire/0001"
            for name in ("receipt.json",):
                if (wire_directory / name).exists():
                    print("CONTINUATION_DIAGNOSTIC", (wire_directory / name).read_text())
            if (wire_directory / "request.bin").exists():
                actual = json.loads((wire_directory / "request.bin").read_bytes())
                expected = json.loads((wire_directory / "expected-first-request.json").read_bytes())
                from recovery_continuation import comparable
                def differences(left, right, path="$"):
                    if type(left) is not type(right):
                        return [(path, repr(left)[:180], repr(right)[:180])]
                    if isinstance(left, dict):
                        return [(path+"."+k, repr(left.get(k))[:180], repr(right.get(k))[:180])
                                for k in left.keys() ^ right.keys()] + [
                            row for k in left.keys() & right.keys()
                            for row in differences(left[k], right[k], path+"."+k)]
                    if isinstance(left, list) and len(left) == len(right):
                        return [row for i, (l, r) in enumerate(zip(left, right))
                                for row in differences(l, r, path+f"[{i}]")]
                    return [] if left == right else [(path, repr(left)[:500], repr(right)[:500])]
                print("FIRST_REQUEST_DIFFERENCES", differences(comparable(expected), comparable(actual)))
        self.assertEqual(result["state"], "CONTINUATION_ENDED", result)
        self.assertIsNone(result["agent_error"])
        self.assertEqual(result["physical_provider_requests"], 4)
        self.assertEqual(result["total_model_requests"], 8)
        self.assertEqual(ctx.tool_calls_used, 7)
        self.assertEqual(ctx.agent_start_time, active_clock)
        self.assertTrue(result["container_closed"])
        self.assertTrue(result["patch_submitted"])
        self.assertIn("+corrected = True", (self.directory/"continued/agent.patch").read_text())
        self.assertFalse(result["final_repair_verified"])
        self.assertEqual(len(restored_graph.journal), 5)
        self.assertEqual(restored_graph.journal[0]["output_sha256"], restored_graph.journal[3]["output_sha256"])
        self.assertEqual(restored_graph.journal[1]["output_sha256"], restored_graph.journal[4]["output_sha256"])
        sent = json.loads(resumed_calls[0])
        self.assertEqual(sent["tools"], first["tools"])
        self.assertEqual(sent["temperature"], 0.2)
        self.assertEqual(sent["thinking_token_budget"], 4096)
        print("ACTUAL_BUNDLE_FIXTURE", json.dumps({
            "base_requests": 4, "continuation_requests": 4, "total_target_requests": 8,
            "final_tool_calls": ctx.tool_calls_used, "declared_tools": len(tools),
            "graph_calls_before_capture": 3, "graph_calls_after_restore": 2,
            "cache_replay_equal": True, "command_timeout_seconds": resumed.timeout_seconds,
            "final_repair_verified": False}))


class ObservationOrderTests(unittest.TestCase):
    def boundary(self):
        content = '{"status": "ok", "results": [{"node": "pkg.alpha", "code": "x"}], "count": 1}'
        observed = json.loads(content)
        return {"payload": {"messages": [{"role": "tool", "tool_call_id": "a", "content": content}]},
                "record": {"request": {"contents": [{"parts": [{"function_response": {
                    "id": "a", "response": json.loads(json.dumps(observed, sort_keys=True))}}]}]}}}

    def test_nested_tool_text_order_is_recovered_without_mutating_saved_evidence(self):
        boundary = self.boundary()
        original = copy.deepcopy(boundary)
        ordered = restore_observation_order(boundary)
        response = ordered["record"]["request"]["contents"][0]["parts"][0]["function_response"]["response"]
        self.assertEqual(json.dumps(response), boundary["payload"]["messages"][0]["content"])
        self.assertEqual(boundary, original)

    def test_observation_values_cannot_be_replaced_under_an_order_fix(self):
        boundary = self.boundary()
        boundary["record"]["request"]["contents"][0]["parts"][0]["function_response"]["response"]["count"] = 7
        with self.assertRaisesRegex(ValueError, "differs"):
            restore_observation_order(boundary)

    def test_missing_or_ambiguous_observations_are_rejected(self):
        for kind in ("missing", "duplicate", "unknown_id"):
            boundary = self.boundary()
            if kind == "missing":
                boundary["record"]["request"]["contents"] = []
            elif kind == "duplicate":
                boundary["payload"]["messages"] *= 2
            else:
                boundary["record"]["request"]["contents"][0]["parts"][0]["function_response"]["id"] = "other"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                restore_observation_order(boundary)


if __name__ == "__main__":
    unittest.main(verbosity=2)
