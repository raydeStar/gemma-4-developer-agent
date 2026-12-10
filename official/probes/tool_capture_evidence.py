"""Audit model-visible tool declarations and emitted tool names."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import Any


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _tool_name(item: Any) -> str | None:
    if not isinstance(item, dict):
        return None
    function = item.get("function")
    if isinstance(function, dict) and isinstance(function.get("name"), str):
        return function["name"]
    return item.get("name") if isinstance(item.get("name"), str) else None


def analyze_tool_capture(
    capture_dir: Path,
    rows: list[dict[str, Any]],
    expected_tools: set[str],
) -> dict[str, Any]:
    """Prove every agent request saw the expected tools and count emitted calls."""
    agent_rows = sorted(
        (
            row
            for row in rows
            if row.get("generation_forwarded")
            and row.get("request_kind") != "compaction-summary"
        ),
        key=lambda row: row["sequence"],
    )
    declarations = []
    emitted: Counter[str] = Counter()
    for row in agent_rows:
        sequence = row["sequence"]
        request = _load(capture_dir / f"{sequence:04d}-incoming.body")
        names = sorted(
            name for item in request.get("tools", []) if (name := _tool_name(item))
        )
        declarations.append({"sequence": sequence, "tools": names})
        response = _load(capture_dir / f"{sequence:04d}-response.body")
        for choice in response.get("choices", []):
            message = choice.get("message", {}) if isinstance(choice, dict) else {}
            for call in message.get("tool_calls", []) or []:
                name = _tool_name(call)
                if name:
                    emitted[name] += 1

    expected = sorted(expected_tools)
    all_expected = bool(declarations) and all(
        item["tools"] == expected for item in declarations
    )
    undeclared_emissions = sorted(set(emitted) - expected_tools)
    return {
        "agent_request_count": len(agent_rows),
        "expected_tools": expected,
        "all_agent_declarations_exact": all_expected,
        "write_file_declared": any(
            "write_file" in item["tools"] for item in declarations
        ),
        "emitted_tool_counts": dict(sorted(emitted.items())),
        "write_file_calls": emitted.get("write_file", 0),
        "undeclared_emissions": undeclared_emissions,
        "qualified": all_expected
        and not undeclared_emissions
        and "write_file" not in expected_tools
        and emitted.get("write_file", 0) == 0,
    }

