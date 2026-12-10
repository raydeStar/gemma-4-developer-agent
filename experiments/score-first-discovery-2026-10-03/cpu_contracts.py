"""Exact v28 archive checks with the existing imaginary-sandbox fixtures."""
from __future__ import annotations
import asyncio
import hashlib
import importlib.util
import json
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def load_fixture_library():
    """Reuse CPU helpers only; its campaign/main function is never called."""
    source = ROOT / "experiments/runtime-contract-2026-10-03/probe.py"
    spec = importlib.util.spec_from_file_location("discovery_cpu_fixtures", source)
    module = importlib.util.module_from_spec(spec)
    with patch.object(sys, "argv", [str(source), "--profile", "v28", "--receipt", "unused.json"]):
        spec.loader.exec_module(module)
    module.HERE = HERE
    return module, source

async def main():
    started = time.perf_counter()
    f, fixture_source = load_fixture_library()
    import yaml
    import swegemma.context as context_module
    from swegemma.config import EvalConfig
    plan = json.loads((HERE / "discovery-plan.json").read_text())
    cases = []
    physical = []
    extracted = {}
    configs = {}
    compiled = {}
    original_generate = f.ScriptedModel.generate_content_async

    async def captured_generate(self, request, stream=False):
        label = self._capture_key
        index = self._calls
        event = {"id": len(physical)+1, "case": label, "started_cpu_seconds": time.perf_counter()-started,
                 "kind": "summary" if label.endswith(":summary") else "root", "state": "STARTED",
                 "tool_declarations": f.safe_dump(request.config.tools) if request.config else None,
                 "request_sha256": hashlib.sha256(json.dumps(f.safe_dump(request), sort_keys=True,
                         default=str).encode()).hexdigest(), "completion_tokens": None}
        physical.append(event)
        item = self._script[index] if index < len(self._script) else {}
        if "virtual_elapsed" in item:
            virtual_clock[0] = item["virtual_elapsed"]
        try:
            if item.get("stall"):
                await asyncio.sleep(0.1)
            async for response in original_generate(self, request, stream):
                event.update(state="COMPLETED", completion_tokens=response.usage_metadata.candidates_token_count)
                yield response
        except asyncio.CancelledError:
            event.update(state="CANCELLED", completion_tokens=None)
            raise
        finally:
            event["finished_cpu_seconds"] = time.perf_counter()-started

    f.ScriptedModel.generate_content_async = captured_generate
    virtual_clock = [0.0]

    async def observe(name, arm, script, *, compaction=False, virtual=False, cancellation=False):
        cfg = configs[arm]
        def config_factory(**kwargs):
            kwargs.update(submission_dir=extracted[arm], **cfg)
            return EvalConfig(**kwargs)
        virtual_clock[0] = 0.0
        real_timeout = asyncio.timeout
        with patch.object(f, "EvalConfig", config_factory):
            if virtual:
                with patch.object(context_module, "time", SimpleNamespace(
                        perf_counter=lambda: virtual_clock[0], time=time.time)):
                    result = await f.harness(script, case=name, compaction=compaction)
            elif cancellation:
                # Scale only the wall-clock fixture, never the submitted configuration.
                with patch.object(f.agent_runner.asyncio, "timeout", lambda seconds: real_timeout(seconds/60000)):
                    result = await f.harness(script, case=name, compaction=compaction)
            else:
                result = await f.harness(script, case=name, compaction=compaction)
        requests = [r for r in physical if r["case"] in (name, name+":summary")]
        result.update(physical_requests=len(requests), completion_tokens=sum(r["completion_tokens"] or 0 for r in requests),
                      unknown_token_requests=sum(r["completion_tokens"] is None for r in requests),
                      trace_sha256=hashlib.sha256(json.dumps(result["trace"], sort_keys=True).encode()).hexdigest())
        result.pop("model_requests"); result.pop("summary_requests")
        result["budget_errors_in_trace"] = json.dumps(result["trace"]).count("BudgetExceeded")
        result.pop("trace")
        result.pop("simulated_commands")
        cases.append({"id": name, "arm": arm, "observed": result})
        return result

    with tempfile.TemporaryDirectory(prefix="gemma-budget-cpu-") as temporary:
        for arm, bundle in plan["bundles"].items():
            archive_path = ROOT / bundle["archive"]["path"]
            assert sha(archive_path) == bundle["archive"]["sha256"]
            directory = Path(temporary) / arm
            directory.mkdir()
            with zipfile.ZipFile(archive_path) as archive:
                assert set(archive.namelist()) == {"agent.yaml", "eval_config.yaml"}
                for name in archive.namelist():
                    raw = archive.read(name)
                    assert hashlib.sha256(raw).hexdigest() == bundle["members"][name]["sha256"]
                    (directory/name).write_bytes(raw)
            extracted[arm] = directory
            configs[arm] = yaml.safe_load((directory/"eval_config.yaml").read_text())["evaluation"]
            assert configs[arm] == bundle["limits"]
            ctx = f.SwegemmaContext(task_id="synthetic_compile", repo="synthetic/toy")
            limits, constraints = f.build_submission_limits()
            agent = f.compile_submission(directory, tool_registry=ctx.create_tools(),
                model_registry=f.model_registry(f.ScriptedModel([])), limits=limits, generation_constraints=constraints)
            compiled[arm] = {"archive_sha256": sha(archive_path), "compiled": True,
                "model": agent.model.model, "instruction": agent.instruction,
                "generation": f.safe_dump(agent.generate_content_config),
                "tools": [tool.__name__ for tool in agent.tools], "limits": configs[arm]}
        assert compiled["b00"]["generation"] == compiled["time6"]["generation"] == compiled["turns80"]["generation"]
        normal = [{"call":"read_file", "args":{"filepath":"toy.py"}}, {"call":"submit_patch"}, {"text":"done"}]
        reads = [{"call":"read_file", "args":{"filepath":"toy.py"}}] * 90
        free = [{"call":"get_status"}] * 90
        for arm in compiled:
            r = await observe(arm+"-normal", arm, normal)
            r["contract_pass"] = r["returned_patch"] == f.PATCH_TEXT and r["error"] is None and r["sandbox_stop_calls"] == 1
            r = await observe(arm+"-turns", arm, free)
            r["contract_pass"] = r["counted_llm_calls"] == configs[arm]["max_turns"] and r["sandbox_stop_calls"] == 1 and r["returned_patch"] == f.PATCH_TEXT
            r = await observe(arm+"-charged-tools", arm, reads)
            r["tool_cap_pass"] = r["tool_calls_used"] <= 60
            r["prompt_termination_pass"] = r["physical_requests"] <= 61
            r["contract_pass"] = r["tool_cap_pass"] and r["prompt_termination_pass"]
            r = await observe(arm+"-deadline-cancellation", arm, [{"text":"never completed", "stall":True}], cancellation=True)
            r["contract_pass"] = r["returned_patch"] == f.PATCH_TEXT and r["sandbox_stop_calls"] == 1 and r["unknown_token_requests"] == 1 and "timeout" in (r["error"] or "").lower() and any(p["case"] == arm+"-deadline-cancellation" and p["state"] == "CANCELLED" for p in physical)
        steps = [{"call":"get_status", "virtual_elapsed":239},
                 {"call":"get_status", "virtual_elapsed":241}, {"call":"submit_patch", "virtual_elapsed":300}, {"text":"done", "virtual_elapsed":301}]
        for arm in ("b00", "time6"):
            r = await observe(arm+"-time-boundary", arm, steps, virtual=True)
            r["contract_pass"] = ("timeout" in (r["error"] or "").lower()) if arm == "b00" else r["error"] is None and r["patch_submitted"]
        r = await observe("time6-six-minute-boundary", "time6", [
            {"call":"get_status", "virtual_elapsed":359}, {"call":"get_status", "virtual_elapsed":361}], virtual=True)
        r["contract_pass"] = "timeout" in (r["error"] or "").lower() and r["sandbox_stop_calls"] == 1
        r = await observe("all-physical-compaction", "time6", reads[:4]+normal[1:], compaction=True)
        r["contract_pass"] = r["summary_calls"] > 0 and r["physical_requests"] == r["counted_llm_calls"]+r["summary_calls"] and r["unknown_token_requests"] == 0 and r["completion_tokens"] == 3*r["physical_requests"]
        r = await observe("shared-post-submit-exception", "b00", [{"call":"submit_patch"}, {"call":"undeclared_synthetic_tool"}])
        r["known_shared_defect_confirmed"] = r["context_patch"] == f.PATCH_TEXT and r["returned_patch"] != f.PATCH_TEXT
        r["contract_pass"] = r["known_shared_defect_confirmed"]

    receipt = {"plan_sha256": sha(HERE/"discovery-plan.json"), "script_sha256":sha(__file__),
        "fixture_source_sha256":sha(fixture_source), "compiled":compiled, "cases":cases,
        "physical_requests":physical, "measurement":"SYNTHETIC_CPU_NOT_DEVELOPMENT_EVIDENCE",
        "real_model_requests":0, "real_sandbox_commands":0, "blocked_operations":f.blocked_operations,
        "cpu_elapsed_seconds":time.perf_counter()-started,
        "discovery_contracts": {"time6":"PASS" if all(c["observed"]["contract_pass"] for c in cases if c["arm"]=="time6") else "FAIL",
            "turns80":"PASS" if all(c["observed"]["contract_pass"] for c in cases if c["arm"]=="turns80") else "REJECTED_NEWLY_EXPOSED_TOOL_BUDGET_TERMINATION"}}
    with (HERE/"cpu-receipt-r2.json").open("x",encoding="utf-8") as stream:
        json.dump(receipt,stream,indent=2); stream.write("\n")
    print(json.dumps({"compiled":list(compiled), "cases": [(c["id"],c["observed"]["contract_pass"],c["observed"]["physical_requests"]) for c in cases],
        "contracts":receipt["discovery_contracts"], "cpu_seconds":receipt["cpu_elapsed_seconds"], "blocked_operations":f.blocked_operations}))

if __name__ == "__main__":
    asyncio.run(main())
