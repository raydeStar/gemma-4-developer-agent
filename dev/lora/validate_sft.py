"""Validate SFT examples against OUR harness contract before training (CPU only).

Checks every example in one or more JSONL files (eval/lora/trajectories.jsonl, eval/lora/nebius_converted*.jsonl):
  - message order: system, user, then assistant/tool pairs; every tool call answered by exactly one tool message
  - tool names exist in our tool schemas; required arguments present; no unknown argument names; argument types
  - no foreign-scaffold residue anywhere: /workspace/<owner>__<repo>__<ver> paths, OpenHands tool names
    (execute_bash, str_replace_editor, think, finish, task_tracker), "Phase N" scaffolding, "OpenHands"
  - exactly one submit_patch, followed by a final text-only assistant reply
  - no test-file edits (our prompt forbids them)
    python dev/lora/validate_sft.py eval/lora/trajectories.jsonl eval/lora/nebius_converted_2per.jsonl
"""

import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESIDUE = [re.compile(p) for p in (r"/workspace/[\w.-]+__[\w.-]+", r"\b(execute_bash|str_replace_editor|task_tracker)\b",
                                    r"(?im)^\s*#*\s*phase\s+\d", r"\bOpenHands\b")]
TEST_PATH = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$")
TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def schemas():
    out = {}
    for name in ("bf-tools36", "bf-verifyskill4"):
        for t in json.loads((ROOT / f"eval/lora/tools_{name}.json").read_text(encoding="utf-8")):
            f = t["function"]
            out[f["name"]] = f.get("parameters") or {}
    return out


def check(ex, tools):
    errs = []
    m = ex["messages"]
    if [x["role"] for x in m[:2]] != ["system", "user"]:
        errs.append("bad head")
    submits = 0
    for i, msg in enumerate(m[2:], 2):
        if msg["role"] == "assistant" and m[i - 1]["role"] == "assistant":
            errs.append("consecutive assistant turns")
        if msg["role"] == "assistant" and msg.get("train", True) is not False and not (msg.get("reasoning_content") or "").strip():
            errs.append("trainable assistant turn missing reasoning_content")
        for c in msg.get("tool_calls", []):
            name = c["function"]["name"]
            args = c["function"]["arguments"]
            args = json.loads(args) if isinstance(args, str) else args
            if name not in tools:
                errs.append(f"unknown tool {name}")
                continue
            props = tools[name].get("properties", {}) or {}
            for r in tools[name].get("required", []) or []:
                if r not in args:
                    errs.append(f"{name} missing {r}")
            for k, v in args.items():
                if k not in props:
                    errs.append(f"{name} unknown arg {k}")
                else:
                    want = TYPES.get(str(props[k].get("type", "")).lower())
                    if want and not isinstance(v, want):
                        errs.append(f"{name}.{k} type {type(v).__name__}")
            if name in ("edit_file", "write_file") and TEST_PATH.search(args.get("filepath", "")):
                errs.append("edits a test file")
            if name == "submit_patch":
                submits += 1
            nxt = m[i + 1] if i + 1 < len(m) else {}
            if nxt.get("role") != "tool" or nxt.get("tool_call_id") != c.get("id"):
                errs.append("tool call not answered")
    if submits != 1:
        errs.append(f"{submits} submit_patch calls")
    if m[-1]["role"] != "assistant" or m[-1].get("tool_calls") or not (m[-1].get("content") or "").strip():
        errs.append("no final text reply")
    blob = "\n".join((x.get("content") or "") + (x.get("reasoning_content") or "") +
                     "".join(json.dumps(c["function"]) for c in x.get("tool_calls", [])) for x in m[1:])
    for rx in RESIDUE:
        hit = rx.search(blob)
        if hit:
            errs.append(f"residue {hit.group(0)[:40]!r}")
    return errs


def main():
    tools = schemas()
    for path in sys.argv[1:]:
        counts, bad, n = collections.Counter(), 0, 0
        for line in open(path, encoding="utf-8"):
            n += 1
            errs = check(json.loads(line), tools)
            bad += bool(errs)
            counts.update(e.split(" '")[0] if e.startswith("residue") else e for e in set(errs))
        print(f"{path}: {n} examples, {n - bad} clean, {bad} with problems")
        for e, k in counts.most_common(12):
            print(f"   {k:4d}  {e}")


if __name__ == "__main__":
    main()
