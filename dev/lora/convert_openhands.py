"""Stage 2: convert filtered Nebius OpenHands trajectories into OUR harness's conversation format (CPU only).

Input: eval/lora/nebius_stage1.jsonl (dev/lora/nebius_stage1.py). Output: eval/lora/nebius_converted.jsonl in the
same shape as eval/lora/trajectories.jsonl, so dev/lora/render_sft.py can render both.

Conversion (drop the trajectory whenever a step has no exact equivalent):
  system  -> our bundle's system prompt (submissions/<bundle>/prompts/system.md)
  user    -> our harness task prompt: repo + issue text (from <issue_description>) + the fixed sections copied from a
             real harness prompt (hosted budget values) + a partial workspace tree built from paths the trajectory saw
  assistant content + think(thought)   -> reasoning_content (OpenHands "Phase N" scaffolding removed)
  execute_bash(command)                -> run_command(command)     result {"status","stdout","stderr","exit_code"}
  str_replace_editor view (file)       -> read_file(filepath[, start_line, end_line])  result {"status","filepath","content"}
  str_replace_editor view (directory)  -> run_command("find <dir> -maxdepth 2 -not -path '*/.*'")
  str_replace_editor str_replace       -> edit_file(filepath, old_string, new_string)  result incl. a unified diff
  str_replace_editor create            -> write_file(filepath, content)                result {"status","filepath","size"}
  finish(message)                      -> submit_patch() then a final text-only reply (message)
Absolute repo paths (/workspace/<owner>__<repo>__<ver>) become /workspace-relative.

Quality filters (our prompt's rules and budget style): the final patch must not touch tests or leave root-level
scratch files; first source edit within --max-first-edit real calls; one trajectory per issue (fewest calls).
Command observations require a recognized exit-code footer. Missing metadata is not success.
The explicit --legacy-assume-zero-exit flag exists only to reproduce historical conversions.
Reserved task/repository headers are rejected before trajectory/patch decoding, and output paths must be new.
"""

import argparse
import collections
import difflib
import json
import re
from pathlib import Path
from source_intake import eligible_source_rows

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_SOURCE = ROOT / "eval/lora/trajectories.jsonl"  # a real harness task prompt to copy fixed sections from
BUDGET_CALLS = 36  # bf-tools36 budget (system prompt and task prompt both say 36)
SCRATCH = re.compile(r"(^|/)(repro|reproduce|debug|scratch|tmp|test_|check_)[^/]*\.py$")
TEST_PATH = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)conftest\.py$")
PHASE_LINE = re.compile(r"^\s*#*\s*Phase\s+\d+[^\n]*$", re.M | re.I)
PHASE_PHRASES = re.compile(r"[^.\n]*\bphases? (you )?(outlined|described|listed)[^.\n]*\.?\s*", re.I)
FOOTER = re.compile(r"\n?\[The command completed with exit code (-?\d+)\.\][\s\S]*$|\n?\[Command finished with exit code (-?\d+)\][\s\S]*$")


class Skip(Exception):
    pass


class Fold(Exception):
    """A step that cannot happen in our harness (e.g. OpenHands' strict view_range error): drop it, keep its reasoning."""


def fixed_sections(bundle_minutes=8):
    """Task-prompt sections after the problem statement, copied from a real harness prompt, hosted budget values."""
    ex = json.loads(open(TEMPLATE_SOURCE, encoding="utf-8").readline())
    user = ex["messages"][1]["content"]
    start = user.index("## Task Budget")
    end = user.index("## Workspace Layout")
    body = user[start:end]
    return re.sub(r"Time allowance: [\d.]+ minutes", f"Time allowance: {bundle_minutes} minutes", body)


def issue_text(user):
    m = (re.search(r"<issue_description>\s*([\s\S]*?)\s*</issue_description>", user)
         or re.search(r"--- BEGIN ISSUE ---\s*([\s\S]*?)\s*--- END ISSUE ---", user))  # Open-SWE-Traces prompt
    if not m:
        raise Skip("no issue_description")
    return m.group(1).strip()


def repo_root(user, trajectory=()):
    m = re.search(r"<uploaded_files>\s*(/workspace/[^\s<]+)\s*</uploaded_files>", user)
    if not m:  # Open-SWE-Traces names the checkout only in commands/paths: /workspace/<owner>__<repo>__<ver>
        blob = json.dumps([c.get("function") for t in trajectory for c in (t.get("tool_calls") or [])])
        m = re.search(r"(/workspace/[\w.-]+__[\w.-]+__[\w.-]+)", blob)
    if not m:
        raise Skip("no uploaded_files")
    return m.group(1).rstrip("/")


class Converter:
    def __init__(self, row, system_prompt, sections, *, require_exit_codes=True):
        self.row, self.system, self.sections = row, system_prompt, sections
        self.require_exit_codes = require_exit_codes
        self.root = None
        self.paths = set()

    def rel(self, p):
        p = (p or "").strip()
        # OpenHands keeps the repo in /workspace/<owner>__<repo>__<ver>; in our harness /workspace IS the repo root.
        if p in (self.root, self.root + "/", "/workspace", "/workspace/"):
            return "."
        if p.startswith(self.root + "/"):
            return p[len(self.root) + 1:]
        if p.startswith("/workspace/"):
            raise Skip("path outside repo root")
        return p

    def unroot(self, text):
        """The source checkout path (/workspace/<repo>) is /workspace in our harness: rewrite it in free text."""
        if not text or self.root in ("/workspace", ""):
            return text
        return text.replace(self.root + "/", "/workspace/").replace(self.root, "/workspace")

    def fix_cmd(self, cmd):
        return cmd.replace(self.root, "/workspace")

    def tree(self):
        dirs = set()
        for p in self.paths:
            parts = p.split("/")
            for i in range(1, min(len(parts), 3) + 1):
                dirs.add("./" + "/".join(parts[:i]))
        return "\n".join(sorted(dirs)[:400])

    def tool_result(self, name, args, obs):
        if name == "execute_bash":
            m = FOOTER.search(obs or "")
            if m is None and getattr(self, "require_exit_codes", True):
                raise Skip("command exit code unverified: no recognized source footer")
            code = int(next((g for g in m.groups() if g is not None), 0)) if m else 0
            out = (obs or "")[:m.start()] if m else (obs or "")
            return {"status": "ok" if code == 0 else "error", "stdout": self.unroot(out)[:5000], "stderr": "", "exit_code": code}
        raise Skip(f"no result mapping for {name}")

    def convert_call(self, call, obs):
        """Return (our_name, our_args, our_result_dict) or None for calls folded into reasoning."""
        name, a = call["function"]["name"], call["function"]["arguments"] or {}
        if name == "execute_bash":
            if not a.get("command", "").strip():
                raise Skip("empty bash command")
            return "run_command", {"command": self.fix_cmd(a["command"])}, self.tool_result(name, a, obs)
        if name == "str_replace_editor":
            cmd, path = a.get("command"), self.rel(a.get("path"))
            if cmd == "view":
                # Scale-SWE's OpenHands prints views without headers: a bare list of absolute paths for a directory,
                # a bare `cat -n` body for a file. Normalize both to the headed form handled below.
                first = (obs or "").split("\n", 1)[0].strip()
                if obs and first.startswith("/workspace") and all(
                        l.strip().startswith("/workspace") for l in obs.splitlines()[:50] if l.strip()):
                    obs = "Here's the files and directories:\n" + obs.split("\n", 1)[1] if "\n" in obs else ""
                elif obs and re.match(r"^\s*\d+\t", obs):
                    obs = f"Here's the result of running `cat -n` on {a.get('path')}:\n" + obs
                if obs and obs.startswith("Here's the files and directories"):
                    listing = [self.rel(l.strip()) for l in obs.splitlines()[1:] if l.strip().startswith("/workspace")]
                    self.paths.update(x.rstrip("/") for x in listing if x not in (".", ""))
                    find = f"find {path} -maxdepth 2 -not -path '*/.*'"
                    out = "\n".join("./" + x.rstrip("/") if not x.startswith(".") else x for x in listing)
                    return "run_command", {"command": find}, {"status": "ok", "stdout": out[:5000], "stderr": "", "exit_code": 0}
                if obs and obs.startswith("ERROR:\nInvalid `view_range` parameter"):
                    raise Fold()  # our read_file returns lines up to EOF instead of failing
                if not obs or "Here's the result of running `cat -n`" not in obs:
                    raise Skip("unexpected view output")
                body = obs.split(":\n", 1)[1] if ":\n" in obs else ""
                lines = [re.sub(r"^\s*\d+\t", "", l) for l in body.splitlines()]
                self.paths.add(path)
                args = {"filepath": path}
                vr = a.get("view_range")
                if isinstance(vr, list) and len(vr) == 2:
                    args["start_line"] = int(vr[0])
                    if int(vr[1]) > 0:
                        args["end_line"] = int(vr[1])
                return "read_file", args, {"status": "ok", "filepath": path, "content": "\n".join(lines)[:10000]}
            if cmd == "str_replace":
                # A miss becomes our edit_file error, worded exactly as the harness words it (exact-engine traces,
                # 2026-10-10); sanitize_sft keeps it untrained when a later edit of the file succeeds (recovery data).
                o = obs or ""
                edit_args = {"filepath": path, "old_string": a.get("old_str") or "", "new_string": a.get("new_str") or ""}
                if re.search(r"no match found for `old_str`|did not appear verbatim|No replacement was performed", o):
                    return ("edit_file", edit_args, {"status": "error", "error_type": "FileEditError", "error_message":
                            "Failed to replace: old_string not found. Ensure you're not escaping content incorrectly and "
                            "check whitespace, indentation, and context."})
                many = re.search(r"`old_str` found (\d+) times|Multiple occurrences of old_str", o)
                if many:
                    n = many.group(1) or "2"
                    return ("edit_file", edit_args, {"status": "error", "error_type": "FileEditError", "error_message":
                            f"Target string occurs {n} times in {path}. Please provide more surrounding context."})
                if "has been edited" not in o:
                    raise Skip("failed str_replace")
                self.paths.add(path)
                diff = "\n".join(difflib.unified_diff((a.get("old_str") or "").splitlines(),
                                                      (a.get("new_str") or "").splitlines(),
                                                      f"a/{path}", f"b/{path}", n=0, lineterm=""))
                return ("edit_file", {"filepath": path, "old_string": a.get("old_str") or "", "new_string": a.get("new_str") or ""},
                        {"status": "ok", "filepath": path, "occurrences": 1, "strategy": "exact", "diff": diff[:4000]})
            if cmd == "create":
                if "created successfully" not in (obs or ""):
                    raise Skip("failed create")
                self.paths.add(path)
                text = a.get("file_text") or ""
                return "write_file", {"filepath": path, "content": text}, {"status": "ok", "filepath": path, "size": len(text)}
            raise Skip(f"str_replace_editor {cmd}")
        if name == "finish":
            files = re.findall(r"^diff --git a/(\S+)", self.row["model_patch"] or "", re.M)
            return "submit_patch", {}, {"status": "ok", "patch_size": len(self.row["model_patch"] or ""), "files_changed": len(set(files))}
        raise Skip(f"tool {name}")

    def convert(self):
        tr = self.row["trajectory"]
        if len(tr) < 3 or tr[0]["role"] != "system" or tr[1]["role"] != "user":
            raise Skip("unexpected head")
        self.root = repo_root(tr[1]["content"] or "", tr)
        issue = issue_text(tr[1]["content"] or "")
        msgs = [{"role": "system", "content": self.system}]
        user_idx = len(msgs)
        msgs.append(None)  # task prompt filled after the tree is known
        pending_reasoning, final_message, call_no, first_edit = [], None, 0, None
        i = 2
        while i < len(tr):
            m = tr[i]
            if m["role"] != "assistant":
                i += 1
                continue
            # Open-SWE-Traces keeps reasoning in its own field; Nebius keeps it in content. Scale-SWE writes
            # "<think>reasoning</think>visible narration": keep only the reasoning (the narration mostly restates it,
            # and Gemma's tool-call turns carry no visible text); the finish step's narration becomes the final reply.
            content, visible = m.get("content") or "", ""
            th = re.search(r"<think>([\s\S]*?)</think>", content)
            if th:
                content, visible = th.group(1), content[th.end():].strip()
                if not content.strip():  # no private reasoning: the narration is all the model said
                    content, visible = visible, ""
            text = self.unroot(clean("\n".join(x for x in (m.get("reasoning_content"), content) if x)))
            calls = m.get("tool_calls") or []
            results = {}
            j = i + 1
            while j < len(tr) and tr[j]["role"] == "tool":
                results[tr[j].get("tool_call_id")] = tr[j].get("content") or ""
                j += 1
            reasoning = "\n".join(x for x in pending_reasoning + [text] if x.strip())
            pending_reasoning = []
            real = []
            for c in calls:
                if c["function"]["name"] == "think":
                    t = self.unroot(clean((c["function"]["arguments"] or {}).get("thought") or ""))
                    reasoning = "\n".join(x for x in (reasoning, t) if x.strip())
                elif c["function"]["name"] == "task_tracker":
                    continue
                else:
                    real.append(c)
            if not real:
                if not calls:  # plain text turn (rare): keep as reasoning for the next call
                    pending_reasoning.append(reasoning)
                else:
                    pending_reasoning.append(reasoning)
                i = j
                continue
            if len(real) > 1:
                raise Skip("parallel tool calls")
            c = real[0]
            try:
                name, args, result = self.convert_call(c, results.get(c.get("id")))
            except Fold:
                pending_reasoning.append(reasoning)
                i = j
                continue
            call_no += 1
            if name in ("edit_file", "write_file") and first_edit is None and not SCRATCH.search(args["filepath"]) \
                    and not TEST_PATH.search(args["filepath"]):
                first_edit = call_no
            cid = f"call_{call_no}"
            msgs.append({"role": "assistant", "content": "", "reasoning_content": reasoning,
                         "tool_calls": [{"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]})
            remaining = BUDGET_CALLS - call_no
            if remaining <= 10 and isinstance(result, dict):  # swegemma's _attach_low_budget_warning, verbatim
                result["budget_warning"] = (f"Only {remaining} tool call(s) remaining ({call_no}/{BUDGET_CALLS} used). "
                                            "Finalize your edits and call submit_patch soon.")
            msgs.append({"role": "tool", "tool_call_id": cid, "content": json.dumps(result, ensure_ascii=False)})
            if name == "submit_patch":
                final_message = self.unroot(clean((c["function"]["arguments"] or {}).get("message") or visible or ""))
                break
            i = j
        if final_message is None:
            raise Skip("no finish")
        msgs.append({"role": "assistant", "content": final_message[:3000] or "The fix is implemented and submitted."})
        user = (f"You are evaluating a software engineering task for repository {self.row['repo']}.\n\n"
                f"Problem Statement:\n{issue}\n\n" + self.sections +
                "## Workspace Layout\nThe repository is located at `/workspace`. Here is the directory tree (up to 3 levels):\n```\n"
                + self.tree() + "\n```")
        msgs[user_idx] = {"role": "user", "content": user}
        return msgs, call_no, first_edit


def clean(text):
    text = text.replace("<think>", "").replace("</think>", "\n")  # Scale-SWE keeps DeepSeek reasoning inline
    text = PHASE_PHRASES.sub("", PHASE_LINE.sub("", text))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def patch_ok(patch):
    files = re.findall(r"^diff --git a/(\S+)", patch or "", re.M)
    if not files:
        return "empty patch"
    if any(TEST_PATH.search(f) for f in files):
        return "patch touches tests"
    if any("/" not in f and SCRATCH.search(f) for f in files):
        return "patch keeps scratch file"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="eval/lora/nebius_stage1.jsonl")
    ap.add_argument("--out", default="eval/lora/nebius_converted.jsonl")
    ap.add_argument("--bundle", default="bf-tools36")
    ap.add_argument("--max-first-edit", type=int, default=20)
    ap.add_argument("--per-issue", type=int, default=1)
    ap.add_argument("--per-repo", type=int, default=0, help="cap examples per repository (0 = no cap)")
    ap.add_argument("--run-prefix", default="nebius:", help="run id prefix marking the public source (nebius:, scale:)")
    ap.add_argument("--legacy-assume-zero-exit", action="store_true",
                    help="historical reproduction only: assume exit 0 when source exit metadata is missing")
    a = ap.parse_args()
    out_path = ROOT / a.out
    if out_path.exists():
        raise SystemExit(f"Output already exists; choose a new versioned --out path: {out_path}")
    system = (ROOT / f"submissions/{a.bundle}/prompts/system.md").read_text(encoding="utf-8")
    sections = fixed_sections()
    reasons, per_issue = collections.Counter(), collections.defaultdict(list)
    for row in eligible_source_rows(ROOT / a.inp, reasons):
        why = patch_ok(row["model_patch"])
        if why:
            reasons[why] += 1
            continue
        try:
            msgs, calls, first_edit = Converter(row, system, sections,
                                                require_exit_codes=not a.legacy_assume_zero_exit).convert()
        except Skip as e:
            reasons[f"skip: {e}"] += 1
            continue
        if first_edit is None or first_edit > a.max_first_edit:
            reasons["late or no source edit"] += 1
            continue
        per_issue[row["instance_id"]].append({"task": row["instance_id"], "run": a.run_prefix + row["trajectory_id"],
                                              "repo": row["repo"], "tool_calls": calls, "first_edit": first_edit,
                                              "messages": msgs,
                                              "command_exit_policy": "legacy_assume_zero" if a.legacy_assume_zero_exit else "recognized_footer_required",
                                              "source": row.get("source", "nebius/SWE-rebench-openhands-trajectories (CC-BY-4.0)")})
    kept, per_repo = [], collections.Counter()
    for items in per_issue.values():
        items.sort(key=lambda x: x["tool_calls"])
        for ex in items[:a.per_issue]:
            if a.per_repo and per_repo[ex["repo"]] >= a.per_repo:
                reasons["over per-repo cap"] += 1
                continue
            per_repo[ex["repo"]] += 1
            kept.append(ex)
    with out_path.open("x", encoding="utf-8") as f:
        for ex in kept:
            f.write(json.dumps(ex) + "\n")
    repos = collections.Counter(e["repo"] for e in kept)
    calls = sorted(e["tool_calls"] for e in kept)
    print(json.dumps({"converted": len(kept), "distinct_issues": len(per_issue), "distinct_repos": len(repos),
                      "tool_calls_median": calls[len(calls) // 2] if calls else None,
                      "command_exit_policy": "legacy_assume_zero" if a.legacy_assume_zero_exit else "recognized_footer_required",
                      "rejected": dict(reasons.most_common(15)), "out": a.out}, indent=1))


if __name__ == "__main__":
    main()
