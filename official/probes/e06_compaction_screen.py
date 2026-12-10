"""Frozen E06 no-write-file candidate/repeat admission."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from audit_patch_quality import patch_entries
from e03_schema_render_probe import ROOT, sha
from gguf_speed_trial import save


NEUTRAL_ARM = ROOT / "runs/gguf-bench-e05-compaction-fastapi_14482-r1-20260926t131413184625z"
NEUTRAL_RECEIPT_SHA = "37c3fd8d4be83103bf2030cb81a321c98a4c3b25519907b764e422db670e8158"
NEUTRAL_AUDIT = ROOT / "runs/e05b-compaction-observer-audit-20260926.json"
NEUTRAL_AUDIT_SHA = "c78b8d3c54aee1b98fde9603e1f884b64579f56e44edee92ad1afaabc689c832"


def main() -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / "runs" / ("e06-no-write-file-" + stamp)
    output.mkdir()
    probes = ROOT / "official/probes"
    sources = [
        Path(__file__),
        ROOT / "E06-no-write-file.md",
    ] + [
        probes / name
        for name in (
            "e06_compaction_runner.py",
            "e06_compaction_wsl.py",
            "compaction_capture_evidence.py",
            "tool_capture_evidence.py",
            "verify_e06_candidate.py",
            "e05_compaction_eval.py",
            "e05_compaction_proxy.py",
            "e03j_live_key_proxy.py",
            "e03j_forward_decoder.py",
            "e03j_owned_process.py",
            "e03i_offline_gate_audit.py",
            "e03_grammar_mask_canaries.py",
            "e03_live_key_proxy.py",
            "e03_declared_key_grammar.py",
            "e03_prefix_fidelity.py",
            "http_capture_proxy.py",
            "audit_patch_quality.py",
            "bench_ledger.py",
            "gguf_speed_trial.py",
            "e03_schema_render_probe.py",
        )
    ]
    sources += [
        ROOT / "official/local-compat-bundle/e03i-live-key-source/tools/server" / name
        for name in ("server-common.cpp", "server-context.cpp")
    ]
    source_hashes = {str(path): sha(path) for path in sources}
    for path in sources:
        (output / path.name).write_bytes(path.read_bytes())

    baseline_agent = (ROOT / "submissions/e0-neutral/agent.yaml").read_bytes()
    candidate_agent = (ROOT / "submissions/e06-no-write-file/agent.yaml").read_bytes()
    removed_line = b"  - write_file\n"
    if (baseline_agent.count(removed_line) != 1
            or candidate_agent != baseline_agent.replace(removed_line, b"", 1)
            or sha(ROOT / "submissions/e06-no-write-file/agent.yaml")
            != "8ba3c8b908bb220685451ac71db5c995aa3a41833f8aa2605533c7e1660c1428"
            or (ROOT / "submissions/e06-no-write-file/eval_config.yaml").read_bytes()
            != (ROOT / "submissions/e0-neutral/eval_config.yaml").read_bytes()):
        raise RuntimeError("E06 is not the frozen B00-minus-write_file candidate")

    neutral_receipt = json.loads((NEUTRAL_ARM / "receipt.json").read_text(encoding="utf-8"))
    neutral_audit = json.loads(NEUTRAL_AUDIT.read_text(encoding="utf-8"))
    neutral_result = neutral_receipt.get("wsl", {}).get("result", {})
    neutral_bound = {
        "arm": str(NEUTRAL_ARM.relative_to(ROOT)),
        "receipt_sha256": sha(NEUTRAL_ARM / "receipt.json"),
        "audit": str(NEUTRAL_AUDIT.relative_to(ROOT)),
        "audit_sha256": sha(NEUTRAL_AUDIT),
        "strict_pass": neutral_result.get("resolved") is True
        and neutral_result.get("test_exit_code") == 0
        and not neutral_result.get("error"),
        "argument_clean": not neutral_receipt.get("http_capture", {}).get("argument_errors"),
        "compaction_qualified": neutral_audit.get("outcome") == "qualified",
    }
    if (
        neutral_bound["receipt_sha256"] != NEUTRAL_RECEIPT_SHA
        or neutral_bound["audit_sha256"] != NEUTRAL_AUDIT_SHA
        or not all(
            neutral_bound[key]
            for key in ("strict_pass", "argument_clean", "compaction_qualified")
        )
    ):
        raise RuntimeError("Frozen E05 neutral control or observer audit changed")

    schedule = [
        {
            "arm": "no-write-file",
            "submission": "e06-no-write-file",
            "trial": 2,
            "task": "fastapi_14482",
            "run_name": "gguf-bench-e06-no-write-file-fastapi_14482-r2-"
            + stamp.lower(),
        },
        {
            "arm": "no-write-file",
            "submission": "e06-no-write-file",
            "trial": 3,
            "task": "fastapi_14482",
            "run_name": "gguf-bench-e06-no-write-file-fastapi_14482-r3-"
            + stamp.lower(),
        },
    ]
    pinned = [
        ROOT / "benchmarks/dev-v2.json",
        ROOT / "submissions/e0-neutral/agent.yaml",
        ROOT / "submissions/e0-neutral/eval_config.yaml",
        ROOT / "submissions/e06-no-write-file/agent.yaml",
        ROOT / "submissions/e06-no-write-file/eval_config.yaml",
        ROOT / "official/local-compat-bundle/e03i-live-key-runtime/llama-server-impl.dll",
    ]
    save(
        output / "manifest.json",
        {
            "experiment": "E06-no-write-file",
            "revision": 1,
            "lane": "harness-capability-tool-set",
            "bound_neutral": neutral_bound,
            "schedule": schedule,
            "source_sha256": source_hashes,
            "pinned_sha256": {str(path): sha(path) for path in pinned},
            "repeat_admission": "candidate strict pass plus exact five-tool declaration, no write_file emission, clean arguments, patch and compaction",
            "promotion": False,
            "security_workflows": False,
            "kaggle_operations": False,
        },
    )
    receipt = {"status": "running", "bound_neutral": neutral_bound, "rows": []}
    began = time.monotonic()
    print(f"Frozen E06 receipts: {output}; the five-tool ledger is sealed.", flush=True)
    try:
        for item in schedule:
            if time.monotonic() - began > 1100:
                receipt["status"] = "partial-admission-budget"
                break
            if item["trial"] == 3 and not receipt["rows"][0]["candidate_gate_passed"]:
                receipt["status"] = "rejected-task-gate-no-repeat"
                break
            if any(sha(Path(path)) != digest for path, digest in source_hashes.items()):
                raise RuntimeError("Frozen E06 implementation changed between candidate repeats")
            command = [
                sys.executable,
                str(probes / "e06_compaction_runner.py"),
                "--arm",
                item["arm"],
                "--submission",
                item["submission"],
                "--trial",
                str(item["trial"]),
                "--run-name",
                item["run_name"],
            ]
            print(f"Starting candidate trial {item['trial']} on the frozen task.", flush=True)
            save(output / f"{item['trial']}-command.json", command)
            with (output / f"{item['trial']}-launcher.log").open("w", encoding="utf-8") as log:
                process = subprocess.Popen(
                    command,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                save(output / f"{item['trial']}-launcher-process.json", {"pid": process.pid})
                try:
                    exit_code = process.wait(timeout=820)
                except subprocess.TimeoutExpired:
                    owned_output = ROOT / "runs" / item["run_name"]
                    if owned_output.is_dir():
                        save(owned_output / "fatal-contract.json", {"phase": "screen-watchdog"})
                    process.wait(timeout=60)
                    raise

            arm_output = ROOT / "runs" / item["run_name"]
            arm_receipt = json.loads((arm_output / "receipt.json").read_text(encoding="utf-8"))
            capture = arm_receipt.get("http_capture", {})
            context = arm_receipt.get("context_evidence", {}).get("raw_capture", {})
            tool_evidence = arm_receipt.get("context_evidence", {}).get("tool_capture", {})
            transport_clean = (
                capture.get("requests", 0)
                == capture.get("records", -1)
                == capture.get("complete", -2)
                and not capture.get("contract_errors")
                and not capture.get("http_errors")
                and capture.get("model_calls", 0) > 0
                and not capture.get("fatal_record")
            )
            result = arm_receipt.get("wsl", {}).get("result", {})
            strict = (
                result.get("resolved") is True
                and result.get("test_exit_code") == 0
                and not result.get("error")
            )
            patch = arm_output / "smoke/patches/fastapi_14482.patch"
            entries = patch_entries(patch) if patch.is_file() and patch.stat().st_size else []
            dirty = [
                entry
                for entry in entries
                if entry["tool_text_in_path"]
                or any(marker in entry["path"] for marker in ("<|", "<channel|>", "<tool_call|>"))
            ]
            scratch = [entry for entry in entries if entry["top_level_scratch_candidate"]]
            source_entries = [entry for entry in entries
                if not entry["top_level_scratch_candidate"] and not entry["tool_text_in_path"]]
            args_clean = not capture.get("argument_errors")
            cleanup = arm_receipt.get("wsl", {}).get("cleanup", {})
            cleanup_clean = (
                cleanup.get("original_image_preserved") is True
                and cleanup.get("compat_image_preserved") is True
                and not arm_receipt.get("listener_remains")
                and not arm_receipt.get("proxy_listener_remains")
                and not arm_receipt.get("wsl_helper_still_running")
            )
            gate = (
                exit_code == 0
                and arm_receipt.get("outcome") == "one-task-completed"
                and strict
                and args_clean
                and transport_clean
                and context.get("qualified") is True
                and tool_evidence.get("qualified") is True
                and tool_evidence.get("write_file_calls") == 0
                and not dirty
                and not scratch
                and bool(source_entries)
                and cleanup_clean
            )
            row = {
                **item,
                "exit_code": exit_code,
                "strict_pass": strict,
                "argument_guard_passed": args_clean,
                "transport_clean": transport_clean,
                "compaction_qualified": context.get("qualified") is True,
                "tool_capture_qualified": tool_evidence.get("qualified") is True,
                "declared_tools": tool_evidence.get("expected_tools"),
                "emitted_tool_counts": tool_evidence.get("emitted_tool_counts"),
                "write_file_calls": tool_evidence.get("write_file_calls"),
                "compaction_cycles": context.get("cycles", []),
                "max_prompt_tokens": context.get("max_prompt_tokens"),
                "patch_paths": entries,
                "dirty_patch_paths": dirty,
                "scratch_patch_paths": scratch,
                "source_patch_paths": source_entries,
                "patch_present": bool(entries),
                "cleanup_clean": cleanup_clean,
                "candidate_gate_passed": gate,
                "result": result,
                "run_elapsed_seconds": arm_receipt.get("elapsed_seconds"),
                "model_calls": capture.get("model_calls"),
                "agent_model_calls": capture.get("agent_model_calls"),
                "summary_model_calls": capture.get("summary_model_calls"),
                "receipt_sha256": sha(arm_output / "receipt.json"),
                "patch_sha256": sha(patch) if patch.is_file() else None,
            }
            receipt["rows"].append(row)
            save(output / "receipt.json", receipt)
            print(json.dumps(row), flush=True)
            if not gate:
                receipt["status"] = (
                    "infrastructure-or-contract-inconclusive"
                    if not transport_clean
                    or arm_receipt.get("outcome") == "infrastructure-or-contract-failure"
                    else "rejected-task-gate-no-repeat"
                )
                break
        else:
            receipt["status"] = "completed-candidate-repeat"
        receipt["disposition"] = (
            "task-qualified-for-disjoint-validation-only"
            if len(receipt["rows"]) == 2
            and all(row.get("candidate_gate_passed") for row in receipt["rows"])
            else "not-qualified-no-promotion"
        )
    except Exception as error:
        receipt.update(
            status="infrastructure-or-contract-inconclusive",
            error=f"{type(error).__name__}: {error}",
            disposition="not-qualified-no-promotion",
        )
    finally:
        receipt["sources_unchanged"] = all(
            sha(Path(path)) == digest for path, digest in source_hashes.items()
        )
        receipt["elapsed_seconds"] = time.monotonic() - began
        save(output / "receipt.json", receipt)
        print(json.dumps(receipt, indent=2), flush=True)
    if receipt["status"] == "infrastructure-or-contract-inconclusive":
        raise SystemExit(1)


if __name__ == "__main__":
    main()


