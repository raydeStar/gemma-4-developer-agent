"""Derive compaction evidence from byte-preserved proxy captures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


SUMMARY_PREFIX = (
    "The following is a conversation history between a user and an AI agent. "
    "Please summarize the conversation, focusing on key information and "
    "decisions made, as well as any unresolved questions or tasks."
)
SUMMARY_ENVELOPE = "[model] said: "


def _content_texts(content: Any) -> list[str]:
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


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def analyze_compaction_capture(capture_dir: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Check each summary response is used by the next, smaller agent prompt."""
    generated = sorted(
        (row for row in rows if row.get("generation_forwarded")),
        key=lambda row: row["sequence"],
    )
    summaries = [
        row for row in generated if row.get("request_kind") == "compaction-summary"
    ]
    evidence = []
    for summary in summaries:
        index = generated.index(summary)
        previous_row = generated[index - 1] if index > 0 else {}
        next_row = generated[index + 1] if index + 1 < len(generated) else {}
        sequence = summary["sequence"]
        summary_request = _load(capture_dir / f"{sequence:04d}-incoming.body")
        summary_response = _load(capture_dir / f"{sequence:04d}-response.body")
        next_request_path = capture_dir / f"{sequence + 1:04d}-incoming.body"
        next_request = _load(next_request_path) if next_request_path.is_file() else {}

        summary_text = summary_response.get("choices", [{}])[0].get("message", {}).get(
            "content"
        )
        summary_messages = summary_request.get("messages", [])
        summary_prompt = "".join(
            text
            for message in summary_messages
            for text in _content_texts(message.get("content"))
        )
        next_texts = [
            text
            for message in next_request.get("messages", [])
            for text in _content_texts(message.get("content"))
        ]
        checks = {
            "no_tools": not summary_request.get("tools"),
            "one_message": len(summary_messages) == 1,
            "default_summary_prompt": summary_prompt.startswith(SUMMARY_PREFIX),
            "next_is_immediate_generation": next_row.get("sequence") == sequence + 1,
            "next_is_agent": next_row.get("request_kind") != "compaction-summary",
            "byte_exact_summary_in_next_request": isinstance(summary_text, str)
            and SUMMARY_ENVELOPE + summary_text in next_texts,
            "prompt_reduced": isinstance(previous_row.get("expected_prompt_tokens"), int)
            and isinstance(next_row.get("expected_prompt_tokens"), int)
            and next_row["expected_prompt_tokens"] < previous_row["expected_prompt_tokens"],
        }
        evidence.append(
            {
                "summary_sequence": sequence,
                "previous_agent_sequence": previous_row.get("sequence"),
                "next_agent_sequence": next_row.get("sequence"),
                "summary_chars": len(summary_text) if isinstance(summary_text, str) else None,
                "prompt_tokens_before": previous_row.get("expected_prompt_tokens"),
                "prompt_tokens_after": next_row.get("expected_prompt_tokens"),
                "checks": checks,
                "qualified": all(checks.values()),
            }
        )

    max_prompt = max(
        (row.get("expected_prompt_tokens", 0) for row in generated), default=0
    )
    return {
        "summary_calls": len(summaries),
        "max_prompt_tokens": max_prompt,
        "cycles": evidence,
        "qualified": bool(evidence)
        and all(item["qualified"] for item in evidence)
        and max_prompt <= 32768,
    }

