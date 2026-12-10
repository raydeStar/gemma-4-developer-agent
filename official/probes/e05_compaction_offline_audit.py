#!/usr/bin/env python3
"""Qualify archived E05 compaction evidence without running inference.

The trace plugin omitted ADK's internal compaction events.  This audit follows
the preserved HTTP chain instead: summarizer request, byte-exact response, then
the next agent request.  Even secret societies need receipts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


EXPECTED = {
    "receipt_sha256": "37c3fd8d4be83103bf2030cb81a321c98a4c3b25519907b764e422db670e8158",
    "task_results_sha256": "135809361f5797e13a53d5f5b05c16148a2c73496475343a4f55860df70824d0",
    "trace_sha256": "81b5a9a5319ecdd2ae4b7e0ea7efb3a7fc79fca83986caaa50f4796ed9ed8daa",
    "capture_file_count": 298,
    "capture_manifest_sha256": "940fa288f16de10169bbe054a9f94db67c2147f9ed8674e0a92aa590cc5a95e5",
    "summary_sequences": [21, 32],
    "summary_sha256": [
        "c6e86956c562846355af546056477e5f6b188e38d02c6d92c0f24967528bc77d",
        "26d5233a558f189bda098a42f526b4be7717ac9053aaaa2fe4765fe9ef416711",
    ],
    "prompt_transitions": [[14941, 5417], [15188, 3442]],
}

SUMMARY_PREFIX = (
    "The following is a conversation history between a user and an AI agent. "
    "Please summarize the conversation, focusing on key information and "
    "decisions made, as well as any unresolved questions or tasks."
)
SUMMARY_ENVELOPE = "[model] said: "
PARITY_KEYS = (
    "pieces_match_untouched_template",
    "input_ids_match",
    "forward_display_matches",
    "count_matches",
    "grammar_matches",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def capture_manifest(capture_dir: Path) -> dict[str, Any]:
    files = sorted(path for path in capture_dir.iterdir() if path.is_file())
    lines = [f"{path.name}\t{sha256_file(path)}" for path in files]
    aggregate = sha256_bytes("\n".join(lines).encode("utf-8"))
    return {"file_count": len(files), "sha256": aggregate}


def content_texts(content: Any) -> list[str]:
    if content is None:
        return []
    if isinstance(content, str):
        return [content]
    if not isinstance(content, list):
        return []
    texts: list[str] = []
    for part in content:
        if isinstance(part, str):
            texts.append(part)
        elif isinstance(part, dict) and isinstance(part.get("text"), str):
            texts.append(part["text"])
    return texts


def audit_arm(arm: Path) -> dict[str, Any]:
    capture_dir = arm / "http-capture"
    trace_path = arm / "smoke" / "traces" / "trace_fastapi_14482.json"
    task_results_path = arm / "smoke" / "task_results.jsonl"
    receipt_path = arm / "receipt.json"

    identities = {
        "receipt_sha256": sha256_file(receipt_path),
        "task_results_sha256": sha256_file(task_results_path),
        "trace_sha256": sha256_file(trace_path),
        "capture_manifest": capture_manifest(capture_dir),
    }
    identity_checks = {
        "receipt": identities["receipt_sha256"] == EXPECTED["receipt_sha256"],
        "task_results": identities["task_results_sha256"]
        == EXPECTED["task_results_sha256"],
        "trace": identities["trace_sha256"] == EXPECTED["trace_sha256"],
        "capture_count": identities["capture_manifest"]["file_count"]
        == EXPECTED["capture_file_count"],
        "capture_manifest": identities["capture_manifest"]["sha256"]
        == EXPECTED["capture_manifest_sha256"],
    }

    metas = []
    for path in sorted(capture_dir.glob("*-meta.json")):
        meta = load_json(path)
        if isinstance(meta.get("expected_prompt_tokens"), int):
            metas.append(meta)

    summary_metas = [
        meta for meta in metas if meta.get("request_kind") == "compaction-summary"
    ]
    agent_metas = [
        meta for meta in metas if meta.get("request_kind") != "compaction-summary"
    ]
    capture_checks = {
        "model_generations": len(metas) == 42,
        "agent_generations": len(agent_metas) == 40,
        "summary_generations": len(summary_metas) == 2,
        "summary_sequences": [meta["sequence"] for meta in summary_metas]
        == EXPECTED["summary_sequences"],
        "all_complete": all(meta.get("complete") is True for meta in metas),
        "all_http_200": all(meta.get("status") == 200 for meta in metas),
        "all_argument_clean": all(
            meta.get("arguments", {}).get("clean") is True for meta in metas
        ),
        "all_forward_parity": all(
            all(meta.get("prefix_grammar_gate", {}).get(key) is True for key in PARITY_KEYS)
            for meta in metas
        ),
        "within_context": max(meta["expected_prompt_tokens"] for meta in metas)
        <= 32768,
    }

    compactions = []
    for index, summary_meta in enumerate(summary_metas):
        sequence = summary_meta["sequence"]
        previous_meta = next(meta for meta in metas if meta["sequence"] == sequence - 1)
        next_meta = next(meta for meta in metas if meta["sequence"] == sequence + 1)
        summary_request = load_json(capture_dir / f"{sequence:04d}-incoming.body")
        summary_response = load_json(capture_dir / f"{sequence:04d}-response.body")
        next_request = load_json(capture_dir / f"{sequence + 1:04d}-incoming.body")

        summary_text = summary_response["choices"][0]["message"]["content"]
        request_texts = [
            text
            for message in next_request.get("messages", [])
            for text in content_texts(message.get("content"))
        ]
        expected_wrapped = SUMMARY_ENVELOPE + summary_text
        transition = [
            previous_meta["expected_prompt_tokens"],
            next_meta["expected_prompt_tokens"],
        ]
        request_messages = summary_request.get("messages", [])
        summary_prompt = "".join(
            text
            for message in request_messages
            for text in content_texts(message.get("content"))
        )
        checks = {
            "no_tools": not summary_request.get("tools"),
            "one_message": len(request_messages) == 1,
            "default_summary_prompt": summary_prompt.startswith(SUMMARY_PREFIX),
            "summary_sha256": sha256_bytes(summary_text.encode("utf-8"))
            == EXPECTED["summary_sha256"][index],
            "next_sequence": next_meta["sequence"] == sequence + 1,
            "byte_exact_summary_in_next_request": expected_wrapped in request_texts,
            "prompt_transition": transition == EXPECTED["prompt_transitions"][index],
            "prompt_reduced": transition[1] < transition[0],
        }
        compactions.append(
            {
                "summary_sequence": sequence,
                "next_agent_sequence": next_meta["sequence"],
                "summary_chars": len(summary_text),
                "summary_sha256": sha256_bytes(summary_text.encode("utf-8")),
                "prompt_tokens_before": transition[0],
                "prompt_tokens_after": transition[1],
                "checks": checks,
            }
        )

    receipt = load_json(receipt_path)
    task_lines = [
        json.loads(line)
        for line in task_results_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    result = task_lines[0] if len(task_lines) == 1 else {}
    http_capture = receipt.get("http_capture", {})
    wsl = receipt.get("wsl", {})
    cleanup = wsl.get("cleanup", {})
    official_checks = {
        "one_terminal_result": len(task_lines) == 1,
        "instance": result.get("instance_id") == "fastapi_14482",
        "resolved": result.get("resolved") is True,
        "test_exit_zero": result.get("test_exit_code") == 0,
        "no_task_error": result.get("error") is None,
        "cli_exit_zero": wsl.get("cli_exit_code") == 0,
        "no_capture_errors": all(
            not http_capture.get(key)
            for key in ("contract_errors", "http_errors", "argument_errors")
        ),
        "original_image_preserved": cleanup.get("original_image_preserved") is True,
        "compat_image_preserved": cleanup.get("compat_image_preserved") is True,
        "owned_cleanup": not receipt.get("listener_remains")
        and not receipt.get("proxy_listener_remains")
        and not receipt.get("wsl_helper_still_running"),
        "trace_observer_omission_preserved": receipt.get("context_evidence", {}).get(
            "compaction_events"
        )
        == 0,
    }

    all_checks = [
        *identity_checks.values(),
        *capture_checks.values(),
        *(value for item in compactions for value in item["checks"].values()),
        *official_checks.values(),
    ]
    passed = all(all_checks)
    return {
        "audit": "E05b archived compaction observer qualification",
        "outcome": "qualified" if passed else "failed-closed",
        "inference_performed": False,
        "e05_revision_1_status": "frozen-gate-failed-trace-observer-omission",
        "claim": (
            "raw-capture compaction mechanism qualified"
            if passed
            else "no compaction qualification"
        ),
        "non_claims": [
            "E05 revision 1 passed its original trace-event gate",
            "agent quality improved",
            "hosted score parity",
            "provider-side context cache reuse",
        ],
        "identities": identities,
        "identity_checks": identity_checks,
        "capture_checks": capture_checks,
        "max_prompt_tokens": max(meta["expected_prompt_tokens"] for meta in metas),
        "compactions": compactions,
        "official_result": result,
        "official_checks": official_checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    report = audit_arm(args.arm.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["outcome"] == "qualified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
