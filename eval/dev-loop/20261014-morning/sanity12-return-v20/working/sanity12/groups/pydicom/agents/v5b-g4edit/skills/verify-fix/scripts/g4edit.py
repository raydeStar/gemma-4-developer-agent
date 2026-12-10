"""g4edit: atomic AST-validated Python source editor + one-call differential check and dynamic tracer.

Can be invoked via `run_skill_script(skill_name="verify-fix", file_path="scripts/g4edit.py", args=[...])`
or imported/executed from `/tmp/g4edit.py` in `run_command`.

Capabilities:
  1. `--replace FILE OLD NEW`:
     - Refuses to edit test files (`tests/`, `test_*.py`, `*_test.py`, `conftest.py`).
     - Requires an exact, unique match of `OLD` (unless `--all` is passed); on mismatch, reports nearby candidate lines.
     - Automatically runs `ast.parse()` on modified `.py` files and rolls back the file on `SyntaxError`/`IndentationError`.
  2. `--check-code CODE` or `--check [CHECK_FILE]`:
     - Saves `CODE` to `/tmp/verify_fix_check.py` (never polluting `/workspace`) and runs full differential verification
       (`diffcheck.run_diffcheck`) against the original git worktree and the edited repo, plus nearby existing tests!
  3. `--trace`:
     - Runs the check script under `sys.setprofile` to report executed repository functions and exception frames.
  4. `--view FILE [START] [END]`:
     - Prints numbered lines of `FILE`.
"""

import argparse
import ast
import difflib
import json
import os
import re
import shutil
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from diffcheck import SAVED, find_repo, is_test_path, run_diffcheck  # noqa: E402

TMP_SELF = os.path.join(tempfile.gettempdir(), "g4edit.py")
TMP_DIFFCHECK = os.path.join(tempfile.gettempdir(), "diffcheck.py")
TEST_GUARD = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)conftest\.py$")


def _install_to_tmp():
    """Copy g4edit.py and diffcheck.py to /tmp so `python3 /tmp/g4edit.py` or `import g4edit` works in run_command."""
    try:
        src_self = os.path.abspath(__file__)
        if os.path.isfile(src_self) and os.path.realpath(src_self) != os.path.realpath(TMP_SELF):
            shutil.copyfile(src_self, TMP_SELF)
        src_dc = os.path.join(SCRIPT_DIR, "diffcheck.py")
        if os.path.isfile(src_dc) and os.path.realpath(src_dc) != os.path.realpath(TMP_DIFFCHECK):
            shutil.copyfile(src_dc, TMP_DIFFCHECK)
    except Exception:
        pass


def resolve_repo_path(filepath, repo=None):
    repo = repo or find_repo()
    path = filepath if os.path.isabs(filepath) else os.path.join(repo, filepath)
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(repo)).replace("\\", "/")
    return path, rel


def view(filepath, start=1, end=120, repo=None):
    _install_to_tmp()
    path, rel = resolve_repo_path(filepath, repo)
    if not os.path.isfile(path):
        return {"status": "error", "message": f"File not found: {rel}"}
    lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    s = max(1, int(start))
    e = min(len(lines), int(end))
    snippet = "\n".join(f"{i}: {lines[i - 1]}" for i in range(s, e + 1))
    return {"status": "success", "filepath": rel, "total_lines": len(lines), "start_line": s, "end_line": e, "content": snippet}


def _nearest_lines(text, needle, max_hits=3):
    lines = text.splitlines()
    first_line = next((ln.strip() for ln in needle.splitlines() if ln.strip()), "")
    if not first_line:
        return []
    hits = []
    for idx, line in enumerate(lines, 1):
        ratio = difflib.SequenceMatcher(None, first_line, line.strip()).ratio()
        if first_line in line or ratio >= 0.65:
            lo = max(1, idx - 2)
            hi = min(len(lines), idx + 3)
            ctx = "\n".join(f"{i}: {lines[i - 1]}" for i in range(lo, hi + 1))
            hits.append({"line": idx, "score": round(ratio, 2), "context": ctx})
    hits.sort(key=lambda h: (-h["score"], h["line"]))
    return hits[:max_hits]


def replace(filepath, old, new, count=1, repo=None):
    """Atomic AST-validated replacement on a repository source file. Rolls back on SyntaxError."""
    _install_to_tmp()
    path, rel = resolve_repo_path(filepath, repo)
    if TEST_GUARD.search("/" + rel.lstrip("./")) or is_test_path(rel):
        raise ValueError(f"Refusing to modify test file: {rel}")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {rel}")
    original = open(path, encoding="utf-8").read()
    occurrences = original.count(old)
    if occurrences == 0:
        hints = _nearest_lines(original, old)
        raise ValueError(json.dumps({
            "status": "error",
            "filepath": rel,
            "message": "old_string not found in file. Copy exact lines from read_file.",
            "nearest_lines": hints,
        }))
    if count == 1 and occurrences > 1:
        line_nums = []
        pos = 0
        while True:
            idx = original.find(old, pos)
            if idx == -1:
                break
            line_nums.append(original.count("\n", 0, idx) + 1)
            pos = idx + max(1, len(old))
        raise ValueError(json.dumps({
            "status": "error",
            "filepath": rel,
            "message": f"old_string matched {occurrences} locations (lines {line_nums}); include 1-2 surrounding lines to make it unique.",
            "match_lines": line_nums,
        }))
    updated = original.replace(old, new, count if count > 0 else -1)
    if path.endswith(".py"):
        try:
            ast.parse(updated, filename=rel)
        except SyntaxError as exc:
            err_line = exc.lineno or 1
            upd_lines = updated.splitlines()
            lo = max(1, err_line - 3)
            hi = min(len(upd_lines), err_line + 3)
            preview = "\n".join(f"{i}: {upd_lines[i - 1]}" for i in range(lo, hi + 1))
            raise SyntaxError(json.dumps({
                "status": "error",
                "filepath": rel,
                "message": f"Rolled back edit: SyntaxError at line {err_line}: {exc.msg}",
                "error_context": preview,
            })) from exc
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(updated)
    first_idx = updated.find(new)
    start_line = updated.count("\n", 0, max(0, first_idx)) + 1
    end_line = start_line + new.count("\n")
    upd_lines = updated.splitlines()
    lo = max(1, start_line - 2)
    hi = min(len(upd_lines), end_line + 2)
    snippet = "\n".join(f"{i}: {upd_lines[i - 1]}" for i in range(lo, hi + 1))
    return {
        "status": "success",
        "filepath": rel,
        "ast_valid": path.endswith(".py"),
        "edited_lines": f"{start_line}-{end_line}",
        "preview": snippet,
    }


def write_check(code):
    """Save check code directly to /tmp/verify_fix_check.py (never touches /workspace)."""
    _install_to_tmp()
    ast.parse(code, filename="check_issue.py")
    with open(SAVED, "w", encoding="utf-8", newline="\n") as f:
        f.write(code)
    return SAVED


def main():
    _install_to_tmp()
    ap = argparse.ArgumentParser()
    ap.add_argument("--view", nargs="+", metavar="ARG", help="FILE [START] [END]")
    ap.add_argument("--replace", nargs=3, action="append", metavar=("FILE", "OLD", "NEW"),
                    help="atomic AST-checked replacement in FILE")
    ap.add_argument("--all", action="store_true", help="replace all occurrences instead of requiring a single match")
    ap.add_argument("--check-code", help="inline Python check script to save and run differentially")
    ap.add_argument("--check", nargs="?", const="check_issue.py", default=None,
                    help="run full differential check (default: check_issue.py or saved check)")
    ap.add_argument("--trace", action="store_true", help="run check with dynamic repository call/exception tracing")
    ap.add_argument("--regression-only", action="store_true")
    ap.add_argument("--timeout", type=int, default=90)
    a = ap.parse_args()

    out = {}
    if a.view:
        fp = a.view[0]
        s = int(a.view[1]) if len(a.view) > 1 else 1
        e = int(a.view[2]) if len(a.view) > 2 else s + 100
        out["view"] = view(fp, s, e)

    if a.replace:
        edits = []
        for fp, old_s, new_s in a.replace:
            try:
                edits.append(replace(fp, old_s, new_s, count=0 if a.all else 1))
            except (ValueError, SyntaxError, FileNotFoundError) as exc:
                msg = str(exc)
                try:
                    err_obj = json.loads(msg)
                except Exception:
                    err_obj = {"status": "error", "filepath": fp, "message": msg}
                out["edit_error"] = err_obj
                print(json.dumps(out))
                return
        out["edits"] = edits

    if a.check_code is not None:
        try:
            write_check(a.check_code)
        except SyntaxError as exc:
            out["verdict"] = "BROKEN_CHECK"
            out["detail"] = f"SyntaxError in --check-code at line {exc.lineno}: {exc.msg}"
            print(json.dumps(out))
            return

    should_run_check = (a.check is not None) or (a.check_code is not None) or a.trace or a.regression_only
    if should_run_check:
        check_target = a.check or SAVED
        dc = run_diffcheck(check_target, timeout=a.timeout, regression_only=a.regression_only, trace_only=a.trace)
        out.update(dc)

    print(json.dumps(out))


if __name__ == "__main__":
    main()
