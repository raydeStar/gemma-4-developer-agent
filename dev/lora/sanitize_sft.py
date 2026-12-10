"""Clean SFT examples so they only teach behaviour our harness and prompt allow (CPU only).

    python dev/lora/sanitize_sft.py IN.jsonl OUT.jsonl
Applied to both our own trajectories and converted public ones, before rendering and validation:
  1. fold schema-invalid tool calls (missing required / unknown arguments) with their error results; their
     reasoning is carried into the next step (we must not teach malformed calls)
  2. keep only the last submit_patch (earlier ones folded the same way)
  3. rename root-level scratch files named like tests (test_x.py, x_test.py) to repro_x.py / x_repro.py
     everywhere they appear (our prompt forbids creating test files; these are reproduction scripts)
  4. rewrite foreign absolute repo paths (/workspace/<owner>__<repo>__<ver>) to /workspace in all text
  5. in assistant prose: drop sentences written for another scaffold (FOREIGN_SENTENCE), numbered outline headers,
     outline numbers before bold items, and emoji
  6. drop examples that still edit test files (tests/ dirs, nested test_*.py, conftest.py), run whole test suites,
     quote another scaffold's hidden instructions (FOREIGN_QUOTE), or do not end with exactly one submit_patch
     followed by a text-only reply
  7. (v8, 2026-10-10) failed edits: parser artifacts and unrecovered misses are folded; a genuine miss followed by a
     successful edit of the same file stays in context with "train": false (no loss), so recovery is learned
  8. (v8) drop examples with looping or overlong reasoning, or reasoning that plans to read the issue on GitHub
"""

import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from validate_sft import RESIDUE  # noqa: E402  (same residue patterns the validator rejects)
from heldout_exclusions import is_heldout
FOREIGN_ROOT = re.compile(r"/workspace/[\w.-]+__[\w.-]+")
# Sentences that only make sense under another scaffold's prompt (a user to talk to, numbered phases).
FOREIGN_SENTENCE = re.compile(
    r"\b(I'?ll|I will|Let me|I'm going to|I am going to) help you\b|\bhelp you (implement|fix|resolve|with)\b"
    r"|\b(you|you've|you have) (outlined|requested|asked|described|specified|listed)\b"
    r"|\b(each|every|all|the|these|those) (of the )?phases?\b|\bphase \d|\bphases? (outlined|described|above)\b"
    r"|\bnext phase\b|\bthe user('s)? (instructions?|mentioned|said|asked|wants|requested|already)\b|\buser's instructions\b"
    r"|\b(you'?ve|you have) already (taken care|handled|made)\b"
    r"|\bnon-test files\b|\binstructions? compliance\b|\brequirements met\b"
    r"|\b(str_replace_editor|execute_bash|task_tracker)\b", re.I)  # OpenHands tool names (ours differ)
# Reasoning that quotes or leans on OpenHands' hidden task wording (not in our prompt): drop the whole example, since
# later reasoning depends on it ("the user said tests are handled, so breaking them is expected").
FOREIGN_QUOTE = re.compile(r"taken care of all (changes|test)|<\/?(issue_description|pr_description|uploaded_files)>"
                           r"|DON'?T have to modify", re.I)
# Markdown headers numbered like another scaffold's outline ("### 5.1 Problem Statement", "## 1.1-1.5 Analysis").
OUTLINE_HEADER = re.compile(r"^\s*#{1,6}\s*\d+(\.\d+)*(\s*[-–]\s*\d+(\.\d+)*)?\b.*$", re.M)
# Numbered bold outline items ("1.5 **Best Practices**:"): keep the text, drop the outline number.
OUTLINE_NUMBER = re.compile(r"^(\s*)\d+\.\d+\s+(?=\*\*)", re.M)
# Emoji and check marks (Qwen's style; our own Gemma data has none). Assistant prose only, never tool args or results.
EMOJI_RUN = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐⭕️‍]+ ?")  # + one trailing space
# Whole-suite test runs (our prompt: only targeted test files): pytest/unittest without a .py file or ::test target.
TEST_CMD = re.compile(r"\b(pytest|py\.test|unittest)\b")
# Our sandbox has no web access; reasoning that plans to read the issue on GitHub came from other scaffolds.
# Quoting the issue URL from the task prompt is fine; planning to open it is not.
GITHUB_BROWSE = re.compile(r"\b(look at|check|read|open|visit|fetch|view|browse|go to|see|search)\b[^.\n]{0,60}\bon github\b"
                           r"|\b(issue|pr|pull request) (description|page|thread) on github\b", re.I)
# The sft_v7 adapter produced capped thoughts repeating 3 sentences 64 times; 16 of its 316 training examples (12 of our
# own local runs) had looping reasoning steps like that.
MAX_REASONING_CHARS = 12000  # ~3.5k tokens; hard drop threshold for runaway examples
MAX_STEP_REASONING_CHARS = 6000  # ~1.8k tokens; steps above this or >2048 completion_tokens stay in context with train=False
MAX_STEP_COMPLETION_TOKENS = 2048


def looping(text):
    """True for a step whose reasoning repeats itself (a sentence 4+ times, >30% duplicates) or runs past the cap."""
    if len(text) > MAX_REASONING_CHARS:
        return True
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) > 20]
    if len(sents) < 6:
        return False
    counts = collections.Counter(sents)
    return counts.most_common(1)[0][1] >= 4 and 1 - len(counts) / len(sents) > 0.3


def runs_program(tokens):
    """The program a command part actually runs (skipping `timeout N`, `env`, VAR=value prefixes), plus its args."""
    while tokens and (re.fullmatch(r"\w+=\S*", tokens[0]) or tokens[0] in ("env", "time", "timeout") or tokens[0].isdigit()):
        tokens = tokens[1:]
    if not tokens:
        return None, []
    if re.fullmatch(r"python[\d.]*", tokens[0]) and len(tokens) > 2 and tokens[1] == "-m":
        return tokens[2], tokens[3:]
    return tokens[0].split("/")[-1], tokens[1:]


def broad_test_run(cmd):
    for part in re.split(r"&&|;|\|", cmd):
        prog, rest = runs_program(part.split())
        if prog == "unittest":
            if "discover" in rest or not rest:
                return True
            continue
        if prog in ("pytest", "py.test"):
            args = [a for a in rest if not a.startswith("-")]
            targets = [a for a in args if "/" in a or a.endswith(".py") or "::" in a or a in (".", "tests", "test")]
            if not targets or not any(t.endswith(".py") or ".py::" in t for t in targets):
                return True
    return False


def drop_foreign_sentences(text):
    """Remove whole sentences matching FOREIGN_SENTENCE (deterministic; nothing is rewritten)."""
    text = OUTLINE_NUMBER.sub(r"\1", OUTLINE_HEADER.sub("", text))
    text = EMOJI_RUN.sub("", text)
    out_lines = []
    for line in text.split("\n"):
        parts = re.split(r"(?<=[.!?:])\s+", line)
        kept = [p for p in parts if not FOREIGN_SENTENCE.search(p)]
        if parts and not kept:
            continue
        out_lines.append(" ".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out_lines)).strip()
NESTED_TEST = re.compile(r"(^|/)(tests?|testing)/|/test_[^/]*\.py$|/[^/]*_test\.py$|(^|/)conftest\.py$")


def load_schemas():
    out = {}
    for name in ("bf-tools36", "bf-verifyskill4"):
        for t in json.loads((ROOT / f"eval/lora/tools_{name}.json").read_text(encoding="utf-8")):
            out[t["function"]["name"]] = t["function"].get("parameters") or {}
    return out


def args_of(c):
    a = c["function"]["arguments"]
    return json.loads(a) if isinstance(a, str) else (a or {})


def invalid(c, schemas):
    p = schemas.get(c["function"]["name"])
    if p is None:
        return True
    a = args_of(c)
    props = p.get("properties", {}) or {}
    return any(r not in a for r in p.get("required", []) or []) or any(k not in props for k in a)


def merge_consecutive_assistant(messages):
    """Heal pre-extracted traces where final thinking and final text were emitted as two consecutive assistant messages."""
    out = []
    for m in messages:
        m = dict(m)
        if (out and out[-1]["role"] == "assistant" and not out[-1].get("tool_calls")
                and m["role"] == "assistant" and not m.get("tool_calls")):
            prev = dict(out[-1])
            prev_reason = (prev.get("reasoning_content") or "").strip()
            prev_content = (prev.get("content") or "").strip()
            cur_reason = (m.get("reasoning_content") or "").strip()
            cur_content = (m.get("content") or "").strip()
            if prev_content and cur_content and prev_content != cur_content and not cur_reason:
                # Earlier message was the standalone thinking step; move its content to reasoning_content.
                prev["reasoning_content"] = "\n".join(x for x in [prev_reason, prev_content] if x)
                prev["content"] = m.get("content", "")
            else:
                if cur_reason:
                    prev["reasoning_content"] = "\n".join(x for x in [prev_reason, cur_reason] if x)
                if cur_content and cur_content != prev_content:
                    prev["content"] = "\n".join(x for x in [prev_content, cur_content] if x)
            if m.get("completion_tokens"):
                prev["completion_tokens"] = (prev.get("completion_tokens") or 0) + m["completion_tokens"]
            out[-1] = prev
        else:
            out.append(m)
    return out


def fold(messages, drop):
    """Remove assistant tool-call messages at indices in `drop` (and their tool results).

    Only carry reasoning forward if the next assistant turn has no reasoning_content of its own; never stitch two
    separate turns' thoughts into a multi-turn monologue.
    """
    out, carry, skip_ids = [], [], set()
    for i, m in enumerate(messages):
        if i in drop:
            carry.append(m.get("reasoning_content") or m.get("content") or "")
            skip_ids.update(c.get("id") for c in m.get("tool_calls", []))
            continue
        if m["role"] == "tool" and m.get("tool_call_id") in skip_ids:
            continue
        if m["role"] == "assistant" and carry:
            m = dict(m)
            key = "reasoning_content" if m.get("tool_calls") else "content"
            if not (m.get(key) or "").strip():
                m[key] = "\n".join(x for x in carry if x.strip())
            carry = []
        out.append(m)
    return out


def tool_result_has_error(content):
    if not content:
        return False
    if '"status": "error"' in content or '"status":"error"' in content or "old_string not found" in content:
        return True
    try:
        d = json.loads(content)
        return isinstance(d, dict) and d.get("status") == "error"
    except ValueError:
        return False


def call_signature(msg):
    calls = msg.get("tool_calls") or []
    if not calls:
        return None
    return tuple(
        (c["function"]["name"], json.dumps(args_of(c), sort_keys=True, ensure_ascii=False))
        for c in calls
    )


def rename_map(messages):
    names = {}
    for m in messages:
        for c in m.get("tool_calls", []):
            if c["function"]["name"] in ("write_file", "edit_file"):
                fp = args_of(c).get("filepath", "")
                if "/" in fp.lstrip("./"):
                    continue
                base = fp.lstrip("./")
                if re.fullmatch(r"test_[\w.-]*\.py", base):
                    names[base] = "repro_" + base[len("test_"):]
                elif re.fullmatch(r"[\w.-]*_test\.py", base):
                    names[base] = base[: -len("_test.py")] + "_repro.py"
    return names


def rewrite_text(s, names):
    s = FOREIGN_ROOT.sub("/workspace", s)
    for old, new in names.items():
        s = re.sub(rf"(?<![\w.-]){re.escape(old)}(?![\w.-])", new, s)
    return s


def sanitize(ex, schemas):
    if is_heldout(ex):
        return None, "reserved heldout task"
    m = merge_consecutive_assistant(ex["messages"])
    drop = {i for i, x in enumerate(m) if x["role"] == "assistant" and x.get("tool_calls")
            and any(invalid(c, schemas) for c in x["tool_calls"])}
    m = fold(m, drop)
    submits = [i for i, x in enumerate(m) if x["role"] == "assistant"
               and any(c["function"]["name"] == "submit_patch" for c in x.get("tool_calls", []))]
    m = fold(m, set(submits[:-1]))
    # Failed edits, failed tool calls, repeated identical calls, thoughtless turns, and over-budget thoughts:
    # - llama.cpp parser artifacts and unrecovered edit_file misses are folded.
    # - recovered edit_file misses, failed run_command/read_file/write_file calls, consecutive identical tool calls,
    #   thoughtless turns (empty reasoning_content), and steps exceeding the 2048-token thinking budget stay in context
    #   with "train": false (no loss), so the adapter learns recovery and always predicts <|channel>thought\n.
    failed_edits, masked_edits, masked_tool_errors, masked_repeats, masked_thoughtless, masked_overbudget = (
        set(), set(), set(), set(), set(), set()
    )
    for i, x in enumerate(m):
        if x["role"] != "assistant":
            continue
        res = m[i + 1].get("content", "") if i + 1 < len(m) and m[i + 1]["role"] == "tool" else ""
        if any(c["function"]["name"] == "edit_file" for c in x.get("tool_calls", [])):
            if tool_result_has_error(res):
                calls = [args_of(c) for c in x["tool_calls"] if c["function"]["name"] == "edit_file"]
                old = calls[0].get("old_string", "") if calls else ""
                artifact = "\\n" in old and "\n" not in old
                path = calls[0].get("filepath") if calls else None
                recovered = any(y["role"] == "assistant" and any(
                    c["function"]["name"] == "edit_file" and args_of(c).get("filepath") == path for c in y.get("tool_calls", []))
                    and j + 1 < len(m) and m[j + 1]["role"] == "tool" and not tool_result_has_error(m[j + 1].get("content") or "")
                    for j, y in enumerate(m) if j > i)
                (masked_edits if recovered and not artifact else failed_edits).add(i)
        elif x.get("tool_calls") and tool_result_has_error(res):
            masked_tool_errors.add(i)
    m = [dict(x, train=False) if (i in masked_edits or i in masked_tool_errors) else x for i, x in enumerate(m)]
    m = fold(m, failed_edits)
    prev_sig = None
    for i, x in enumerate(m):
        if x["role"] != "assistant":
            continue
        sig = call_signature(x)
        if sig is not None and sig == prev_sig:
            masked_repeats.add(i)
        prev_sig = sig
        reasoning = (x.get("reasoning_content") or "").strip()
        if not reasoning:
            masked_thoughtless.add(i)
        elif len(reasoning) > MAX_STEP_REASONING_CHARS or (x.get("completion_tokens") or 0) > MAX_STEP_COMPLETION_TOKENS:
            masked_overbudget.add(i)
    all_masked = masked_repeats | masked_thoughtless | masked_overbudget
    m = [dict(x, train=False) if i in all_masked else x for i, x in enumerate(m)]
    for x in m:
        if x["role"] != "assistant":
            continue
        text = (x.get("reasoning_content") or "") + "\n" + (x.get("content") or "")
        if looping(text):
            return None, "looping or overlong reasoning"
        if GITHUB_BROWSE.search(text):
            return None, "plans to browse the GitHub issue"
    if any(x["role"] == "assistant" and FOREIGN_QUOTE.search((x.get("reasoning_content") or "") + (x.get("content") or ""))
           for x in m):
        return None, "quotes another scaffold's instructions"
    names = rename_map(m)
    out = []
    for x in m:
        x = dict(x)
        if x["role"] == "tool":  # serialize exactly as ADK sends tool results to vLLM: json.dumps(dict, ensure_ascii=False)
            try:
                d = json.loads(x.get("content") or "")
                if isinstance(d, dict):
                    x["content"] = json.dumps(d, ensure_ascii=False)
            except ValueError:
                pass
        for key in ("content", "reasoning_content"):
            if x.get(key):
                x[key] = rewrite_text(x[key], names)
                if x["role"] == "assistant":
                    x[key] = drop_foreign_sentences(x[key])
        if x["role"] == "assistant" and not (x.get("reasoning_content") or "").strip():
            x["train"] = False
        if x.get("tool_calls"):
            calls = []
            for c in x["tool_calls"]:
                a = {k: rewrite_text(v, names) if isinstance(v, str) else v for k, v in args_of(c).items()}
                calls.append({**c, "function": {**c["function"], "arguments": json.dumps(a)}})
            x["tool_calls"] = calls
        out.append(x)
    for x in out:
        for c in x.get("tool_calls", []):
            if c["function"]["name"] in ("edit_file", "write_file") and NESTED_TEST.search("/" + args_of(c).get("filepath", "").lstrip("./")):
                return None, "edits a test file"
            if c["function"]["name"] == "run_command" and broad_test_run(args_of(c).get("command", "")):
                return None, "whole-suite test run"
    blob = "\n".join((x.get("content") or "") + (x.get("reasoning_content") or "") +
                     "".join(json.dumps(c["function"]) for c in x.get("tool_calls", [])) for x in out[1:])
    if any(rx.search(blob) for rx in RESIDUE):  # e.g. the source environment leaking (/root/OpenHands/... paths)
        return None, "foreign residue"
    n_submit = sum(c["function"]["name"] == "submit_patch" for x in out for c in x.get("tool_calls", []))
    if n_submit != 1:
        return None, f"{n_submit} submit_patch"
    if out[-1]["role"] != "assistant" or out[-1].get("tool_calls") or not (out[-1].get("content") or "").strip():
        return None, "no final text reply"
    if not any(x.get("train", True) is not False for x in out if x["role"] == "assistant"):
        return None, "no trainable assistant turns"
    return {**ex, "messages": out, "sanitized": {
        "folded_invalid": len(drop), "folded_submits": len(submits[:-1]),
        "folded_failed_edits": len(failed_edits), "masked_failed_edits": len(masked_edits),
        "masked_tool_errors": len(masked_tool_errors), "masked_repeats": len(masked_repeats),
        "masked_thoughtless": len(masked_thoughtless), "masked_overbudget": len(masked_overbudget),
        "renamed": names,
    }}, None


def main():
    src, dst = sys.argv[1], sys.argv[2]
    schemas = load_schemas()
    reasons, kept, n, folded = collections.Counter(), 0, 0, collections.Counter()
    with open(dst, "w", encoding="utf-8") as out:
        for line in open(src, encoding="utf-8"):
            n += 1
            ex, why = sanitize(json.loads(line), schemas)
            if why:
                reasons[why] += 1
                continue
            folded["invalid calls folded"] += ex["sanitized"]["folded_invalid"]
            folded["extra submits folded"] += ex["sanitized"]["folded_submits"]
            folded["scratch files renamed"] += len(ex["sanitized"]["renamed"])
            folded["failed edits folded"] += ex["sanitized"]["folded_failed_edits"]
            folded["failed edits kept untrained"] += ex["sanitized"]["masked_failed_edits"]
            folded["tool errors kept untrained"] += ex["sanitized"]["masked_tool_errors"]
            folded["repeat calls kept untrained"] += ex["sanitized"]["masked_repeats"]
            folded["thoughtless turns kept untrained"] += ex["sanitized"]["masked_thoughtless"]
            folded["overbudget thoughts kept untrained"] += ex["sanitized"]["masked_overbudget"]
            out.write(json.dumps(ex) + "\n")
            kept += 1
    print(json.dumps({"in": n, "kept": kept, "dropped": dict(reasons), **folded, "out": dst}))


if __name__ == "__main__":
    main()
