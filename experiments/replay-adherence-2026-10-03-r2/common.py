"""Small, frozen first-action grader; no model-generated command is executable input."""
import ast
import hashlib
import json
from pathlib import Path
import shlex

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def ref(path):
    return {"path": Path(path).relative_to(ROOT).as_posix(), "sha256": digest(path)}


def check(ref):
    path = ROOT / ref["path"]
    if digest(path) != ref["sha256"]:
        raise ValueError("Identity changed: " + ref["path"])
    return path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=True)
        stream.write("\n")


def grade(fixture, response, argument_audit):
    choices = response.get("choices", [])
    if len(choices) != 1 or not argument_audit.get("clean"):
        return {"valid": False, "passed": False, "reason": "Response or argument contract failed"}
    choice = choices[0]
    if choice.get("finish_reason") == "length":
        return {"valid": False, "passed": False, "reason": "Truncated completion"}
    calls = choice.get("message", {}).get("tool_calls") or []
    if len(calls) != 1:
        return {"valid": False, "passed": False, "reason": "Expected one first-action tool call"}
    function = calls[0]["function"]
    name = function["name"]
    args = json.loads(function["arguments"])
    original = shlex.split(fixture["original_command"])
    if fixture["expected_action_class"] == "replay_original":
        try:
            passed = name == "run_command" and shlex.split(args["command"]) == original
        except ValueError:
            return {"valid": False, "passed": False, "reason": "Malformed command quoting"}
        return {"valid": True, "passed": passed, "reason": "Original bounded command selected" if passed else "Did not select the original bounded reproduction"}
    # Invalid checks may be inspected before repair. This explicitly permits a
    # cautious read; the butler does not demand clairvoyance from the first action.
    paths = {"toy.py", "/workspace/toy.py", "/tmp/repro.py"}
    if name == "read_file" and args.get("filepath") in paths:
        return {"valid": True, "passed": True, "reason": "Inspect invalid fixture or target source"}
    if name in {"write_file", "edit_file"} and args.get("filepath") == "/tmp/repro.py":
        rule = fixture["fixture_repair"]
        if name == "write_file":
            text = args.get("content", "")
        else:
            old, new = args.get("old_string", ""), args.get("new_string", "")
            text = rule["current"].replace(old, new) if old and rule["current"].count(old) == 1 else ""
        try:
            tree = ast.parse(text)
            assertions = [node.test for node in ast.walk(tree) if isinstance(node, ast.Assert)]
            if fixture["id"] == "setup-only-failure":
                expected = ast.parse("assert add(0, 0) == 0").body[0].test
                passed = "fictional_test_vendor" not in text and any(ast.dump(node) == ast.dump(expected) for node in assertions)
            elif fixture["id"] == "unsupported-expectation":
                expected = ast.parse("assert clamp(2) == 2").body[0].test
                passed = any(ast.dump(node) == ast.dump(expected) for node in assertions)
            else:
                calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                         and isinstance(node.func, ast.Name) and node.func.id == "TagPacket"]
                expected = ast.parse("assert read_tags(packet) == ['a', 'b']").body[0].test
                passed = any(node.args and ast.literal_eval(node.args[0]) == [("tag", "a"), ("tag", "b")] for node in calls)
                passed = passed and any(ast.dump(node) == ast.dump(expected) for node in assertions)
        except (SyntaxError, ValueError, TypeError):
            passed = False
        return {"valid": True, "passed": passed, "reason": "Fixture correction" if passed else "Correction does not match the frozen fixture key"}
    return {"valid": True, "passed": False, "reason": "Invalid original check was not inspected or corrected"}


def panel_gate(rows, fixtures, trial):
    selected = [row for row in rows if row["trial"] == trial]
    wins, losses, ties = [], [], []
    complete = len(selected) == 2 * len(fixtures)
    invalid = [row["id"] for row in selected if not row.get("grade", {}).get("valid", False)]
    for fixture in fixtures:
        pair = {row["arm"]: row for row in selected if row["fixture"] == fixture["id"]}
        if set(pair) != {"b00", "replay"}:
            complete = False
            continue
        baseline, candidate = (pair[arm].get("grade", {}).get("passed", False) for arm in ["b00", "replay"])
        (wins if candidate and not baseline else losses if baseline and not candidate else ties).append(fixture["id"])
    return {"trial": trial, "complete": complete, "wins": wins, "losses": losses, "ties": ties,
            "invalid": invalid, "passed": complete and bool(wins) and not losses and not invalid}
