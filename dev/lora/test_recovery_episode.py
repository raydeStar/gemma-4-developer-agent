"""Actual bundle/SQLite/tokenizers/Git/pytest, with fake Docker and HTTP only."""
import os
os.environ.update(OTEL_SDK_DISABLED="true", LITELLM_LOCAL_MODEL_COST_MAP="true", CUDA_VISIBLE_DEVICES="")
import asyncio
import copy
import json
from pathlib import Path
import socket
import sqlite3
import unittest
from unittest.mock import patch

import httpx
from adk_submission import ModelRegistry
from google.adk.models.lite_llm import LiteLlm
from swegemma.config import EvalConfig, build_submission_limits

from recovery_attempts import CampaignLedger
from recovery_container_capsule import digest, encode
import recovery_episode as episode
from recovery_teacher import load_teacher_tokenizer, MODEL as TEACHER_MODEL
import test_recovery_container_capsule as capsule_fixture
import test_recovery_final_verification as verifier_fixture
import test_recovery_graph_state as graph_fixture
from test_recovery_continuation import completion
from test_recovery_wire import FixtureStream

ROOT = Path(__file__).resolve().parents[2]


class EpisodeFixtureContainer(verifier_fixture.VerifierContainer):
    def commit(self, **kwargs):
        image = super().commit(**kwargs)
        # Unlike the old one-generation fixture, retain all parent layers.
        parent = self.client.images.get(self.attrs["Image"])
        image.attrs["RootFS"]["Layers"] = [*parent.attrs["RootFS"]["Layers"],
                                          "sha256:" + digest(image.archive)]
        return image


class EpisodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.teacher_tokenizer = load_teacher_tokenizer()

    def setUp(self):
        capsule_fixture.CapsuleTests.setUp(self)
        # The clean image exists before any scripted learner request or edit.
        verifier_fixture.prepare_original_fixture(self)
        original_create = self.client.containers.create
        def create(*args, **kwargs):
            if isinstance(kwargs.get("environment"), list):
                kwargs["environment"] = dict(item.split("=", 1) for item in kwargs["environment"])
            value = original_create(*args, **kwargs)
            if kwargs["labels"].get("gemma.recovery.role") != "independent-final-verification":
                value.__class__ = EpisodeFixtureContainer
            return value
        self.client.containers.create = create
        self.builder_id = self.prepared["created_container_id"]
        self.agent_input = encode({"instance_id": "synthetic_prepared", "repo": "test/mock_repo_prepared",
            "base_commit": self.commit, "workdir": str(self.root),
            "problem_statement": "Synthetic episode. Repair source.py."})
        graphs, embeddings, _, _ = graph_fixture.assets(self.directory, "test/mock_repo_prepared", self.commit)
        registry = ModelRegistry()
        registry.register(episode.MODEL.removeprefix("openai/"), LiteLlm(model=episode.MODEL))
        limits, generation = build_submission_limits()
        self.config = EvalConfig(tasks_path=self.directory/"never-read.jsonl", snapshots_dir=self.directory,
            results_dir=self.directory/"harness", submission_dir=ROOT/"submissions/bf-tools36",
            models=registry, sandbox="subprocess", timeout_seconds=240, max_tool_calls=36,
            max_turns=80, max_time_minutes=8, display_mode="quiet", graph_dir=graphs,
            embeddings_dir=embeddings, limits=limits, generation_constraints=generation)
        self.evaluation = {"f2p_ids": ["test_fail_to_pass.py::test_repaired"],
            "p2p_ids": ["test_fail_to_pass.py::test_kept"], "test_patch": "",
            "test_script": verifier_fixture.TEST_SCRIPT}
        self.binding, _, _ = episode.episode_binding(self.client, self.config,
            agent_input=self.agent_input, prepared_receipt=self.prepared_receipt,
            prepared_image=self.prepared_image, endpoint="http://fixture.invalid/v1/chat/completions",
            evaluator_inputs_sha256=digest(encode(self.evaluation)),
            maximum_capsule_bytes=16*1024*1024, minimum_free_bytes=0)
        self.ledger = CampaignLedger.create(self.directory/"ledger", {
            "schema": 1, "campaign": "synthetic-episode", "plan_sha256": "a"*64,
            "admission_sha256": "b"*64, "tasks": ["synthetic_prepared"],
            "teacher_max_calls": 1, "teacher_cap_usd": "1"})
        self.output = self.directory/"episode"
        self.calls = [[], [], []]
        self.teacher_mode = "valid"
        self.base_responses = [
            completion("base-graph", "get_code_neighbors", {"node": "pkg.alpha"}),
            completion("base-edit", "edit_file",
                {"filepath": "source.py", "old_string": "initial = True", "new_string": "corrected = True"}),
            completion("base-submit", "submit_patch", {}), completion(text="Done.")]
        self.continued_responses = [
            completion("resume-graph", "get_code_neighbors", {"node": "pkg.alpha"}),
            completion("resume-submit", "submit_patch", {}), completion(text="Done.")]

    def recovery(self):
        self.base_responses[1]["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps({
            "filepath": "source.py", "old_string": "absent", "new_string": "corrected = True"})
        self.base_responses = self.base_responses[:2]

    async def base_handler(self, request):
        self.assertTrue(any(c.id == self.builder_id and c.removed for c in self.client.created))
        self.assertTrue((self.output/"prepared-receipt.json").is_file())
        self.calls[0].append(request.content)
        self.assertNotIn(b"OPAQUE_F2P_MARKER", request.content)
        response = self.base_responses[len(self.calls[0])-1]
        return httpx.Response(200, stream=FixtureStream(encode(response)),
                              headers={"Content-Type": "application/json"})

    async def teacher_handler(self, request):
        self.calls[1].append(request.content)
        if self.teacher_mode == "429":
            return httpx.Response(429, json={"error": "synthetic quota"})
        if self.teacher_mode == "cancel":
            raise asyncio.CancelledError()
        body = json.loads(request.content)
        self.assertNotIn("OPAQUE_F2P_MARKER", json.dumps(body))
        rendered = self.teacher_tokenizer.apply_chat_template(body["messages"], tools=body["tools"],
            tokenize=False, add_generation_prompt=True)
        count = len(self.teacher_tokenizer(rendered, add_special_tokens=False)["input_ids"])
        response = completion("teacher-edit", "edit_file", {"filepath": "source.py",
            "old_string": "initial = True" if self.teacher_mode != "bad_edit" else "also absent",
            "new_string": "corrected = True"})
        response.update(id="synthetic-teacher", model=TEACHER_MODEL, provider="DeepInfra",
                        usage={"prompt_tokens": count, "completion_tokens": 40, "cost": 0.001})
        return httpx.Response(200, json=response)

    async def continued_handler(self, request):
        self.calls[2].append(request.content)
        self.assertNotIn(b"OPAQUE_F2P_MARKER", request.content)
        response = self.continued_responses[len(self.calls[2])-1]
        return httpx.Response(200, stream=FixtureStream(encode(response)),
                              headers={"Content-Type": "application/json"})

    def run_episode(self, **overrides):
        kwargs = dict(agent_input=self.agent_input, prepared_receipt=self.prepared_receipt,
            prepared_image=self.prepared_image, binding=self.binding,
            expected_binding_sha256=digest(encode(self.binding)),
            target_api_key="synthetic-target-secret", teacher_api_key="synthetic-teacher-secret",
            fixture_transports=tuple(httpx.MockTransport(handler) for handler in (
                self.base_handler, self.teacher_handler, self.continued_handler)))
        kwargs.update(overrides)
        with patch.object(socket.socket, "connect", side_effect=AssertionError("Network forbidden")), \
             patch.object(httpx.AsyncHTTPTransport, "handle_async_request",
                          side_effect=AssertionError("Real HTTP forbidden")), \
             patch.object(episode.EpisodeManager, "probe", capsule_fixture.FixtureManager.probe):
            return asyncio.run(episode.collect_episode(self.client, self.config, self.ledger,
                self.output, **kwargs))

    def verify(self, **overrides):
        kwargs = dict(expected_terminal_sha256=digest((self.output/"terminal.json").read_bytes()),
                      evaluation=self.evaluation)
        kwargs.update(overrides)
        with patch.dict(os.environ, {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}):
            return episode.verify_collected_episode(self.client, self.ledger, self.output,
                self.directory/"verification", self.directory/"verification-opaque", **kwargs)

    def assert_collected(self, result, route):
        diagnostic = {key: value for key, value in result.items() if key != "artifact_bindings"}
        for name in ("capsule/failure.json", "base/result.json"):
            path = self.output/name
            if path.exists() and result["state"] != "EPISODE_COLLECTED":
                value = json.loads(path.read_bytes())
                diagnostic[name] = {k: v for k, v in value.items()
                                    if k in ("state", "phase", "reason", "exception_type", "stop_reason")}
        self.assertEqual(result["state"], "EPISODE_COLLECTED", diagnostic)
        self.assertEqual(result["route"], route)
        self.assertTrue(result["all_agent_containers_closed"])
        self.assertTrue(result["pending_verification"])
        self.assertFalse(result["final_repair_verified"])
        self.assertFalse(result["training_admission"])
        self.assertEqual((self.root/"source.py").read_text(), "initial = True\n")
        self.assertEqual(self.ledger.snapshot()["terminal_tasks"], 1)
        self.assertTrue(all(c.removed for c in self.client.created))
        self.assertTrue((self.output/"base/trace.json").is_file())
        self.assertTrue((self.output/"terminal-graph/manifest.json").is_file())
        self.assertIn(b"+corrected = True", (self.output/"agent.patch").read_bytes())

    def test_ordinary_success_has_no_teacher_and_fresh_deferred_verification(self):
        result = self.run_episode()
        self.assert_collected(result, "ordinary")
        self.assertEqual([len(c) for c in self.calls], [4, 0, 0])
        self.assertEqual(self.ledger.snapshot()["teacher_reservations"], 0)
        self.assertEqual(len(self.client.created), 2)  # Builder then learner; no verifier yet.
        self.assertEqual(len(json.loads(self.calls[0][0])["tools"]), 9)
        verified = self.verify()
        self.assertTrue(verified["final_repair_verified"], verified)
        self.assertEqual(verified["f2p_passed"], 1)
        self.assertEqual(verified["p2p_passed"], 1)
        self.assertNotIn(verified["container_id"], result["agent_container_ids"])
        self.assertEqual(self.client.created[-1].attrs["Image"], self.prepared["prepared_image_id"])
        self.assertFalse(verified["training_admission"])

    def test_recovery_runs_one_teacher_preserves_prefix_and_verifies_from_original(self):
        self.recovery()
        result = self.run_episode()
        self.assert_collected(result, "recovery")
        self.assertEqual([len(c) for c in self.calls], [2, 1, 3])
        self.assertEqual(result["model_calls"], 5)
        self.assertTrue(result["local_action_verified"])
        self.assertEqual(result["teacher_dispatches"], 1)
        self.assertEqual(self.ledger.snapshot()["teacher_dispatches"], 1)
        self.assertEqual(len(self.client.created), 3)  # Builder, learner, restored learner.
        self.assertFalse(any("/verifier.py" in str(c.commands) for c in self.client.created))
        verified = self.verify()
        self.assertTrue(verified["final_repair_verified"], verified)
        self.assertEqual(len(self.client.created), 4)
        self.assertEqual(self.client.created[-1].attrs["Image"], self.prepared["prepared_image_id"])
        self.assertNotEqual(self.client.created[-2].attrs["Image"], self.prepared["prepared_image_id"])

    def test_teacher_failure_is_terminal_without_continuation_or_retry(self):
        self.recovery()
        self.teacher_mode = "429"
        result = self.run_episode()
        self.assertEqual(result["state"], "TEACHER_REJECTED_NO_CONTINUATION", result)
        self.assertEqual([len(c) for c in self.calls], [2, 1, 0])
        self.assertTrue(result["all_agent_containers_closed"])
        self.assertFalse(result["pending_verification"])
        self.assertEqual(self.ledger.snapshot()["terminal_tasks"], 1)
        self.output = self.directory/"different-directory"
        with self.assertRaisesRegex(ValueError, "already claimed"):
            self.run_episode()
        self.assertEqual([len(c) for c in self.calls], [2, 1, 0])

    def test_unaccepted_correction_is_preserved_without_continuation(self):
        self.recovery()
        self.teacher_mode = "bad_edit"
        result = self.run_episode()
        self.assertEqual(result["state"], "CORRECTION_REJECTED_NO_CONTINUATION", result)
        self.assertFalse(result["local_action_verified"])
        self.assertEqual([len(c) for c in self.calls], [2, 1, 0])
        self.assertTrue((self.output/"correction/observation.json").is_file())
        self.assertTrue(result["all_agent_containers_closed"])

    def test_cancelled_teacher_closes_sandbox_and_preserves_unknown_charge(self):
        self.recovery()
        self.teacher_mode = "cancel"
        with self.assertRaises(asyncio.CancelledError):
            self.run_episode()
        self.assertTrue(all(c.removed for c in self.client.created))
        result = json.loads((self.output/"terminal.json").read_bytes())
        self.assertFalse(result["pending_verification"])
        self.assertEqual(result["teacher_dispatches"], 1)
        self.assertEqual(self.ledger.snapshot()["effective_nanos"], 27852800)
        self.assertEqual(self.ledger.snapshot()["terminal_tasks"], 1)

    def test_changed_inputs_and_evaluator_fields_are_rejected_before_claim(self):
        for body in (self.agent_input + b" ", encode({**json.loads(self.agent_input), "test_patch": "forbidden"})):
            with self.assertRaises(ValueError):
                self.run_episode(agent_input=body)
        self.assertEqual(self.ledger.snapshot()["attempts"], [])
        self.assertEqual(self.calls, [[], [], []])
        self.assertEqual(len(self.client.created), 1)

    def test_changed_graph_asset_is_rejected_before_claim(self):
        graph_path = next((self.directory/"graphs").rglob("*.json"))
        graph_path.write_bytes(graph_path.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.run_episode()
        self.assertEqual(self.ledger.snapshot()["attempts"], [])

    def test_initial_image_binding_changed_is_rejected_before_claim(self):
        changed = json.loads(self.prepared_receipt)
        changed["cleanup_state"] = "UNKNOWN"
        with self.assertRaises(ValueError):
            self.run_episode(prepared_receipt=encode(changed))
        self.assertEqual(self.ledger.snapshot()["attempts"], [])

    def test_final_verification_is_once_even_with_a_different_directory(self):
        result = self.run_episode()
        self.assert_collected(result, "ordinary")
        self.assertTrue(self.verify()["final_repair_verified"])
        before = len(self.client.created)
        with self.assertRaises(sqlite3.IntegrityError):
            episode.verify_collected_episode(self.client, self.ledger, self.output,
                self.directory/"second-verification", self.directory/"second-opaque",
                expected_terminal_sha256=digest((self.output/"terminal.json").read_bytes()), evaluation=self.evaluation)
        self.assertEqual(len(self.client.created), before)

    def test_changed_final_patch_or_evaluator_cannot_be_verified(self):
        self.assert_collected(self.run_episode(), "ordinary")
        before = len(self.client.created)
        changed = copy.deepcopy(self.evaluation)
        changed["test_script"] += "\n# Changed after seeing the learner.\n"
        with self.assertRaisesRegex(ValueError, "Evaluator inputs"):
            self.verify(evaluation=changed)
        with (self.output/"agent.patch").open("ab") as output:
            output.write(b"\n")
        with self.assertRaisesRegex(ValueError, "artifact changed"):
            self.verify()
        self.assertEqual(len(self.client.created), before)

    def test_clean_collection_can_still_fail_independent_repair_verification(self):
        self.base_responses[1]["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps({
            "filepath": "source.py", "old_string": "initial = True", "new_string": "corrected = False"})
        result = self.run_episode()
        self.assertEqual(result["state"], "EPISODE_COLLECTED")
        self.assertTrue(result["pending_verification"])
        verified = self.verify()
        self.assertFalse(verified["final_repair_verified"])
        self.assertEqual(verified["verdict_state"], "FAIL")
        self.assertEqual(verified["f2p_passed"], 0)
        self.assertEqual(verified["p2p_passed"], 1)

    def test_uncertain_cleanup_is_not_repeated_or_claimed_complete(self):
        original_create = self.client.containers.create
        removals = []
        def create(*args, **kwargs):
            value = original_create(*args, **kwargs)
            if kwargs["labels"].get("gemma.recovery.role") == "initial-learner":
                def remove(**options):
                    removals.append(value.id)
                    raise OSError("Synthetic uncertain removal")
                value.remove = remove
            return value
        self.client.containers.create = create
        result = self.run_episode()
        self.assertEqual(result["state"], "EPISODE_CLEANUP_UNCONFIRMED")
        self.assertFalse(result["all_agent_containers_closed"])
        self.assertFalse(result["pending_verification"])
        self.assertEqual(len(removals), 1)
        self.assertEqual(self.ledger.snapshot()["terminal_tasks"], 1)
        with self.assertRaises(ValueError):
            self.verify()

    def test_terminal_write_failure_keeps_attempt_pending_and_all_sandboxes_closed(self):
        real_write = episode.write_new
        def write(path, body):
            if Path(path).name == "terminal.json":
                raise OSError("Synthetic receipt storage failure")
            return real_write(path, body)
        with patch.object(episode, "write_new", side_effect=write):
            with self.assertRaises(OSError):
                self.run_episode()
        self.assertTrue(all(c.removed for c in self.client.created))
        self.assertEqual(self.ledger.snapshot()["terminal_tasks"], 0)
        self.output = self.directory/"another-directory"
        with self.assertRaisesRegex(ValueError, "already claimed"):
            self.run_episode()
        self.assertEqual(len(self.calls[0]), 4)


if __name__ == "__main__":
    unittest.main()
