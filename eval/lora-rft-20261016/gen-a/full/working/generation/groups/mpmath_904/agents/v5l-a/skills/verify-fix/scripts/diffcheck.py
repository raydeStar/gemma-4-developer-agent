"""Differential check + dynamic repo tracer: run a check script, and nearby existing tests, against the original code and the edited repository.

The original code comes from a temporary `git worktree` of the harness baseline (or HEAD), so the agent's working-tree
edits are never touched. The check script is written by the agent at the repository root (write_file only accepts
workspace paths); it is moved out of the repository before running so it never ends up in the patch, and the saved
copy is reused on reruns until the agent writes a new one.

Features in v5a-guardplus:
  - Fixed src/-layout PYTHONPATH isolation (`env_for(orig, exclude=repo)`) and `*_test.py` test discovery (`is_test_file`).
  - Empty-source-diff guard (`NO_CHANGES` verdict when no non-test, non-scratch Python files were modified).
  - Dynamic repository call-tree and exception-frame localizer (`--trace` mode and automatic `repo_trace` on `FAIL` / `NO_CHANGES`).
  - Compact `state_summary` (`edited_files`, `changed_symbols`, `verify_attempt`) resilient to context compaction.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

# The sandbox user may not own the repository; without this git refuses ("dubious ownership").
GIT = ["git", "-c", "safe.directory=*", "-c", "core.safecrlf=false"]
SAVED = os.path.join(tempfile.gettempdir(), "verify_fix_check.py")
STATE_FILE = os.path.join(tempfile.gettempdir(), "verify_fix_state.json")
MAX_TEST_FILES = 3
# File stems too generic to identify related tests by name.
GENERIC = {"__init__", "utils", "util", "models", "main", "core", "base", "common", "types", "helpers", "compat", "_compat"}
CHECK_ERRORS = ("SyntaxError", "IndentationError", "NameError")
# Root-level scratch scripts (reproductions, checks) are not source changes.
SCRATCH = re.compile(r"^(repro|reproduce|debug|scratch|tmp|check|verify)[^/]*\.py$")

TRACE_HARNESS = r"""
import json, os, runpy, sys, traceback

script_path = sys.argv[1]
repo_root = os.path.realpath(sys.argv[2])
trace_out = sys.argv[3]
sys.argv = [script_path] + sys.argv[4:]

called = []
seen = set()

def _is_repo_file(filename):
    if not filename or filename.startswith("<"):
        return None
    real = os.path.realpath(filename)
    if not (real.startswith(repo_root + os.sep) or real == repo_root):
        return None
    rel = os.path.relpath(real, repo_root).replace("\\", "/")
    parts = rel.split("/")
    if any(p in ("tests", "test", "testing", ".git", ".venv", "venv") for p in parts[:-1]):
        return None
    if parts[-1] in ("check_issue.py", "verify_fix_check.py") or parts[-1].startswith("test_") or parts[-1].endswith("_test.py"):
        return None
    return rel

def _profiler(frame, event, arg):
    if event != "call":
        return
    rel = _is_repo_file(frame.f_code.co_filename)
    if not rel:
        return
    func = frame.f_code.co_name
    if func.startswith("<"):
        return
    entry = f"{rel}:{frame.f_lineno} {func}"
    if entry not in seen:
        seen.add(entry)
        called.append(entry)

exc_frames = []
rc = 0
sys.setprofile(_profiler)
try:
    runpy.run_path(script_path, run_name="__main__")
except SystemExit as e:
    if e.code not in (None, 0):
        rc = e.code if isinstance(e.code, int) else 1
except BaseException as e:
    rc = 1
    sys.setprofile(None)
    tb = traceback.extract_tb(e.__traceback__)
    for fr in tb:
        rel = _is_repo_file(fr.filename)
        if rel:
            line_txt = (fr.line or "").strip()
            exc_frames.append(f"{rel}:{fr.lineno} in {fr.name}" + (f": {line_txt[:120]}" if line_txt else ""))
    traceback.print_exc()
finally:
    sys.setprofile(None)
    try:
        with open(trace_out, "w", encoding="utf-8") as f:
            json.dump({"exception_frames": exc_frames[-10:], "called_functions": called[-20:]}, f)
    except Exception:
        pass
sys.exit(rc)
"""


def find_repo():
    if os.path.isdir("/workspace/.git"):
        return "/workspace"
    for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) + [os.environ.get("PWD", "")]:
        if p and os.path.isdir(os.path.join(p, ".git")):
            return p
    return "/workspace"


def run(cmd, cwd, env=None, timeout=90):
    try:
        r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr)
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"


def run_traced(check_path, cwd, env=None, timeout=90):
    trace_file = os.path.join(tempfile.gettempdir(), f"verify_trace_{os.getpid()}.json")
    try:
        rc, out = run([sys.executable, "-c", TRACE_HARNESS, check_path, cwd, trace_file], cwd, env=env, timeout=timeout)
        trace_data = {}
        if os.path.isfile(trace_file):
            try:
                trace_data = json.load(open(trace_file, encoding="utf-8"))
            except Exception:
                trace_data = {}
        return rc, out, trace_data
    finally:
        if os.path.exists(trace_file):
            try:
                os.remove(trace_file)
            except OSError:
                pass


def env_for(root, exclude=None):
    src = os.path.join(root, "src")
    head = [src, root] if os.path.isdir(src) else [root]
    drop = {os.path.realpath(exclude), os.path.realpath(os.path.join(exclude, "src"))} if exclude else set()
    tail = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p and os.path.realpath(p) not in drop]
    return {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.pathsep.join(head + tail)}


def take_check(repo, name):
    """Return (path of the check to run, note). A check in the repository is saved outside it and removed."""
    candidates = [name] if os.path.isabs(name) else [os.path.join(repo, name)]
    if os.path.isabs(name) and not os.path.exists(name):
        candidates.append(os.path.join(repo, os.path.basename(name)))
    for path in candidates:
        if os.path.isfile(path):
            shutil.copyfile(path, SAVED)
            note = ""
            if os.path.realpath(path).startswith(os.path.realpath(repo) + os.sep):
                rel = os.path.relpath(path, repo)
                tracked = run(GIT + ["-C", repo, "ls-files", "--error-unmatch", rel], repo, timeout=30)[0] == 0
                if not tracked:
                    os.remove(path)
                    note = f"{rel} was moved out of the repository so it is not part of your patch; write it again to change the check."
            return SAVED, note
    if os.path.isfile(SAVED):
        return SAVED, "Reused your previous check (no new check_issue.py found)."
    return None, ""


def next_verify_attempt(repo):
    state = {}
    if os.path.isfile(STATE_FILE):
        try:
            state = json.load(open(STATE_FILE, encoding="utf-8"))
        except Exception:
            state = {}
    key = os.path.realpath(repo)
    count = int(state.get(key, 0)) + 1
    state[key] = count
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f)
    except Exception:
        pass
    return count


def is_test_path(path):
    parts = path.split("/")
    return any(p in ("tests", "test", "testing") for p in parts[:-1]) or parts[-1].startswith("test_") or parts[-1].endswith("_test.py")


def is_test_file(path):
    base = os.path.basename(path).lower()
    return is_test_path(path) and (base.startswith("test") or base.endswith(("_test.py", "tests.py")))


def changed_symbols(repo, base):
    """(changed source files, function/class names touched by the edit)."""
    raw = run(GIT + ["-C", repo, "diff", "--name-only", base, "--", "*.py"], repo, timeout=30)[1].splitlines()
    files = [f.strip() for f in raw if f.strip() and not f.startswith("warning:")
             and os.path.isfile(os.path.join(repo, f.strip()))
             and not is_test_path(f.strip()) and not SCRATCH.match(f.strip())]
    names = set()
    for f in files:
        diff = run(GIT + ["-C", repo, "diff", "-U0", base, "--", f], repo, timeout=30)[1]
        for line in diff.splitlines():
            if line.startswith("@@"):
                m = re.search(r"@@.*@@\s*(?:async\s+)?(?:def|class)\s+(\w+)", line)
            elif line[:1] in "+-" and not line.startswith(("+++", "---")):
                m = re.match(r"[+-]\s*(?:async\s+)?(?:def|class)\s+(\w+)", line)
            else:
                m = None
            if m and not m.group(1).startswith("__"):
                names.add(m.group(1))
    return files, sorted(names)


def related_test_files(repo, files, names):
    """Up to MAX_TEST_FILES existing test files, ranked by how many changed names (or module stems) they mention."""
    terms = list(names) + [os.path.splitext(os.path.basename(f))[0] for f in files
                           if os.path.splitext(os.path.basename(f))[0] not in GENERIC]
    if not terms:
        return []
    score = {}
    for term in terms:
        out = run(GIT + ["-C", repo, "grep", "-l", "-w", "-F", term, "--", "*.py"], repo, timeout=30)[1]
        for path in out.splitlines():
            path = path.strip()
            if path and is_test_file(path):
                score[path] = score.get(path, 0) + 1
    ranked = sorted(score, key=lambda p: (-score[p], len(p)))[:MAX_TEST_FILES]
    if len(ranked) < MAX_TEST_FILES:
        comps = {c for f in files for c in os.path.splitext(f)[0].split("/")[1:]} - GENERIC
        prefixes = [c.lower()[:max(4, len(c) - 3)] for c in comps if len(c) >= 4]
        all_tests = [p.strip() for p in run(GIT + ["-C", repo, "ls-files", "--", "*.py"], repo, timeout=30)[1].splitlines() if p.strip()]
        by_name = sorted((p for p in all_tests if is_test_file(p)
                          and p not in ranked and any(x in p.lower() for x in prefixes)),
                         key=lambda p: (not any(x in os.path.basename(p).lower() for x in prefixes), len(p)))
        ranked += by_name[:MAX_TEST_FILES - len(ranked)]
    return ranked


def failing_tests(output):
    """Node ids that pytest reported as FAILED or ERROR in its short summary."""
    return {m.group(2).split(" - ")[0].strip() for m in re.finditer(r"^(FAILED|ERROR) (\S+)", output, re.M)}


def pytest_summary(output):
    m = re.findall(r"=+ (.*(?:passed|failed|error|no tests ran).*) =+", output)
    return m[-1] if m else output.strip().splitlines()[-1][:200] if output.strip() else ""


def regression_check(repo, orig, base, timeout):
    files, names = changed_symbols(repo, base)
    for f in files:
        rc, out = run([sys.executable, "-c", "import ast, sys; ast.parse(open(sys.argv[1], encoding='utf-8').read(), sys.argv[1])",
                       os.path.join(repo, f)], repo, timeout=30)
        if rc != 0:
            msg = (out.strip().splitlines() or ["syntax error"])[-1]
            return {"changed": names[:12], "syntax_error": f"{f}: {msg[:200]}"}, [f"{f} (does not parse)"]
    tests = related_test_files(repo, files, names)
    result = {"changed": names[:12], "tests_run": tests}
    if not tests:
        result["detail"] = "no existing tests mention the changed code"
        return result, []
    cmd = [sys.executable, "-m", "pytest", "-s", *tests, "-p", "no:anyio", "-o", "timeout=0",
           "-o", "python_classes=Test* *Test", "-q", "-rfE", "-p", "no:cacheprovider"]
    safe = {"PYTHONSAFEPATH": "1"}
    before_rc, before = run(cmd, orig, {**env_for(orig, exclude=repo), **safe}, timeout)
    after_rc, after = run(cmd, repo, {**env_for(repo), **safe}, timeout)
    if 3 in (before_rc, after_rc) or "INTERNALERROR" in before + after:
        safe["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        before_rc, before = run(cmd, orig, {**env_for(orig, exclude=repo), **safe}, timeout)
        after_rc, after = run(cmd, repo, {**env_for(repo), **safe}, timeout)
        result["plugins"] = "autoload disabled after a pytest internal error"
    ran = [any(int(n) > 0 for n in re.findall(r"(\d+) (?:passed|failed)", o)) for o in (before, after)]
    if before_rc not in (0, 1) or after_rc not in (0, 1) or not all(ran):
        result["verification_error"] = True
        result["detail"] = f"could not compare (pytest exit {before_rc} on original, {after_rc} with edit)"
        result["edited_summary"] = pytest_summary(after)
        return result, []
    new = sorted(failing_tests(after) - failing_tests(before))
    result["original_summary"] = pytest_summary(before)
    result["edited_summary"] = pytest_summary(after)
    if new:
        result["newly_failing"] = new[:10]
        first = new[0].split("::")[-1]
        idx = after.find(first)
        result["first_failure_tail"] = after[idx: idx + 900] if idx >= 0 else after[-900:]
    return result, new


def check_error(output):
    """Exception type if the check script itself is broken (syntax/name error raised in the check file)."""
    lines = output.strip().splitlines()
    if not lines:
        return None
    exc = lines[-1].split(":")[0].strip()
    frames = re.findall(r'File "([^"]+)", line \d+', output)
    if exc in CHECK_ERRORS and (not frames or frames[-1] == SAVED or frames[-1].endswith("verify_fix_check.py")):
        return exc
    return None


def traced_targets(trace_data):
    """Extract (files, symbols) from dynamic repo trace data to discover related tests."""
    files, names = [], []
    for entry in (trace_data.get("exception_frames") or []) + (trace_data.get("called_functions") or []):
        m = re.match(r"^([^:]+):\d+\s+(?:in\s+)?(\w+)", entry)
        if m:
            f, fn = m.group(1), m.group(2)
            if f not in files:
                files.append(f)
            if not fn.startswith("__") and fn not in names:
                names.append(fn)
    return files, names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", default="check_issue.py")
    ap.add_argument("--timeout", type=int, default=90)
    ap.add_argument("--regression-only", action="store_true")
    ap.add_argument("--trace", action="store_true", help="run check_issue.py with dynamic repository call/exception tracing")
    a = ap.parse_args()
    repo = find_repo()
    base = "_swegemma_baseline" if run(GIT + ["-C", repo, "rev-parse", "--verify", "-q", "_swegemma_baseline"], repo, timeout=30)[0] == 0 else "HEAD"
    check, note = (None, "") if a.regression_only else take_check(repo, a.check)
    if not check and not a.regression_only:
        print(json.dumps({"verdict": "ERROR", "detail": "check_issue.py not found: write it at the repository root first"}))
        return
    files, names = changed_symbols(repo, base)
    attempt = next_verify_attempt(repo)
    state_summary = {"edited_files": files, "changed_symbols": names[:12], "verify_attempt": attempt}

    if a.trace and not a.regression_only:
        rc, out, trace_data = run_traced(check, repo, env_for(repo), a.timeout)
        t_files, t_names = traced_targets(trace_data)
        rel_tests = related_test_files(repo, files or t_files, names or t_names)
        res = {
            "verdict": "TRACE",
            "exit": rc,
            "output_tail": out[-600:],
            "repo_trace": trace_data,
            "related_tests": rel_tests,
            "state_summary": state_summary,
        }
        if note:
            res["note"] = note
        print(json.dumps(res))
        return

    if not a.regression_only and not files:
        rc, out, trace_data = run_traced(check, repo, env_for(repo), a.timeout)
        t_files, t_names = traced_targets(trace_data)
        rel_tests = related_test_files(repo, t_files, t_names)
        res = {
            "verdict": "NO_CHANGES",
            "advice": "No tracked source files have been modified yet. Apply your fix to the repository source files under /workspace first, then rerun verify-fix.",
            "check_on_unmodified_repo": {"exit": rc, "output_tail": out[-600:]},
            "repo_trace": trace_data,
            "related_tests": rel_tests,
            "state_summary": state_summary,
        }
        if note:
            res["note"] = note
        print(json.dumps(res))
        return

    orig = os.path.join(tempfile.gettempdir(), f"orig_{os.getpid()}")
    rc, out = run(GIT + ["-C", repo, "worktree", "add", "--detach", "--force", orig, base], repo, timeout=60)
    if rc != 0:
        print(json.dumps({"verdict": "ERROR", "detail": "could not check out the original code", "git": out[-400:]}))
        return
    try:
        if a.regression_only:
            reg, new = regression_check(repo, orig, base, a.timeout)
            verdict = "UNVERIFIED_TESTS" if reg.get("verification_error") else "REGRESSION" if new else "NO_REGRESSION"
            print(json.dumps({"verdict": verdict, "regression": reg, "state_summary": state_summary}))
            return
        before_rc, before_out = run([sys.executable, check], orig, env_for(orig, exclude=repo), a.timeout)
        after_rc, after_out, after_trace = run_traced(check, repo, env_for(repo), a.timeout)
        reg, new = regression_check(repo, orig, base, a.timeout)
    finally:
        run(GIT + ["-C", repo, "worktree", "remove", "--force", orig], repo, timeout=60)
        run(GIT + ["-C", repo, "worktree", "prune"], repo, timeout=60)
        shutil.rmtree(orig, ignore_errors=True)
    broken = check_error(before_out) if before_rc != 0 else None
    if broken:
        verdict, advice = "BROKEN_CHECK", f"Your check itself fails with {broken} before reaching the code under test. Fix check_issue.py, then rerun."
    elif reg.get("syntax_error"):
        verdict, advice = "SYNTAX_ERROR", f"Your edit leaves a source file unparseable ({reg['syntax_error']}). Fix it, then rerun."
    elif before_rc != 0 and after_rc == 0 and new:
        verdict, advice = "REGRESSION", ("Your check passes, but existing tests that passed on the original code now fail. Fix the "
                                         "regression unless the issue explicitly asks to change that behavior, then rerun.")
    elif before_rc != 0 and after_rc == 0:
        if reg.get("verification_error"):
            verdict, advice = "UNVERIFIED_TESTS", "Your check passes, but existing tests could not be compared. Resolve the test execution error before claiming regression verification."
        else:
            verdict, advice = "PASS", "The check fails on the original code and passes with your edit, and nearby existing tests still pass. Submit."
    elif before_rc == 0:
        verdict, advice = "WEAK", "The check also passes on the original code, so it does not test the bug. Sharpen it."
    else:
        verdict, advice = "FAIL", "The check still fails with your edit. Inspect repo_trace and try a materially different repair."
    result = {"verdict": verdict, "advice": advice,
              "original_code": {"exit": before_rc, "output_tail": before_out[-600:]},
              "edited_code": {"exit": after_rc, "output_tail": after_out[-600:]},
              "state_summary": state_summary}
    if reg:
        result["existing_tests"] = reg
    if after_trace and verdict in ("FAIL", "WEAK"):
        result["repo_trace"] = after_trace
    if new and verdict in ("WEAK", "FAIL"):
        result["also"] = "Your edit also breaks existing tests that passed on the original code (existing_tests.newly_failing)."
    if verdict == "FAIL":
        last = [(o.strip().splitlines() or [""])[-1] for o in (before_out.replace(orig, repo), after_out)]
        if last[0] == last[1]:
            result["same_error"] = (f"Both versions fail with the same error: {last[0][:200]}. If it comes from the check "
                                    "itself (typo, import, wrong API use), fix check_issue.py; otherwise your edit did "
                                    "not change this behavior.")
    if note:
        result["note"] = note
    print(json.dumps(result))


if __name__ == "__main__":
    main()
