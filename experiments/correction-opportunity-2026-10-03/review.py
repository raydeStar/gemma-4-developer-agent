"""Static predicate-lineage review of already-consumed curated trajectories."""
import ast
import hashlib
import json
import re
import shlex
import sys
from pathlib import Path

from freeze import HERE, ROOT, digest, load
sys.path.insert(0, str(ROOT / "experiments/downstream-audit-2026-10-03"))
from audit import observation, result_facts


def hash_text(text):
    return hashlib.sha256(text.encode("utf-8", errors="surrogatepass")).hexdigest()


def reachable_nodes(tree):
    functions = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def local_nodes(statements):
        todo = list(statements)
        result = []
        while todo:
            node = todo.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            result.append(node)
            todo.extend(ast.iter_child_nodes(node))
        return result

    nodes = local_nodes(tree.body)
    visited = set()
    while True:
        called = {node.func.id for node in nodes if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        pending = called.intersection(functions) - visited
        if not pending:
            break
        for name in pending:
            visited.add(name)
            nodes.extend(local_nodes(functions[name].body))
    return nodes, len(functions) - len(visited)


def script_features(text):
    facts = {"sha256": hash_text(text), "characters": len(text), "parse_status": "PARSED",
             "analysis_boundary": "AST-only possible lexical reachability; no code executed, no issue truth inferred"}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        facts.update(parse_status="SYNTAX_ERROR", assertions=None, assertions_reachable=None)
        return facts
    nodes, uncalled = reachable_nodes(tree)
    all_nodes = list(ast.walk(tree))
    facts.update(assertions=sum(isinstance(node, ast.Assert) for node in all_nodes),
                 assertions_reachable=sum(isinstance(node, ast.Assert) for node in nodes),
                 raises_reachable=sum(isinstance(node, ast.Raise) for node in nodes),
                 uncalled_top_level_functions=uncalled,
                 except_handlers=sum(isinstance(node, ast.ExceptHandler) for node in nodes),
                 except_handlers_without_raise_or_exit=0,
                 rich_call_string_arguments=[], rich_calls_reachable=0)
    targets = {alias.asname or alias.name for node in all_nodes if isinstance(node, ast.ImportFrom)
               and node.module and node.module.startswith("rich") for alias in node.names}
    assignments = {}
    for node in nodes:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            value = node.value.value if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) else None
            assignments.setdefault(name, set()).add(value)
    # Distinct function scopes and branch histories are not interchangeable bindings.
    constants = {name: next(iter(values)) for name, values in assignments.items() if len(values) == 1 and None not in values}
    facts["ambiguous_string_variable_bindings"] = len(assignments) - len(constants)
    for node in nodes:
        if isinstance(node, ast.ExceptHandler):
            handler = list(ast.walk(node))
            exits = any(isinstance(n, ast.Raise) or isinstance(n, ast.Call) and (
                isinstance(n.func, ast.Name) and n.func.id in ["exit", "quit"] or
                isinstance(n.func, ast.Attribute) and n.func.attr in ["exit", "_exit"])
                        for n in handler)
            facts["except_handlers_without_raise_or_exit"] += not exits
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id not in targets:
            continue
        facts["rich_calls_reachable"] += 1
        for arg in node.args:
            value = arg.value if isinstance(arg, ast.Constant) and isinstance(arg.value, str) else constants.get(arg.id) if isinstance(arg, ast.Name) else None
            if value is not None:
                facts["rich_call_string_arguments"].append({
                    "sha256": hash_text(value), "length": len(value),
                    "contains_non_ascii": any(ord(char) > 127 for char in value),
                    "contains_surrogate_codepoint": any(0xD800 <= ord(char) <= 0xDFFF for char in value),
                    "contains_literal_unicode_escape_text": bool(re.search(r"\\[uU][0-9a-fA-F]{4}", value))})
    facts["nonzero_failure_enforcement_observed_in_ast"] = bool(facts["assertions_reachable"] or facts["raises_reachable"])
    return facts


def inline_scripts(command):
    scripts = []
    match = re.search(r"cat\s+<<\s*([A-Za-z0-9_]+)\s*>\s*([^\s]+)\s*\r?\n(.*?)\r?\n\1(?:\r?\n|$)", command, re.S)
    if match:
        scripts.append({"kind": "agent_heredoc", "path": match.group(2), "features": script_features(match.group(3))})
    try:
        tokens = shlex.split(command)
    except ValueError:
        return scripts, "AMBIGUOUS_SHELL_ARGUMENTS"
    for i, token in enumerate(tokens):
        if token == "-c" and i and tokens[i - 1] in ["python", "python3"] and i + 1 < len(tokens):
            scripts.append({"kind": "agent_inline_python", "path": None, "features": script_features(tokens[i + 1])})
    return scripts, "PARSED"


def recheck_relation(events):
    edits = [event for event in events if event.get("stage") == "edit" and event.get("source_path_argument")
             and event.get("status") == "ok"]
    last = edits[-1]["step_id"] if edits else None
    checks = [event for event in events if last is not None and event["step_id"] > last
              and event.get("tool_name") == "run_command" and event.get("is_python_or_test_invocation")]
    return {"last_successful_source_edit_step": last,
            "completed_python_or_test_rechecks": [event["step_id"] for event in checks if event.get("exit_code") is not None
                                                   and not event.get("budget_error")],
            "rejected_or_timed_out_rechecks": [event["step_id"] for event in checks if event.get("budget_error")
                                               or event.get("result_category") == "TIMEOUT"],
            "remaining_agent_budget_seconds": None,
            "budget_clock_boundary": "Trace thinking elapsed_s is not certified agent-clock remaining time; no headroom imputed"}


def main():
    frozen = load(HERE / "frozen-inputs.json")
    assert frozen["plan_sha256"] == digest(HERE / "PLAN.md")
    prior_path = ROOT / "experiments/downstream-audit-2026-10-03/audit-r2.json"
    prior = {row["run_id"]: row for row in load(prior_path)["runs"]}
    reviewed = []
    for entry in frozen["selected_runs"]:
        assert entry["task_id"] not in frozen["excluded_task_ids"]
        path = ROOT / entry["trace_path"]
        assert digest(path) == entry["trace_sha256"]
        trace = load(path)
        old = { (event["step_id"], event["call_index"]): event for event in prior[entry["run_id"]]["timeline"] if "step_id" in event}
        state, writes, events = {}, [], []
        for step in trace["steps"]:
            for index, call in enumerate(step.get("tool_calls", [])):
                event = dict(old[step["step_id"], index])
                args = call.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                if not isinstance(args, dict):
                    args = {}
                name = call.get("function_name")
                obs, integrity = observation(step)
                if name == "write_file" and event["status"] == "ok":
                    content = args.get("content")
                    script_path = args.get("filepath")
                    if isinstance(content, str) and isinstance(script_path, str) and script_path.endswith(".py") and len(script_path) < 150:
                        info = {"kind": "agent_file", "path": script_path, "writer_step": step["step_id"],
                                "writer_ref": event["trace_reference"], "features": script_features(content)}
                        state[script_path] = info
                        writes.append(info)
                if name != "run_command":
                    events.append(event)
                    continue
                command = args.get("command", "")
                if not isinstance(command, str):
                    command = ""
                scripts, shell_integrity = inline_scripts(command)
                for match in re.finditer(r"\bpython(?:3)?\s+([^\s;&]+\.py)\b", command):
                    if match.group(1) in state:
                        scripts.append(state[match.group(1)])
                details = obs.get("details", {})
                details = details if isinstance(details, dict) else {}
                stderr = str(obs.get("stderr", details.get("stderr", "")))
                message = str(obs.get("error_message", ""))
                duration = re.search(r"timed out after (\d+(?:\.\d+)?) seconds", message)
                error_classes = sorted(set(re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception))\s*:", stderr)))
                event.update(command_sha256=hash_text(command), scripts=scripts, shell_argument_integrity=shell_integrity,
                             is_python_or_test_invocation=bool(re.search(r"\b(?:python(?:3)?|pytest)\b", command)),
                             diagnostic_error_classes=error_classes,
                             timeout_seconds_reported=float(duration.group(1)) if duration else None,
                             observation_sha256=hash_text(json.dumps(obs, sort_keys=True)),
                             nonzero_runtime_error_observed=bool(error_classes and event["exit_code"] not in [None, 0]
                                                                 and "SyntaxError" not in error_classes))
                events.append(event)
        row = prior[entry["run_id"]]
        selected_events = [event for event in events if event.get("is_python_or_test_invocation")
                           or event.get("stage") == "edit" and event.get("source_path_argument") or event.get("stage") == "submission"]
        reviewed.append({"run_id": entry["run_id"], "task_id": entry["task_id"], "stratum": entry["stratum"],
                         "qualified_outcome": row["qualified_outcome"], "trace_ref": {"path": entry["trace_path"], "sha256": entry["trace_sha256"]},
                         "native_result": row["native_result"], "source_edit_count": row["source_argument_edit_count"],
                         "status_tool_calls": sum(event["tool_name"] == "get_status" for event in events),
                         "agent_script_writes": writes, "events": selected_events,
                         "final_edit_recheck": recheck_relation(events), "physical_usage_complete": "UNKNOWN",
                         "semantic_issue_relevance": "UNQUALIFIED: no issue/gold predicate or hidden test inspected"})
    value = {"schema_version": 1, "review_script_sha256": digest(Path(__file__)),
             "frozen_inputs_sha256": digest(HERE / "frozen-inputs.json"), "prior_audit_sha256": digest(prior_path),
             "runs": reviewed, "inference_calls": 0, "historical_commands_executed": 0,
             "new_design_tasks": 0, "source_or_test_snippets_reproduced": False}
    with (HERE / "review.json").open("x", encoding="utf-8") as output:
        json.dump(value, output, indent=2)
        output.write("\n")
    print("Reviewed six frozen trajectories using static ASTs. Printed success is a witness, not a verdict.")


if __name__ == "__main__":
    main()
