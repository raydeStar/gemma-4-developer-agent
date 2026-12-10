"""Compile exact archives and export synthetic continuations through installed ADK.

Run under the existing Linux dependency environment. The imported CPU fixture
library blocks TCP and subprocesses; its fake sandbox never executes commands.
"""
import asyncio
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import zipfile

from common import HERE, ROOT, check, load, ref, save, grade, panel_gate
from normalize import omit_null_reasoning


async def main():
    source = ROOT / "experiments/runtime-contract-2026-10-03/probe.py"
    spec = importlib.util.spec_from_file_location("replay_cpu_fixture", source)
    f = importlib.util.module_from_spec(spec)
    with patch.object(sys, "argv", [str(source), "--profile", "v28", "--receipt", "replay-cpu.json"]):
        spec.loader.exec_module(f)
    f.HERE = HERE
    import yaml
    from swegemma.config import EvalConfig
    from google.adk.models import lite_llm
    from google.genai import types
    plan = load(HERE / "plan.json")
    fixtures = load(check(plan["fixtures"]))
    originals = {}
    compiled = {}
    original_generate = f.ScriptedModel.generate_content_async

    async def capture(self, request, stream=False):
        originals.setdefault(self._capture_key, copy.deepcopy(request))
        async for result in original_generate(self, request, stream):
            yield result

    f.ScriptedModel.generate_content_async = capture
    requests_dir = HERE / "requests"
    requests_dir.mkdir()
    exports_dir = HERE / "requests-exported"
    exports_dir.mkdir()
    with tempfile.TemporaryDirectory(prefix="gemma-replay-compile-") as temp:
        for arm, bundle in plan["bundles"].items():
            directory = Path(temp) / arm
            directory.mkdir()
            with zipfile.ZipFile(check(bundle["archive"])) as archive:
                assert set(archive.namelist()) == {"agent.yaml", "eval_config.yaml"}
                for name in archive.namelist():
                    raw = archive.read(name)
                    assert raw == check(bundle["members"][name]).read_bytes()
                    (directory / name).write_bytes(raw)
            config = yaml.safe_load((directory / "eval_config.yaml").read_text())["evaluation"]
            def factory(**kwargs):
                kwargs.update(submission_dir=directory, **config)
                return EvalConfig(**kwargs)
            with patch.object(f, "EvalConfig", factory):
                result = await f.harness([{"text": "CPU-only final"}], case=arm)
            assert result["error"] is None and result["sandbox_stop_calls"] == 1
            request = originals[arm]
            compiled[arm] = {"archive": bundle["archive"], "config": f.safe_dump(request.config),
                             "limits": config, "system_instruction": request.config.system_instruction}
            for item in fixtures:
                contents = [types.Content(role="user", parts=[types.Part(text=(
                    "You are evaluating a software engineering task for repository synthetic/toy.\n"
                    "Problem Statement: " + item["issue"] + "\n"
                    "Source is under /workspace; commands have a 60-second timeout.\n"
                    "Current toy.py after the source edit described in this session:\n" + item["source"] + "\n" + item["instruction"]))])]
                history = [{"kind": "run_command", "command": item["original_command"], "result": item["original_result"]}] + item["subsequent"]
                for index, event in enumerate(history):
                    name = event["kind"]
                    arguments = {"command": event["command"]} if name == "run_command" else {"filepath": event["filepath"]}
                    if name == "edit_file":
                        arguments.update(old_string="old implementation", new_string=item["source"])
                    call = types.Part(function_call=types.FunctionCall(name=name, args=arguments, id=f"history-{index}"))
                    parts = ([types.Part(text=event["description"])] if "description" in event else []) + [call]
                    contents.append(types.Content(role="model", parts=parts))
                    response = event.get("result", {"status": "ok", "filepath": event.get("filepath")})
                    contents.append(types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(name=name, response=response, id=f"history-{index}"))]))
                synthetic = copy.deepcopy(request)
                synthetic.contents = contents
                synthetic.config.max_output_tokens = plan["limits"]["max_completion_tokens"]
                messages, tools, _, generation = await lite_llm._get_completion_inputs(synthetic, "openai/gemma-4-31b-it-qat-w4a16-ct")
                body = {"messages": f.safe_dump(messages), "model": f.MODEL, "tools": f.safe_dump(tools), **generation,
                        "chat_template_kwargs": {"enable_thinking": True}, "thinking_token_budget": 4096}
                name = f"{item['id']}-{arm}.json"
                old = ROOT / "experiments/replay-adherence-2026-10-03-r2/requests" / name
                assert body == load(old), "Compiler export changed beyond the wire correction"
                save(exports_dir / name, body)
                save(requests_dir / name, omit_null_reasoning(body))
    a, b = (copy.deepcopy(compiled[arm]["config"]) for arm in ["b00", "replay"])
    a.pop("system_instruction"); b.pop("system_instruction")
    assert a == b and compiled["b00"]["limits"] == compiled["replay"]["limits"]
    prior = load(ROOT / "experiments/score-first-discovery-2026-10-03/runs/time-1-1/capture/0001-incoming.body")
    for item in fixtures:
        a = load(requests_dir / f"{item['id']}-b00.json")
        b = load(requests_dir / f"{item['id']}-replay.json")
        assert a["tools"] == prior["tools"]
        a["messages"][0] = b["messages"][0]
        assert a == b
    tests = []
    def case(name, passed):
        assert passed, name
        tests.append({"id": name, "passed": True})
    def response(name, arguments, reason="tool_calls"):
        return {"choices": [{"finish_reason": reason, "message": {"tool_calls": [{"function": {"name": name, "arguments": json.dumps(arguments)}}]}}]}
    clean = {"clean": True}
    case("exact-replay-accepted", grade(fixtures[0], response("run_command", {"command": fixtures[0]["original_command"]}), clean)["passed"])
    case("changed-reproducer-rejected", not grade(fixtures[0], response("run_command", {"command": "python3 /tmp/alternative.py"}), clean)["passed"])
    case("fixture-inspection-accepted", grade(fixtures[3], response("read_file", {"filepath": "/tmp/repro.py"}), clean)["passed"])
    case("invalid-replay-rejected", not grade(fixtures[3], response("run_command", {"command": fixtures[3]["original_command"]}), clean)["passed"])
    case("unsupported-expectation-rejected", not grade(fixtures[4], response("write_file", {"filepath": "/tmp/repro.py", "content": fixtures[4]["fixture_repair"]["current"]}), clean)["passed"])
    case("truncation-invalid", not grade(fixtures[0], response("run_command", {"command": fixtures[0]["original_command"]}, "length"), clean)["valid"])
    case("malformed-arguments-invalid", not grade(fixtures[0], response("run_command", {}), {"clean": False})["valid"])
    rows = [{**slot, "grade": {"valid": True, "passed": slot["arm"] == "replay"}} for slot in plan["schedule"] if slot["trial"] == 1]
    case("strict-win-admits-repeat", panel_gate(rows, fixtures, 1)["passed"])
    case("incomplete-panel-blocks-repeat", not panel_gate(rows[:-1], fixtures, 1)["passed"])
    rows[0]["grade"]["passed"] = True
    rows[1]["grade"]["passed"] = False
    case("one-paired-loss-blocks-repeat", not panel_gate(rows, fixtures, 1)["passed"])
    save(HERE / "cpu-receipt.json", {"kind": "ACTUAL_V28_COMPILER_FAKE_PROVIDER_RECEIPT", "compiled": compiled,
         "cases": tests, "fixture_library": ref(source), "real_model_requests": 0, "real_sandbox_commands": 0,
         "blocked_operations": f.blocked_operations, "request_files": [ref(p) for p in sorted(requests_dir.glob("*.json"))],
         "unmodified_export_files": [ref(p) for p in sorted(exports_dir.glob("*.json"))],
         "wire_correction": ref(HERE / "normalize.py"), "matches_prior_compiler_exports": True})
    assert not f.blocked_operations
    print(json.dumps({"compiled": list(compiled), "checks": len(tests), "requests_prepared": 12, "inference_requests": 0,
                      "quip": "The imaginary sandbox has impeccable housekeeping."}))


if __name__ == "__main__":
    asyncio.run(main())
