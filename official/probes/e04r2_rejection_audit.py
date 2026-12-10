#!/usr/bin/env python3
"""Precisely classify the archived E04r2 candidate failure."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


EXPECTED = {
    "parent_receipt": "3df8f577a1a6bc4af830c5a4bf999f0cf8b40517498ced98360611b09926f3e4",
    "arm_receipt": "a2779108ec76d6cf63ce5eec96085cb96f1935c96e5a567c58d8d1c860caae6f",
    "patch": "17dde31197ff80e6083068baed419bd53dacfba22c7fb719964eb4eee91feca8",
    "agent": "4344c047a5ba4f111057dc3d485e9fa823834fda993607805cc7c5e50f5a8954",
    "argument_error_sequences": [30, 34, 41, 43],
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def audit(root: Path, parent: Path, arm: Path) -> dict[str, Any]:
    parent_receipt_path = parent / "receipt.json"
    arm_receipt_path = arm / "receipt.json"
    patch_path = arm / "smoke/patches/fastapi_14482.patch"
    agent_path = root / "submissions/e04-required-args/agent.yaml"
    identities = {
        "parent_receipt": digest(parent_receipt_path),
        "arm_receipt": digest(arm_receipt_path),
        "patch": digest(patch_path),
        "agent": digest(agent_path),
    }
    identity_checks = {
        key: identities[key] == EXPECTED[key]
        for key in ("parent_receipt", "arm_receipt", "patch", "agent")
    }

    parent_receipt = load(parent_receipt_path)
    arm_receipt = load(arm_receipt_path)
    rows = parent_receipt.get("rows", [])
    row = rows[0] if len(rows) == 1 else {}
    capture = arm_receipt.get("http_capture", {})
    wsl = arm_receipt.get("wsl", {})
    result = wsl.get("result", {})
    context = arm_receipt.get("context_evidence", {}).get("raw_capture", {})
    cleanup = wsl.get("cleanup", {})
    argument_errors = capture.get("argument_errors", [])

    infrastructure_checks = {
        "one_parent_row": len(rows) == 1,
        "transport_clean": row.get("transport_clean") is True,
        "zero_contract_errors": not capture.get("contract_errors"),
        "zero_http_errors": not capture.get("http_errors"),
        "zero_blocked_after_fatal": capture.get("blocked_after_fatal") == 0,
        "no_fatal_record": capture.get("fatal_record") is None,
        "official_task_completed": wsl.get("outcome") == "one-task-completed",
        "official_cli_exit_zero": wsl.get("cli_exit_code") == 0,
        "compaction_qualified": context.get("qualified") is True,
        "within_context": context.get("max_prompt_tokens", 32769) <= 32768,
        "listener_cleanup": not arm_receipt.get("listener_remains")
        and not arm_receipt.get("proxy_listener_remains")
        and not arm_receipt.get("wsl_helper_still_running"),
        "images_preserved": cleanup.get("original_image_preserved") is True
        and cleanup.get("compat_image_preserved") is True,
    }
    candidate_failure_checks = {
        "four_argument_errors": len(argument_errors) == 4,
        "expected_error_sequences": [item.get("sequence") for item in argument_errors]
        == EXPECTED["argument_error_sequences"],
        "path_pollution_errors": all(
            item.get("arguments", {}).get("errors")
            and all(
                error.get("error") == "Tool marker pollution in path"
                for error in item["arguments"]["errors"]
            )
            for item in argument_errors
        ),
        "unresolved": result.get("resolved") is False,
        "turn_budget_exhausted": result.get("error")
        == "Agent exceeded turns budget (40 turns)",
        "test_exit_one": result.get("test_exit_code") == 1,
        "strict_gate_failed": row.get("strict_pass") is False,
        "argument_gate_failed": row.get("argument_guard_passed") is False,
        "three_dirty_patch_paths": len(row.get("dirty_patch_paths", [])) == 3,
        "candidate_gate_failed": row.get("candidate_gate_passed") is False,
        "repeat_suppressed": len(rows) == 1,
        "sources_unchanged": parent_receipt.get("sources_unchanged") is True,
    }
    qualified = all(
        [
            *identity_checks.values(),
            *infrastructure_checks.values(),
            *candidate_failure_checks.values(),
        ]
    )
    return {
        "audit": "E04r2 archived rejection classification",
        "outcome": "candidate-quality-rejected" if qualified else "inconclusive",
        "inference_performed": False,
        "historical_receipts_modified": False,
        "historical_runner_label": arm_receipt.get("outcome"),
        "classification_reason": (
            "healthy infrastructure plus affirmative candidate argument, patch, budget and verifier failures"
            if qualified
            else "frozen classification checks did not all hold"
        ),
        "identities": identities,
        "identity_checks": identity_checks,
        "infrastructure_checks": infrastructure_checks,
        "candidate_failure_checks": candidate_failure_checks,
        "argument_error_sequences": [item.get("sequence") for item in argument_errors],
        "task_result": result,
        "non_claims": [
            "hosted behavior",
            "official-checkpoint behavior",
            "performance on other tasks",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--parent", required=True, type=Path)
    parser.add_argument("--arm", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = audit(args.root.resolve(), args.parent.resolve(), args.arm.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["outcome"] == "candidate-quality-rejected" else 1


if __name__ == "__main__":
    raise SystemExit(main())

