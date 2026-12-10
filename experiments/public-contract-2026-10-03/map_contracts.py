"""Map public behavior classes to already-exposed probe ASTs; no scripts execute."""
import ast
import json
import re
import sys
from pathlib import Path

from recover import HERE, ROOT, digest, load
sys.path.insert(0, str(ROOT / "experiments/downstream-audit-2026-10-03"))
from audit import observation
sys.path.insert(0, str(ROOT / "experiments/correction-opportunity-2026-10-03"))
from review import inline_scripts


def call_features(source):
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {"parse_status": "SYNTAX_ERROR", "calls": []}
    calls = []
    aliases = {alias.asname or alias.name: alias.name for node in ast.walk(tree)
               if isinstance(node, ast.ImportFrom) for alias in node.names}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else "UNKNOWN"
            calls.append(aliases.get(name, name))
    return {"parse_status": "PARSED", "calls": sorted(set(calls)),
            "possible_group_constructor": "Group" in calls,
            "contains_ansi_escape_literal": any(isinstance(n, ast.Constant) and isinstance(n.value, str) and "\x1b" in n.value for n in ast.walk(tree)),
            "boundary": "Syntactic call names/literals only, not runtime semantics or dynamically constructed inputs"}


def heredoc_source(command):
    match = re.search(r"cat\s+<<\s*([A-Za-z0-9_]+)\s*>\s*[^\s]+\s*\r?\n(.*?)\r?\n\1(?:\r?\n|$)", command, re.S)
    return match.group(2) if match else None


def main():
    prior = load(ROOT / "experiments/correction-opportunity-2026-10-03/frozen-inputs.json")
    issues = load(HERE / "public-issues.json")
    rows = []
    for entry in prior["selected_runs"]:
        if entry["task_id"] not in ["rich_4006", "rich_3934"]:
            continue
        path = ROOT / entry["trace_path"]
        assert digest(path) == entry["trace_sha256"]
        trace = load(path)
        state, probes = {}, []
        for step in trace["steps"]:
            for call in step.get("tool_calls", []):
                name = call.get("function_name")
                args = call.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                if not isinstance(args, dict):
                    continue
                obs, integrity = observation(step)
                if name == "write_file" and obs.get("status") == "ok" and isinstance(args.get("content"), str):
                    state[args.get("filepath")] = args["content"]
                if name != "run_command":
                    continue
                command = args.get("command", "")
                if not isinstance(command, str):
                    continue
                snippets = []
                heredoc = heredoc_source(command)
                if heredoc is not None:
                    snippets.append(heredoc)
                import shlex
                try:
                    tokens = shlex.split(command)
                except ValueError:
                    tokens = []
                for i, token in enumerate(tokens):
                    if token == "-c" and i and tokens[i-1] in ["python", "python3"] and i+1 < len(tokens):
                        snippets.append(tokens[i+1])
                for match in re.finditer(r"\bpython(?:3)?\s+([^\s;&]+\.py)\b", command):
                    if match.group(1) in state:
                        snippets.append(state[match.group(1)])
                if snippets:
                    probes.append({"step_id": step["step_id"], "trace_reference": entry["trace_path"] + ":step:" + str(step["step_id"]),
                                   "features": [call_features(snippet) for snippet in snippets]})
        features = [feature for probe in probes for feature in probe["features"]]
        rows.append({"task_id": entry["task_id"], "run_id": entry["run_id"], "stratum": entry["stratum"],
                     "probes": probes,
                     "possible_group_constructor_observed": any(feature.get("possible_group_constructor") for feature in features),
                     "ansi_escape_literal_observed": any(feature.get("contains_ansi_escape_literal") for feature in features),
                     "scope": "Recorded agent-generated file, inline and heredoc probes only; formal suites and source reads are not reconstructed"})
    result = {"schema_version": 1, "script_sha256": digest(Path(__file__)), "public_source_receipt_sha256": digest(HERE / "public-issues.json"),
              "runs": rows, "independent_issue_reports": [
                  {"task_id": issue["task_id"], "url": issue.get("issue_url"), "body_sha256": issue.get("body_sha256"),
                   "status": issue["status"]} for issue in issues["issues"]],
              "causal_limit": "Missing public-case coverage is supported in these recorded probe forms; not proof of verifier cause or candidate gain",
              "inference_calls": 0, "historical_scripts_executed": 0, "new_tasks_opened": 0}
    with (HERE / "contract-probe-map.json").open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2)
        output.write("\n")
    print(json.dumps([{key: row[key] for key in ["task_id", "stratum", "possible_group_constructor_observed", "ansi_escape_literal_observed"]}
                      for row in rows], indent=2))


if __name__ == "__main__":
    main()
