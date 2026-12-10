"""Exact compiled configuration and both bound-controller paths, CPU fixtures."""
import os
os.environ.update(OTEL_SDK_DISABLED="true", LITELLM_LOCAL_MODEL_COST_MAP="true", CUDA_VISIBLE_DEVICES="")
import asyncio
import copy
import json
from pathlib import Path
import shutil
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx
from adk_submission import compile_submission
from google.adk.models.lite_llm import LiteLlm
from swegemma.tools import create_tools

from recovery_container_capsule import digest, encode
import recovery_episode as original_episode
import recovery_episode_v2 as episode
import recovery_learner as learner
from recovery_teacher import load_teacher_tokenizer
import test_recovery_episode as fixture
import test_recovery_container_capsule as capsule_fixture


class LearnerBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.config = learner.make_config(self.directory, graph_dir=self.directory/"graphs",
                                          embeddings_dir=self.directory/"embeddings")
        self.binding = learner.learner_binding(self.config)

    def compiled(self):
        return compile_submission(submission_dir=self.config.submission_dir,
            tool_registry=create_tools(SimpleNamespace()), model_registry=self.config.models,
            limits=self.config.limits, generation_constraints=self.config.generation_constraints)

    def test_constructed_config_compiles_exact_nine_tool_sampling_and_thinking(self):
        self.assertEqual(self.binding["compiled_agent"]["generation"], learner.GENERATION)
        self.assertEqual(self.binding["compiled_agent"]["additional_args"], learner.EXTRA)
        self.assertEqual(len(self.binding["compiled_agent"]["tools"]), 9)
        self.assertEqual(self.binding["configuration"]["submission"], learner.MEMBERS)
        self.assertFalse(self.binding["live_fidelity_verified"])
        self.assertEqual(self.config.models.get(learner.ALIAS)._additional_args, {})
        learner.check_compiled_agent(self.compiled(), self.binding["compiled_agent"])

    def test_model_registry_overrides_cannot_hide_behind_same_alias(self):
        self.config.models.register(learner.ALIAS, LiteLlm(model=learner.MODEL, temperature=0.6))
        with self.assertRaisesRegex(ValueError, "overrides"):
            learner.learner_binding(self.config)

    def test_adapter_alias_is_not_the_frozen_base_registry(self):
        self.config.models.register("adapter:unreviewed", LiteLlm(model=learner.MODEL))
        with self.assertRaisesRegex(ValueError, "alias"):
            learner.learner_binding(self.config)

    def test_bundle_change_is_rejected_without_altering_original(self):
        target = self.directory/"bundle"
        shutil.copytree(self.config.submission_dir, target)
        with (target/"configs/sampling.yaml").open("a") as output:
            output.write("\n# A different archive even if this comment is harmless.\n")
        changed = learner.make_config(self.directory/"changed", graph_dir="unused", embeddings_dir="unused", bundle=target)
        with self.assertRaisesRegex(ValueError, "five-member"):
            learner.learner_binding(changed)

    def test_compiled_sampler_and_thought_changes_are_rejected(self):
        for field, value in (("temperature", 0.6), ("max_output_tokens", 4096)):
            agent = self.compiled()
            setattr(agent.generate_content_config, field, value)
            with self.assertRaisesRegex(ValueError, "sampling/thinking"):
                learner.check_compiled_agent(agent, self.binding["compiled_agent"])
        agent = self.compiled()
        agent.model._additional_args["extra_body"]["thinking_token_budget"] = 2048
        with self.assertRaises(ValueError):
            learner.check_compiled_agent(agent, self.binding["compiled_agent"])

    def test_compiled_prompt_or_tools_changed_after_preflight_are_rejected(self):
        agent = self.compiled()
        agent.instruction += "\nA late instruction."
        with self.assertRaisesRegex(ValueError, "pre-episode"):
            learner.check_compiled_agent(agent, self.binding["compiled_agent"])
        agent = self.compiled()
        agent.tools.pop()
        with self.assertRaisesRegex(ValueError, "pre-episode"):
            learner.check_compiled_agent(agent, self.binding["compiled_agent"])

    def test_provider_checks_compiled_agent_before_attaching_client(self):
        agent = self.compiled()
        agent.generate_content_config.temperature = 0.6
        provider_type, _ = learner.bound_provider_types(self.binding["compiled_agent"])
        async def forbidden(request):
            raise AssertionError("No request belongs in this prebind check")
        async def check():
            async with provider_type(endpoint="http://fixture.invalid/v1/chat/completions", model=learner.MODEL,
                    api_key="synthetic-secret", destination=self.directory/"wire", timeout_seconds=1,
                    inner_transport=httpx.MockTransport(forbidden)) as provider:
                with self.assertRaisesRegex(ValueError, "sampling/thinking"):
                    provider.bind_agent(agent)
                self.assertFalse(provider.bound)
                self.assertEqual(provider.transport.upstream_requests, 0)
        asyncio.run(check())

    def test_expected_binding_is_immutable_inside_provider_closure(self):
        expected = copy.deepcopy(self.binding["compiled_agent"])
        provider_type, _ = learner.bound_provider_types(expected)
        expected["generation"]["temperature"] = 0.6
        async def forbidden(request):
            raise AssertionError("Binding must not dispatch a request")
        async def unused_capture(evidence):
            raise AssertionError("No boundary expected")
        async def check():
            async with provider_type(endpoint="http://fixture.invalid/v1/chat/completions", model=learner.MODEL,
                    api_key="synthetic-secret", destination=self.directory/"wire", timeout_seconds=1,
                    inner_transport=httpx.MockTransport(forbidden)) as provider:
                provider.bind_capture(unused_capture)
                provider.bind_agent(self.compiled())
                self.assertTrue(provider.bound)
                self.assertEqual(provider.transport.upstream_requests, 0)
        asyncio.run(check())


class BoundControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.teacher_tokenizer = load_teacher_tokenizer()

    def make_case(self):
        case = fixture.EpisodeTests(methodName="test_ordinary_success_has_no_teacher_and_fresh_deferred_verification")
        case.teacher_tokenizer = self.teacher_tokenizer
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.config = learner.make_config(case.directory/"config", graph_dir=case.config.graph_dir,
                                           embeddings_dir=case.config.embeddings_dir)
        case.binding, _, _ = episode.episode_binding(case.client, case.config, agent_input=case.agent_input,
            prepared_receipt=case.prepared_receipt, prepared_image=case.prepared_image,
            endpoint="http://fixture.invalid/v1/chat/completions",
            evaluator_inputs_sha256=digest(encode(case.evaluation)),
            maximum_capsule_bytes=16*1024*1024, minimum_free_bytes=0)
        def run_episode(**overrides):
            kwargs = dict(agent_input=case.agent_input, prepared_receipt=case.prepared_receipt,
                prepared_image=case.prepared_image, binding=case.binding,
                expected_binding_sha256=digest(encode(case.binding)), target_api_key="synthetic-target-secret",
                teacher_api_key="synthetic-teacher-secret",
                fixture_transports=tuple(httpx.MockTransport(handler) for handler in (
                    case.base_handler, case.teacher_handler, case.continued_handler)))
            kwargs.update(overrides)
            with patch.object(socket.socket, "connect", side_effect=AssertionError("Network forbidden")), \
                 patch.object(httpx.AsyncHTTPTransport, "handle_async_request",
                              side_effect=AssertionError("Real HTTP forbidden")), \
                 patch.object(original_episode.EpisodeManager, "probe", capsule_fixture.FixtureManager.probe):
                return asyncio.run(episode.collect_episode(case.client, case.config, case.ledger, case.output, **kwargs))
        def verify(**overrides):
            kwargs = dict(expected_terminal_sha256=digest((case.output/"terminal.json").read_bytes()),
                          evaluation=case.evaluation)
            kwargs.update(overrides)
            with patch.dict(os.environ, {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}):
                return episode.verify_collected_episode(case.client, case.ledger, case.output,
                    case.directory/"verification", case.directory/"verification-opaque", **kwargs)
        case.run_episode, case.verify = run_episode, verify
        return case

    def test_bound_ordinary_episode_and_independent_verification(self):
        case = self.make_case()
        fixture.EpisodeTests.test_ordinary_success_has_no_teacher_and_fresh_deferred_verification(case)
        body = json.loads(case.calls[0][0])
        self.assertEqual(body["temperature"], 0.2)
        self.assertEqual(body["thinking_token_budget"], 4096)
        self.assertEqual(body["max_completion_tokens"], 8192)

    def test_bound_recovery_checks_both_compiles_and_independent_verification(self):
        case = self.make_case()
        fixture.EpisodeTests.test_recovery_runs_one_teacher_preserves_prefix_and_verifies_from_original(case)
        base, continued = json.loads(case.calls[0][0]), json.loads(case.calls[2][0])
        for key in ("tools", "temperature", "top_p", "thinking_token_budget", "chat_template_kwargs",
                    "max_completion_tokens", "return_token_ids"):
            self.assertEqual(base[key], continued[key])

    def test_registry_drift_after_binding_rejects_before_claim_or_learner_container(self):
        case = self.make_case()
        case.config.models.register(learner.ALIAS, LiteLlm(model=learner.MODEL, temperature=0.6))
        with self.assertRaisesRegex(ValueError, "overrides"):
            case.run_episode()
        self.assertEqual(case.ledger.snapshot()["attempts"], [])
        self.assertEqual(case.calls, [[], [], []])
        self.assertEqual(len(case.client.created), 1)  # Preparation fixture only.


if __name__ == "__main__":
    unittest.main()
