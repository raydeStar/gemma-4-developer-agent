"""Bounded local Gemma first-action probe. Default mode is CPU-only preflight."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.request

from common import HERE, ROOT, check, load, ref, save, grade, panel_gate
from normalize import omit_null_reasoning
from transport import verify_cpu_receipt, verify_live_transport


def preflight():
    seal = load(HERE / "seal.json")
    for item in seal["inputs"]:
        check(item)
    plan = load(HERE / "plan.json")
    previous = load(check(plan["continuation"]["previous_plan"]))
    for field in ["schedule", "limits", "gate", "rubric_before", "hypothesis"]:
        if plan[field] != previous[field]:
            raise ValueError("Frozen comparison changed: " + field)
    for field in ["previous_result", "diagnosis", "diagnosis_inventory"]:
        check(plan["continuation"][field])
    preservation = load(HERE / "preservation-receipt.json")
    for item in preservation["r2_current_artifacts"] + preservation["audit_refs"]:
        check(item)
    for arm, bundle in plan["bundles"].items():
        for name, item in {"archive": bundle["archive"], **bundle["members"]}.items():
            old = previous["bundles"][arm]["archive"] if name == "archive" else previous["bundles"][arm]["members"][name]
            if item["sha256"] != old["sha256"]:
                raise ValueError("Archive/member changed")
    expected_requests = {f"{s['fixture']}-{s['arm']}.json" for s in plan["schedule"]}
    if {p.name for p in (HERE / "requests").glob("*.json")} != expected_requests:
        raise ValueError("Request inventory differs")
    for name in expected_requests:
        old = load(ROOT / "experiments/replay-adherence-2026-10-03-r2/requests" / name)
        if load(HERE / "requests" / name) != omit_null_reasoning(old):
            raise ValueError("Request changed beyond null reasoning omission")
    for item in plan["metadata_refs"] + plan["protected_refs"] + plan["prior_artifact_refs"]:
        check(item)
    frozen = sorted(item["path"] for item in plan["metadata_refs"] if item["path"].endswith("/ledger.jsonl"))
    current = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "experiments").rglob("ledger.jsonl"))
    if frozen != current:
        raise ValueError("Consumption ledger set changed")
    if (HERE / "runs").exists() or (HERE / "results.json").exists():
        raise ValueError("An attempt already exists; no automatic restart")
    runtime = load(HERE / "runtime.json")
    for category in ["assets", "support", "source_receipts", "v28_wheels"]:
        for item in runtime[category]:
            check(item)
    verify_cpu_receipt(HERE, plan)
    return {"ready": True, "kind": "CPU_ONLY_PREFLIGHT", "inference_requests": 0,
            "archive_sha256": plan["bundles"]["replay"]["archive"]["sha256"],
            "first_panel": 12, "conditional_repeat": 12, "aggregate_request_seconds": 480,
            "output": str(HERE / "runs"), "new_competition_tasks": 0,
            "gpu_execution_held_until_user_ok": True, "native_cpu_transport_passed": True,
            "live_transport_requests_planned": 24, "live_transport_qualified": False}


def execute():
    if os.name != "nt":
        raise RuntimeError("Use the Windows owner for this pinned model profile")
    plan = load(HERE / "plan.json")
    runtime = load(HERE / "runtime.json")
    fixtures = load(HERE / "fixtures.json")
    output = HERE / "runs"
    output.mkdir()
    save(output / "binding.json", {"seal": ref(HERE / "seal.json"), "plan": ref(HERE / "plan.json"),
                                   "started_at_utc": datetime.now(timezone.utc).isoformat(),
                                   "provider_retries": 0, "server_retries": 0,
                                   "continuation": plan.get("continuation"),
                                   "gpu_ready_authorization": "--gpu-ready-authorized" in sys.argv})
    sys.path.insert(0, str(ROOT / "official/probes"))
    from e03j_forward_decoder import ForwardDecoder
    from e03j_live_key_proxy import LiveKeyProxy
    from gguf_speed_trial import gpu_state
    server = decoder = capture = None
    rows, panels = [], []
    error = None
    phases = {"setup_seconds": 0, "request_seconds": 0, "cleanup_seconds": 0}
    started = time.perf_counter()
    request_start = None
    server_port, proxy_port = 18031, 18032
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        for port in [server_port, proxy_port]:
            with socket.socket() as guard:
                guard.bind(("127.0.0.1", port))
        before = gpu_state()
        save(output / "gpu-before.json", before)
        if before["total_mib"] - before["used_mib"] < 21500:
            raise RuntimeError("Insufficient free VRAM; existing processes preserved")
        command = runtime["command_template"].copy()
        command[command.index("--host") + 1] = "127.0.0.1"
        command[command.index("--port") + 1] = str(server_port)
        command[command.index("--alias") + 1] += ",gemma-4-31b-it-qat-w4a16-ct"
        save(output / "server-command.json", command)
        token = secrets.token_hex(32)
        env = os.environ.copy()
        env["LLAMA_API_KEY"] = token
        with (output / "server.log").open("x", encoding="utf-8") as log:
            server = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT,
                                      creationflags=subprocess.CREATE_NO_WINDOW)
        save(output / "ownership.json", {"pid": server.pid, "command": command, "parent_pid": os.getpid()})
        while time.perf_counter() - started < plan["limits"]["setup_seconds"]:
            if server.poll() is not None:
                raise RuntimeError("Owned model server exited during setup")
            try:
                request = urllib.request.Request(f"http://127.0.0.1:{server_port}/health", headers={"Authorization": "Bearer " + token})
                with opener.open(request, timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(.2)
        else:
            raise TimeoutError("Setup ceiling exceeded")
        # Verify identity through the live API before the first generation.
        request = urllib.request.Request(f"http://127.0.0.1:{server_port}/v1/models", headers={"Authorization": "Bearer " + token})
        with opener.open(request, timeout=2) as response:
            models = json.load(response)
        save(output / "loaded-models.json", models)
        if not any(item["id"] == "gemma-4-31b-it-qat-w4a16-ct" for item in models["data"]):
            raise RuntimeError("Expected alias absent from live model API")
        # Check the whole panel before spending even the first generation token.
        verify_live_transport(HERE, output, plan, opener, server_port, token, started)
        decoder = ForwardDecoder(ROOT / "official/gguf-standin/gemma-4-31B_q4_0-it.gguf", Path(command[0]).parent)
        capture = LiveKeyProxy("127.0.0.1", proxy_port, "127.0.0.1", server_port, token,
                               output / "capture", enabled=False, decoder=decoder, stop_path=output / "fatal-contract.json")
        capture.start()
        phases["setup_seconds"] = time.perf_counter() - started
        if phases["setup_seconds"] > plan["limits"]["setup_seconds"]:
            raise TimeoutError("Decoder/setup exceeded ceiling")
        request_start = time.perf_counter()
        for trial in [1, 2]:
            for slot in [s for s in plan["schedule"] if s["trial"] == trial]:
                if capture.fatal.is_set():
                    raise RuntimeError("Qualified transport contract failed")
                remaining = plan["limits"]["aggregate_request_seconds"] - (time.perf_counter() - request_start)
                if remaining <= 0:
                    raise TimeoutError("Aggregate request ceiling exhausted")
                fixture = next(item for item in fixtures if item["id"] == slot["fixture"])
                body = (HERE / "requests" / f"{slot['fixture']}-{slot['arm']}.json").read_bytes()
                sequence = capture.sequence + 1
                row = {**slot, "sequence": sequence, "request": ref(HERE / "requests" / f"{slot['fixture']}-{slot['arm']}.json"),
                       "started_at_utc": datetime.now(timezone.utc).isoformat(), "api_request_attempted": True}
                began = time.perf_counter()
                try:
                    request = urllib.request.Request(f"http://127.0.0.1:{proxy_port}/v1/chat/completions", data=body,
                                                    headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
                    with opener.open(request, timeout=min(60, remaining)) as response:
                        full = json.load(response)
                    # Forwarding finishes just before metadata persistence. Wait for
                    # this exact request's receipt, without issuing another request.
                    meta = output / "capture" / f"{sequence:04d}-meta.json"
                    until = time.perf_counter() + 2
                    while not meta.exists() and time.perf_counter() < until:
                        time.sleep(.01)
                    record = load(meta)
                    row["grade"] = grade(fixture, full, record["arguments"])
                    row["completion_tokens"] = full["usage"]["completion_tokens"]
                    row["prompt_tokens"] = full["usage"]["prompt_tokens"]
                    row["termination"] = full["__verbose"]["stop_type"]
                    row["capture_meta"] = ref(meta)
                    if row["completion_tokens"] > 384 or not record["complete"]:
                        raise RuntimeError("Output or capture ceiling failed")
                except Exception as exc:
                    row["grade"] = {"valid": False, "passed": False, "reason": "Infrastructure or response failure"}
                    row["error_type"] = type(exc).__name__
                    row["elapsed_seconds"] = time.perf_counter() - began
                    rows.append(row)
                    save(output / f"{slot['id']}.json", row)
                    raise
                row["elapsed_seconds"] = time.perf_counter() - began
                rows.append(row)
                save(output / f"{slot['id']}.json", row)
                print(json.dumps({"slot": slot["id"], "valid": row["grade"]["valid"], "passed": row["grade"]["passed"],
                                  "tokens": row["completion_tokens"], "seconds": row["elapsed_seconds"]}), flush=True)
            panel = panel_gate(rows, fixtures, trial)
            panels.append(panel)
            save(output / f"panel-{trial}.json", panel)
            if not panel["passed"]:
                break
    except Exception as exc:
        error = type(exc).__name__ + ": " + str(exc)
    finally:
        if request_start is not None:
            phases["request_seconds"] = time.perf_counter() - request_start
        elif not phases["setup_seconds"]:
            phases["setup_seconds"] = time.perf_counter() - started
        cleanup = time.perf_counter()
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
        if capture is not None:
            capture.close()
        if decoder is not None:
            decoder.close()
        phases["cleanup_seconds"] = time.perf_counter() - cleanup
    capture_records = sorted((output / "capture").glob("*-meta.json")) if (output / "capture").exists() else []
    records = [load(p) for p in capture_records]
    physical = [record for record in records if record.get("generation_forwarded") is True]
    missing_capture = max(0, len(rows) - len(records))
    def usage(record):
        value = record.get("usage")
        return value if isinstance(value, dict) else {}
    stable = sorted(set(panels[0]["wins"]) & set(panels[1]["wins"])) if len(panels) == 2 else []
    if error:
        decision = "INCONCLUSIVE_INFRASTRUCTURE"
    elif any(p["invalid"] for p in panels):
        decision = "INCONCLUSIVE_OUTPUT_CONTRACT"
    elif len(panels) == 2 and all(p["passed"] for p in panels) and stable:
        decision = "REPEATED_SYNTHETIC_ADHERENCE_SURVIVOR"
    else:
        decision = "REJECTED_BY_FROZEN_ADHERENCE_GATE"
    attempted = {row["id"] for row in rows}
    result = {"kind": "SYNTHETIC_ADHERENCE_RESULT", "decision": decision, "error": error, "panels": panels,
              "transport_receipt": ref(output / "transport-receipt.json") if (output / "transport-receipt.json").exists() else None,
              "distinct_synthetic_fixtures": len({row["fixture"] for row in rows}), "stable_win_fixtures": stable,
              "api_requests_attempted": len(rows), "physical_requests": len(physical),
              "unaccounted_api_requests": missing_capture,
              "accounting_complete": missing_capture == 0 and all(usage(r).get("completion_tokens") is not None for r in physical),
              "completion_tokens": sum(usage(r).get("completion_tokens") or 0 for r in physical),
              "unknown_token_requests": missing_capture + sum(usage(r).get("completion_tokens") is None for r in physical),
              "request_records": [ref(p) for p in capture_records], "rows": rows,
              "unscheduled_continuations_unrun": [slot for slot in plan["schedule"] if slot["id"] not in attempted],
              "phases": phases, "owned_total_seconds": time.perf_counter() - started,
              "server_exit_code": server.poll() if server is not None else None,
              "owned_process_cleanup_complete": server is None or server.poll() is not None,
              "promotion_eligible": False, "repository_task_runs": 0, "leaderboard_gain": None,
              "false_rejection_rate": None, "finished_at_utc": datetime.now(timezone.utc).isoformat(),
              "next_action": "Research is required before a repository task screen: adherence is not controlled repair benefit."}
    save(HERE / "results.json", result)
    print(json.dumps({"decision": decision, "physical_requests": result["physical_requests"], "completion_tokens": result["completion_tokens"],
                      "panels": panels, "phases": phases, "quip": "The bill and the verdict travel together."}), flush=True)


if __name__ == "__main__":
    if "--execute" in sys.argv and "--gpu-ready-authorized" not in sys.argv:
        raise ValueError("GPU execution is held until the user's explicit OK")
    print(json.dumps(preflight(), indent=2), flush=True)
    if "--execute" in sys.argv:
        execute()
