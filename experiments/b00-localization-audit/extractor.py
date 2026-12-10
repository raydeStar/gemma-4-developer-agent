#!/usr/bin/env python3
"""Offline, read-only trajectory event extractor for the B00 audit.

This program parses only the paths frozen in inventory.json. It never executes a
historical command, opens patch material, contacts a network service, or starts a
model/runtime. The little fellow is an archivist, not a necromancer.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable


SEARCH_RE = re.compile(r"(?:^|[;&|\s])(rg|grep|git\s+grep|findstr|select-string)(?:\s|$)", re.I)
LIST_RE = re.compile(r"(?:^|[;&|\s])(ls|dir|tree|find)(?:\s|$)", re.I)
TEST_RE = re.compile(
    r"\b(pytest|unittest|tox|nox|cargo\s+test|go\s+test|npm\s+test|pnpm\s+test|yarn\s+test)\b"
    r"|\bpython(?:3)?\s+[^\s]*(?:test|repro)[^\s]*\.py\b",
    re.I,
)
PATH_RE = re.compile(
    r"(?<![\w.-])(?:\.?\.?/)?(?:[\w.-]+/)+[\w.@+-]+(?:\.[A-Za-z0-9_+-]+)?"
    r"|(?<![\w.-])[\w.@+-]+\.(?:py|pyi|toml|yaml|yml|json|md|rst|ini|cfg|txt|sh|ps1|js|ts|tsx|jsx)(?![\w.-])"
)
TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")
STOPWORDS = {
    "and", "are", "but", "call", "cat", "command", "def", "echo", "else", "end", "false",
    "file", "find", "for", "from", "grep", "head", "into", "issue", "line", "lines", "list",
    "more", "not", "only", "python", "python3", "read", "return", "run", "search", "sed", "start",
    "tail", "test", "tests", "that", "the", "then", "this", "true", "using", "where", "which",
    "with", "workspace",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_observation(step: dict[str, Any]) -> dict[str, Any]:
    observation = step.get("observation") or {}
    raw = observation.get("content", "") if isinstance(observation, dict) else observation
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str):
        return {"content": str(raw)}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"content": parsed}
    except json.JSONDecodeError:
        return {"content": raw, "parse_status": "non_json"}


def issue_and_tree(prompt: str) -> tuple[str, str, set[str]]:
    issue = prompt
    if "Problem Statement:" in issue:
        issue = issue.split("Problem Statement:", 1)[1]
    issue = issue.split("## Task Budget", 1)[0]

    tree = ""
    marker = "## Workspace Layout"
    if marker in prompt:
        suffix = prompt.split(marker, 1)[1]
        if "```" in suffix:
            after_fence = suffix.split("```", 1)[1]
            tree = after_fence.split("```", 1)[0]
    paths = {normalize_path(line.strip()) for line in tree.splitlines() if line.strip().startswith(".")}
    return issue.strip(), tree, {path for path in paths if path}


def normalize_path(value: str) -> str:
    value = value.strip().strip("'\"`").replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    if value.startswith("/workspace/"):
        value = value[len("/workspace/") :]
    return value.rstrip("/")


def tokens(value: str) -> set[str]:
    found = {term.lower() for term in TOKEN_RE.findall(value)}
    return {term for term in found if term not in STOPWORDS and not term.isdigit()}


def event_kind(tool_name: str, arguments: dict[str, Any]) -> str:
    if tool_name == "read_file":
        return "targeted_read"
    if tool_name == "edit_file":
        return "edit"
    if tool_name == "write_file":
        return "write"
    if tool_name == "submit_patch":
        return "submit"
    if tool_name == "get_status":
        return "status"
    if tool_name != "run_command":
        return "other_tool"
    command = str(arguments.get("command", ""))
    if SEARCH_RE.search(command):
        return "search"
    if LIST_RE.search(command):
        return "tree_listing"
    if TEST_RE.search(command):
        return "test_execution"
    return "execution"


def query_text(kind: str, arguments: dict[str, Any]) -> str:
    if kind in {"search", "tree_listing", "test_execution", "execution"}:
        return str(arguments.get("command", ""))
    if kind in {"targeted_read", "edit", "write"}:
        return str(arguments.get("filepath", ""))
    return ""


def observation_text(observation: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("stdout", "stderr", "error_message", "content", "diff", "filepath"):
        value = observation.get(key)
        if value is not None:
            parts.append(str(value))
    return "\n".join(parts)


def classify_search_transition(
    kind: str,
    query: str,
    provenance: list[dict[str, Any]],
    prior_searches: list[str],
    previous_search_state: str | None,
) -> str:
    if kind != "search":
        return "NOT_APPLICABLE"
    normalized = " ".join(query.lower().split())
    if normalized in prior_searches:
        return "repeated_query"
    repo_grounded = any(set(item["provenance_codes"]) & {"T", "R", "X"} for item in provenance)
    unsupported = any(item["primary_provenance"] in {"H", "U"} for item in provenance)
    if unsupported and repo_grounded:
        return "mixed_grounded_and_unsupported"
    if unsupported:
        return "unsupported_paraphrase"
    if previous_search_state in {"zero_result", "noisy_result"}:
        if repo_grounded:
            return "evidence_source_pivot"
        return "grounded_refinement" if provenance else "abandonment_unknown"
    if prior_searches and repo_grounded:
        return "grounded_refinement"
    return "issue_direct"


def important_query_terms(query: str) -> list[str]:
    terms = tokens(query)
    # Shell flags are not clues, merely cutlery.
    terms -= {"include", "exclude", "recursive", "fixed", "strings", "name", "type"}
    return sorted(terms)[:30]


def provenance_for_terms(
    query_terms: Iterable[str],
    known: dict[str, list[tuple[str, str]]],
) -> list[dict[str, Any]]:
    priority = {"X": 0, "R": 1, "T": 2, "I": 3}
    result: list[dict[str, Any]] = []
    for term in query_terms:
        sources = known.get(term, [])
        codes = sorted({code for code, _ in sources}, key=lambda code: priority.get(code, 99))
        if codes:
            primary = codes[0]
            refs = sorted({ref for _, ref in sources})[:12]
        else:
            primary = "H"
            codes = ["H"]
            refs = []
        result.append(
            {
                "term": term,
                "primary_provenance": primary,
                "provenance_codes": codes,
                "source_event_refs": refs,
            }
        )
    return result


def add_known(
    known: dict[str, list[tuple[str, str]]], text: str, code: str, reference: str
) -> None:
    for term in tokens(text):
        item = (code, reference)
        if item not in known[term]:
            known[term].append(item)


def path_hits(text: str) -> list[str]:
    return sorted({normalize_path(item) for item in PATH_RE.findall(text) if normalize_path(item)})


def inspection_facets(kind: str, query: str, observed_text: str) -> list[str]:
    lower = query.lower()
    facets: list[str] = []
    if "test" in lower or "/tests/" in lower or lower.startswith("tests/"):
        facets.append("test_inspection")
    if any(marker in lower for marker in ("docs/", "readme", ".md", ".rst")):
        facets.append("docs_inspection")
    if any(marker in lower for marker in ("pyproject", ".toml", ".yaml", ".yml", ".ini", ".cfg", "config")):
        facets.append("configuration_inspection")
    query_terms = tokens(query)
    if kind == "search" and ("import " in observed_text or "from " in observed_text):
        facets.append("import_trace")
    if any("depend" in term or "caller" in term or term.startswith("call_") for term in query_terms):
        facets.append("caller_or_dependency_trace")
    return facets


def base_presence(path: str, tree_paths: set[str]) -> str:
    normalized = normalize_path(path)
    if normalized in tree_paths:
        return "EXISTING_CONFIRMED_BY_PRE_ACTION_TREE"
    return "UNKNOWN_NOT_VISIBLE_IN_DEPTH_LIMITED_TREE"


def argument_integrity(value: str, kind: str) -> str:
    if "<|" in value or "<tool_call" in value or (kind in {"targeted_read", "edit", "write"} and "\n" in value):
        return "MALFORMED_OR_AMBIGUOUS"
    return "PARSED"


def infer_agent_base_presence(
    paths: list[str], tree_paths: set[str], events: list[dict[str, Any]]
) -> dict[str, str]:
    """Infer existence only from evidence observed before the path's first change."""
    presence: dict[str, str] = {}
    for path in paths:
        if path in tree_paths:
            presence[path] = "EXISTING_CONFIRMED_BY_PRE_ACTION_TREE"
            continue
        verdict = "UNKNOWN_NOT_VISIBLE_IN_DEPTH_LIMITED_TREE"
        for event in events:
            target_match = event.get("target_path") == path
            visible_match = path in event.get("visible_paths", [])
            if visible_match and event["event_kind"] in {"search", "tree_listing"}:
                verdict = "EXISTING_CONFIRMED_BY_PRE_EDIT_RESULT"
                break
            if not target_match:
                continue
            if event["event_kind"] == "targeted_read":
                verdict = "EXISTING_CONFIRMED_BY_PRE_EDIT_READ"
                break
            if event["event_kind"] == "edit":
                verdict = "EXISTING_CONFIRMED_BY_FIRST_EDIT"
                break
            if event["event_kind"] == "write":
                verdict = "UNKNOWN_FIRST_OPERATION_WRITE"
                break
        presence[path] = verdict
    return presence


def extract_run(
    root: Path, entry: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    trace = load_json(root / entry["trace_path"])
    metadata = load_json(root / entry["metadata_path"])
    steps = trace.get("steps", [])
    initial_prompt = steps[1].get("message", "") if len(steps) > 1 else ""
    issue, tree, tree_paths = issue_and_tree(initial_prompt)

    known: dict[str, list[tuple[str, str]]] = defaultdict(list)
    add_known(known, issue, "I", f"{entry['run_id']}:step:1:issue")
    add_known(known, tree, "T", f"{entry['run_id']}:step:1:pre_action_tree")

    agent_edited_paths = [normalize_path(path) for path in metadata.get("files_modified", [])]
    events: list[dict[str, Any]] = []
    prior_searches: list[str] = []
    previous_search_state: str | None = None
    cumulative_observation_bytes = 0

    for step in steps:
        calls = step.get("tool_calls") or []
        if not calls:
            continue
        observation = parse_observation(step)
        observed_text = observation_text(observation)
        observation_bytes = len(observed_text.encode("utf-8"))
        cumulative_observation_bytes += observation_bytes
        for call_index, call in enumerate(calls):
            tool_name = str(call.get("function_name", "UNKNOWN"))
            arguments = call.get("arguments") or {}
            kind = event_kind(tool_name, arguments)
            query = query_text(kind, arguments)
            q_terms = important_query_terms(query)
            provenance = provenance_for_terms(q_terms, known)
            integrity = argument_integrity(query, kind)
            if integrity != "PARSED":
                for item in provenance:
                    if item["primary_provenance"] == "H":
                        item["primary_provenance"] = "U"
                        item["provenance_codes"] = ["U"]
            transition = classify_search_transition(
                kind, query, provenance, prior_searches, previous_search_state
            )

            stdout = str(observation.get("stdout", ""))
            status = str(observation.get("status", "UNKNOWN"))
            exit_code = observation.get("exit_code")
            truncated = bool(observation.get("is_truncated", False))
            zero_result = kind == "search" and not stdout.strip() and exit_code in (0, 1, None)
            noisy_result = kind == "search" and (truncated or stdout.count("\n") >= 30)
            visible_paths = path_hits(observed_text)
            target_path = normalize_path(str(arguments.get("filepath", ""))) if "filepath" in arguments else ""

            event = {
                "schema_version": 1,
                "run_id": entry["run_id"],
                "task_id": entry["task_id"],
                "stratum": entry["stratum"],
                "qualified_outcome": entry["qualified_outcome"],
                "step_id": step.get("step_id"),
                "call_index": call_index,
                "tool_call_id": call.get("tool_call_id"),
                "tool_name": tool_name,
                "event_kind": kind,
                "query_or_path": query,
                "query_terms": provenance,
                "argument_integrity": integrity,
                "inspection_facets": inspection_facets(kind, query, observed_text),
                "search_transition": transition,
                "status": status,
                "exit_code": exit_code,
                "zero_result": zero_result,
                "noisy_result": noisy_result,
                "truncated": truncated,
                "visible_paths": visible_paths,
                "target_path": target_path or None,
                "start_line": arguments.get("start_line"),
                "end_line": arguments.get("end_line"),
                "observation_bytes_measured": observation_bytes,
                "observation_excerpt": observed_text[:1200],
                "agent_message_excerpt": str(step.get("message", ""))[:700],
                "contacted_agent_edited_path": sorted(
                    {
                        path
                        for path in agent_edited_paths
                        if path
                        and (
                            path == target_path
                            or path in visible_paths
                            or any(path in visible for visible in visible_paths)
                        )
                    }
                ),
                "contacted_agent_edited_existing_path": [],
                "reference_target_contact": "UNKNOWN",
                "reference_target_reason": "No permitted exported reference-file labels.",
                "trace_reference": f"{entry['trace_path']}:step:{step.get('step_id')}:call:{call_index}",
            }
            events.append(event)

            event_ref = f"{entry['run_id']}:step:{step.get('step_id')}:call:{call_index}"
            if kind == "search":
                normalized = " ".join(query.lower().split())
                prior_searches.append(normalized)
                if zero_result:
                    previous_search_state = "zero_result"
                elif noisy_result:
                    previous_search_state = "noisy_result"
                else:
                    previous_search_state = "useful_or_bounded_result"
                add_known(known, observed_text, "R", event_ref)
            elif kind in {"targeted_read", "tree_listing"}:
                add_known(known, observed_text, "R" if kind == "targeted_read" else "T", event_ref)
            elif kind in {"test_execution", "execution"}:
                add_known(known, observed_text, "X", event_ref)

    for line_number, event in enumerate(events, start=1):
        event["run_event_index"] = line_number

    agent_base_presence = infer_agent_base_presence(agent_edited_paths, tree_paths, events)
    agent_existing_paths = [
        path for path, verdict in agent_base_presence.items() if verdict.startswith("EXISTING")
    ]
    for event in events:
        event["contacted_agent_edited_existing_path"] = sorted(
            set(event["contacted_agent_edited_path"]) & set(agent_existing_paths)
        )

    first_edit = next((event for event in events if event["event_kind"] in {"edit", "write"}), None)
    first_source_edit = next(
        (
            event
            for event in events
            if event["event_kind"] in {"edit", "write"}
            and event.get("target_path") in agent_existing_paths
        ),
        None,
    )
    first_existing_contact = next(
        (event for event in events if event["contacted_agent_edited_existing_path"]), None
    )
    first_existing_read = next(
        (
            event
            for event in events
            if event["event_kind"] == "targeted_read"
            and event["contacted_agent_edited_existing_path"]
        ),
        None,
    )
    prior_to_contact = []
    if first_existing_contact:
        prior_to_contact = events[: events.index(first_existing_contact)]

    final_metrics = trace.get("final_metrics", {})
    summary = {
        "run_id": entry["run_id"],
        "task_id": entry["task_id"],
        "repository": entry["task_id"].split("_", 1)[0],
        "stratum": entry["stratum"],
        "qualified_outcome": entry["qualified_outcome"],
        "outcome_provenance": entry["metadata_path"] + "; " + entry["receipt_path"],
        "event_count": len(events),
        "search_count": sum(event["event_kind"] == "search" for event in events),
        "zero_result_search_count": sum(event["zero_result"] for event in events),
        "noisy_search_count": sum(event["noisy_result"] for event in events),
        "grounded_reformulation_count": sum(
            event["search_transition"] in {"grounded_refinement", "evidence_source_pivot"}
            for event in events
        ),
        "evidence_source_pivot_count": sum(
            event["search_transition"] == "evidence_source_pivot" for event in events
        ),
        "grounded_refinement_count": sum(
            event["search_transition"] == "grounded_refinement" for event in events
        ),
        "issue_direct_search_count": sum(
            event["search_transition"] == "issue_direct" for event in events
        ),
        "mixed_grounded_unsupported_count": sum(
            event["search_transition"] == "mixed_grounded_and_unsupported" for event in events
        ),
        "unsupported_paraphrase_count": sum(
            event["search_transition"] == "unsupported_paraphrase" for event in events
        ),
        "repeated_query_count": sum(
            event["search_transition"] == "repeated_query" for event in events
        ),
        "targeted_read_count": sum(event["event_kind"] == "targeted_read" for event in events),
        "distinct_targeted_files_read": len(
            {event["target_path"] for event in events if event["event_kind"] == "targeted_read"}
        ),
        "test_execution_count": sum(event["event_kind"] == "test_execution" for event in events),
        "test_inspection_count": sum("test_inspection" in event["inspection_facets"] for event in events),
        "docs_inspection_count": sum("docs_inspection" in event["inspection_facets"] for event in events),
        "configuration_inspection_count": sum(
            "configuration_inspection" in event["inspection_facets"] for event in events
        ),
        "import_trace_count": sum("import_trace" in event["inspection_facets"] for event in events),
        "caller_or_dependency_trace_count": sum(
            "caller_or_dependency_trace" in event["inspection_facets"] for event in events
        ),
        "first_edit_step": first_edit["step_id"] if first_edit else "",
        "first_existing_agent_file_contact_step": (
            first_existing_contact["step_id"] if first_existing_contact else "UNKNOWN"
        ),
        "first_existing_agent_file_read_step": (
            first_existing_read["step_id"] if first_existing_read else "UNKNOWN"
        ),
        "first_existing_agent_file_edit_step": (
            first_source_edit["step_id"] if first_source_edit else "UNKNOWN"
        ),
        "searches_before_existing_agent_file_contact": (
            sum(event["event_kind"] == "search" for event in prior_to_contact)
            if first_existing_contact
            else "UNKNOWN"
        ),
        "reads_before_existing_agent_file_contact": (
            sum(event["event_kind"] == "targeted_read" for event in prior_to_contact)
            if first_existing_contact
            else "UNKNOWN"
        ),
        "agent_edited_files": "|".join(agent_edited_paths),
        "agent_edited_base_presence": "|".join(
            f"{path}:{agent_base_presence[path]}" for path in agent_edited_paths
        ),
        "agent_patch_creation_mode": (
            "existing_only_confirmed"
            if agent_edited_paths and len(agent_existing_paths) == len(agent_edited_paths)
            else "mixed_or_unknown"
        ),
        "reference_task_type": "UNKNOWN",
        "first_reference_target_contact": "UNKNOWN",
        "first_reference_target_read": "UNKNOWN",
        "reference_hit_at_k": "UNKNOWN",
        "reference_macro_recall_at_k": "UNKNOWN",
        "measured_observation_bytes": cumulative_observation_bytes,
        "measured_prompt_tokens": final_metrics.get("total_prompt_tokens", "UNKNOWN"),
        "measured_completion_tokens": final_metrics.get("total_completion_tokens", "UNKNOWN"),
        "measured_cached_tokens": final_metrics.get("total_cached_tokens", "UNKNOWN"),
        "measured_total_tokens": final_metrics.get("total_tokens", "UNKNOWN"),
        "trace_path": entry["trace_path"],
    }
    return events, summary


def verify_inventory(root: Path, inventory: dict[str, Any]) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for entry in inventory["entries"]:
        for path_key, hash_key in (
            ("trace_path", "trace_sha256"),
            ("metadata_path", "metadata_sha256"),
            ("receipt_path", "receipt_sha256"),
            ("run_manifest_path", "run_manifest_sha256"),
        ):
            relative = entry[path_key]
            actual = sha256_file(root / relative)
            expected = entry[hash_key]
            results.append(
                {
                    "run_id": entry["run_id"],
                    "path": relative,
                    "expected_sha256": expected,
                    "actual_sha256": actual,
                    "status": "MATCH" if actual == expected else "MISMATCH",
                }
            )
    mismatches = [row for row in results if row["status"] != "MATCH"]
    if mismatches:
        raise RuntimeError(f"Inventory hash mismatch: {mismatches}")
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()

    root = args.workspace.resolve()
    inventory_path = args.inventory.resolve()
    inventory = load_json(inventory_path)
    hash_checks = verify_inventory(root, inventory)

    all_events: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    for entry in inventory["entries"]:
        events, summary = extract_run(root, entry)
        all_events.extend(events)
        summaries.append(summary)

    for line_number, event in enumerate(all_events, start=1):
        event["events_jsonl_line"] = line_number

    args.events.write_text(
        "".join(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n" for event in all_events),
        encoding="utf-8",
    )
    with args.summary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)

    receipt = {
        "schema_version": 1,
        "mode": "offline_cpu_only_static_parse",
        "historical_commands_executed": False,
        "network_used": False,
        "patch_content_opened": False,
        "reference_labels_available": False,
        "inventory_path": str(inventory_path),
        "inventory_sha256": sha256_file(inventory_path),
        "input_hash_checks": hash_checks,
        "input_hash_match_count": len(hash_checks),
        "event_count": len(all_events),
        "run_count": len(summaries),
        "events_sha256": sha256_file(args.events),
        "summary_sha256": sha256_file(args.summary),
    }
    args.receipt.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: receipt[key] for key in ("event_count", "run_count", "input_hash_match_count")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
