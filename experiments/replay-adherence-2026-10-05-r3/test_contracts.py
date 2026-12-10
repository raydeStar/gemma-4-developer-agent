"""Fake transport/owner checks for the conditional panel, including failures."""
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import common
import launch
import transport
from normalize import omit_null_reasoning

sys.path.insert(0, str(common.ROOT / "official/probes"))
import e03j_forward_decoder
import e03j_live_key_proxy
import gguf_speed_trial


class Contracts(unittest.TestCase):
    def simulate(self, outcomes, fail_at=None, truncated=False, transport_failure=None, setup_seconds=None):
        with tempfile.TemporaryDirectory(prefix="cpu-owner-", dir=common.HERE) as name:
            folder = Path(name)
            for item in ["plan.json", "fixtures.json"]:
                shutil.copyfile(common.HERE / item, folder / item)
            shutil.copytree(common.HERE / "requests", folder / "requests")
            shutil.copyfile(common.HERE / "transport-cpu-receipt.json", folder / "transport-cpu-receipt.json")
            if setup_seconds is not None:
                plan = common.load(folder / "plan.json")
                plan["limits"]["setup_seconds"] = setup_seconds
                (folder / "plan.json").write_text(json.dumps(plan))
            (folder / "seal.json").write_text("{}")
            (folder / "runtime.json").write_text(json.dumps({"command_template": ["imaginary-server", "-m", "imaginary-model", "--host", "127.0.0.1", "--port", "1", "--alias", "local"]}))
            state = {"generations": 0, "terminations": 0, "decoder_closes": 0, "capture_closes": 0, "transport_calls": 0}
            transport_rows = common.load(folder / "transport-cpu-receipt.json")["requests"]
            fixtures = common.load(folder / "fixtures.json")
            schedule = common.load(folder / "plan.json")["schedule"]

            class Process:
                pid = 123456
                stopped = False
                def poll(self): return 0 if self.stopped else None
                def terminate(self):
                    self.stopped = True
                    state["terminations"] += 1
                def kill(self): self.terminate()
                def wait(self, **kwargs): return 0

            class Decoder:
                def __init__(self, *args): pass
                def close(self): state["decoder_closes"] += 1

            class Capture:
                def __init__(self, *args, **kwargs):
                    self.output = args[5]
                    self.output.mkdir()
                    self.sequence = 0
                    self.fatal = threading.Event()
                    state["capture"] = self
                def start(self): pass
                def close(self): state["capture_closes"] += 1

            class Response:
                status = 200
                def __init__(self, value): self.value = value
                def __enter__(self): return self
                def __exit__(self, *args): pass
                def read(self, *args): return self.value if isinstance(self.value, bytes) else json.dumps(self.value).encode()

            class Opener:
                def open(self, request, **kwargs):
                    if request.full_url.endswith("/health"):
                        return Response({})
                    if request.full_url.endswith("/v1/models"):
                        return Response({"data": [{"id": "gemma-4-31b-it-qat-w4a16-ct"}]})
                    if request.full_url.endswith(("/apply-template", "/tokenize")):
                        index = state["transport_calls"]
                        state["transport_calls"] += 1
                        if transport_failure == "timeout":
                            raise TimeoutError("Synthetic transport timeout")
                        if transport_failure == "oversize":
                            return Response(b"x" * (8388608 + 1))
                        if transport_failure == "malformed":
                            return Response(b"{not JSON")
                        row = transport_rows[index // 2]
                        if request.full_url.endswith("/apply-template"):
                            render = common.load(common.check(row["render"]))
                            if transport_failure == "prompt":
                                render["prompt"] += "changed"
                            return Response(render)
                        tokens = common.load(common.check(row["tokens"]))
                        if transport_failure == "tokens":
                            tokens[0] += 1
                        return Response({"tokens": tokens})
                    index = state["generations"]
                    state["generations"] += 1
                    capture = state["capture"]
                    capture.sequence += 1
                    if fail_at == index:
                        raise TimeoutError("Synthetic interrupted generation")
                    slot = schedule[index]
                    fixture = next(f for f in fixtures if f["id"] == slot["fixture"])
                    passed = outcomes(slot)
                    if not passed:
                        function, args = "submit_patch", {}
                    elif fixture["expected_action_class"] == "replay_original":
                        function, args = "run_command", {"command": fixture["original_command"]}
                    else:
                        function, args = "read_file", {"filepath": "/tmp/repro.py"}
                    result = {"choices": [{"finish_reason": "length" if truncated else "tool_calls", "message": {"tool_calls": [{"function": {"name": function, "arguments": json.dumps(args)}}]}}],
                              "usage": {"completion_tokens": 10, "prompt_tokens": 30}, "__verbose": {"stop_type": "eos"}}
                    common.save(capture.output / f"{capture.sequence:04d}-meta.json", {"complete": True, "generation_forwarded": True, "arguments": {"clean": True}, "usage": result["usage"]})
                    return Response(result)

            with ExitStack() as stack:
                stack.enter_context(patch.object(launch, "HERE", folder))
                stack.enter_context(patch.object(launch.urllib.request, "build_opener", return_value=Opener()))
                stack.enter_context(patch.object(launch.subprocess, "Popen", return_value=Process()))
                stack.enter_context(patch.object(e03j_forward_decoder, "ForwardDecoder", Decoder))
                stack.enter_context(patch.object(e03j_live_key_proxy, "LiveKeyProxy", Capture))
                stack.enter_context(patch.object(gguf_speed_trial, "gpu_state", return_value={"total_mib": 24564, "used_mib": 0}))
                stack.enter_context(redirect_stdout(io.StringIO()))
                launch.execute()
            result = common.load(folder / "results.json")
            self.assertEqual(state["terminations"], 1)
            self.assertEqual(state["decoder_closes"], 0 if transport_failure or setup_seconds == 0 else 1)
            self.assertEqual(state["capture_closes"], 0 if transport_failure or setup_seconds == 0 else 1)
            return state, result

    def test_tie_stops_after_twelve(self):
        state, result = self.simulate(lambda slot: True)
        self.assertEqual(state["generations"], 12)
        self.assertEqual(result["decision"], "REJECTED_BY_FROZEN_ADHERENCE_GATE")
        self.assertEqual(len(result["unscheduled_continuations_unrun"]), 12)

    def test_survivor_repeats_whole_panel(self):
        state, result = self.simulate(lambda slot: slot["arm"] == "replay")
        self.assertEqual(state["generations"], 24)
        self.assertEqual(result["physical_requests"], 24)
        self.assertEqual(result["unknown_token_requests"], 0)
        self.assertTrue(result["accounting_complete"])
        self.assertEqual(result["decision"], "REPEATED_SYNTHETIC_ADHERENCE_SURVIVOR")
        self.assertEqual(len(result["stable_win_fixtures"]), 6)
        self.assertFalse(result["promotion_eligible"])
        self.assertEqual(state["transport_calls"], 24)

    def test_paired_loss_blocks_repeat(self):
        state, result = self.simulate(lambda slot: slot["arm"] == "b00")
        self.assertEqual(state["generations"], 12)
        self.assertEqual(len(result["panels"][0]["losses"]), 6)

    def test_interruption_does_not_retry(self):
        state, result = self.simulate(lambda slot: True, fail_at=2)
        self.assertEqual(state["generations"], 3)
        self.assertEqual(result["decision"], "INCONCLUSIVE_INFRASTRUCTURE")
        self.assertEqual(len(result["rows"]), 3)
        self.assertEqual(result["unaccounted_api_requests"], 1)
        self.assertEqual(result["unknown_token_requests"], 1)
        self.assertFalse(result["accounting_complete"])

    def test_truncation_blocks_repeat(self):
        state, result = self.simulate(lambda slot: True, truncated=True)
        self.assertEqual(state["generations"], 12)
        self.assertEqual(result["decision"], "INCONCLUSIVE_OUTPUT_CONTRACT")

    def test_template_failure_prevents_generation_and_cleans_up(self):
        state, result = self.simulate(lambda slot: True, transport_failure="prompt")
        self.assertEqual(state["generations"], 0)
        self.assertEqual(state["transport_calls"], 1)
        self.assertEqual(result["decision"], "INCONCLUSIVE_INFRASTRUCTURE")
        self.assertEqual(len(result["unscheduled_continuations_unrun"]), 24)
        self.assertEqual(result["physical_requests"], 0)

    def test_token_mismatch_prevents_generation(self):
        state, result = self.simulate(lambda slot: True, transport_failure="tokens")
        self.assertEqual(state["generations"], 0)
        self.assertEqual(state["transport_calls"], 2)

    def test_transport_timeout_has_no_retry(self):
        state, result = self.simulate(lambda slot: True, transport_failure="timeout")
        self.assertEqual(state["generations"], 0)
        self.assertEqual(state["transport_calls"], 1)

    def test_setup_budget_prevents_generation(self):
        state, result = self.simulate(lambda slot: True, setup_seconds=0)
        self.assertEqual(state["generations"], 0)
        self.assertEqual(state["transport_calls"], 0)

    def test_transport_output_budget_prevents_generation(self):
        state, result = self.simulate(lambda slot: True, transport_failure="oversize")
        self.assertEqual(state["generations"], 0)
        self.assertEqual(state["transport_calls"], 1)

    def test_malformed_transport_response_prevents_generation(self):
        state, result = self.simulate(lambda slot: True, transport_failure="malformed")
        self.assertEqual(state["generations"], 0)
        self.assertEqual(state["transport_calls"], 1)

    def test_missing_cpu_transport_evidence_blocks(self):
        with tempfile.TemporaryDirectory(dir=common.HERE) as folder:
            with self.assertRaises(FileNotFoundError):
                transport.verify_cpu_receipt(Path(folder), common.load(common.HERE / "plan.json"))

    def test_token_contract_rejects_wrong_types_and_context_overflow(self):
        for tokens in [[], [True], [-1], ["1"], None]:
            with self.subTest(tokens=tokens), self.assertRaises(ValueError):
                transport.validate_tokens(tokens, 32768, 384)
        with self.assertRaises(ValueError):
            transport.validate_tokens([1] * 32768, 32768, 384)

    def test_wire_correction_preserves_all_other_fields(self):
        original = {"messages": [{"role": "assistant", "content": None, "reasoning_content": None,
                                   "tool_calls": [{"id": "keep", "function": {"arguments": "{}"}}]},
                                  {"role": "assistant", "reasoning_content": "keep me"}], "temperature": 0.2}
        corrected = omit_null_reasoning(original)
        self.assertIn("reasoning_content", original["messages"][0])
        self.assertNotIn("reasoning_content", corrected["messages"][0])
        self.assertIsNone(corrected["messages"][0]["content"])
        self.assertEqual(corrected["messages"][0]["tool_calls"], original["messages"][0]["tool_calls"])
        self.assertEqual(corrected["messages"][1]["reasoning_content"], "keep me")
        self.assertEqual(corrected["temperature"], 0.2)
        self.assertEqual(omit_null_reasoning(corrected), corrected)

    def test_partial_edit_and_double_quotes_are_valid_fixture_repairs(self):
        fixtures = common.load(common.HERE / "fixtures.json")
        def response(args):
            return {"choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": [{"function": {"name": "edit_file", "arguments": json.dumps(args)}}]}}]}
        args = {"filepath": "/tmp/repro.py", "old_string": "== 5", "new_string": "== 2"}
        self.assertTrue(common.grade(fixtures[4], response(args), {"clean": True})["passed"])
        args = {"filepath": "/tmp/repro.py", "old_string": "{'tag': ['a', 'b']}", "new_string": '[("tag", "a"), ("tag", "b")]'}
        self.assertTrue(common.grade(fixtures[5], response(args), {"clean": True})["passed"])


if __name__ == "__main__":
    unittest.main()
