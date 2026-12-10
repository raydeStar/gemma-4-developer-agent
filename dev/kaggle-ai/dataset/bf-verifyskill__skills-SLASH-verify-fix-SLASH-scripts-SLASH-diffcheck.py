"""Differential check: run a check script against the original code and against the edited repository.

The original code comes from a temporary `git worktree` of the harness baseline (or HEAD), so the agent's working-tree
edits are never touched. The check script is written by the agent at the repository root (write_file only accepts
workspace paths); it is moved out of the repository before running so it never ends up in the patch, and the saved
copy is reused on reruns until the agent writes a new one.
Prints one JSON object with a verdict: PASS (fails before, passes after), WEAK (passes before), FAIL (fails after).
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

# The sandbox user may not own the repository; without this git refuses ("dubious ownership").
GIT = ["git", "-c", "safe.directory=*"]
SAVED = os.path.join(tempfile.gettempdir(), "verify_fix_check.py")


def find_repo():
    if os.path.isdir("/workspace/.git"):
        return "/workspace"
    # Subprocess sandboxes put the (translated) workspace on PYTHONPATH.
    # (The skill wrapper chdirs to a temp dir; PWD still names the sandbox working directory.)
    for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) + [os.environ.get("PWD", "")]:
        if p and os.path.isdir(os.path.join(p, ".git")):
            return p
    return "/workspace"


def run(cmd, cwd, env=None, timeout=90):
    try:
        r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr)[-1200:]
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", default="check_issue.py")
    ap.add_argument("--timeout", type=int, default=90)
    a = ap.parse_args()
    repo = find_repo()
    check, note = take_check(repo, a.check)
    if not check:
        print(json.dumps({"verdict": "ERROR", "detail": "check_issue.py not found: write it at the repository root first"}))
        return
    base = "_swegemma_baseline" if run(GIT + ["-C", repo, "rev-parse", "--verify", "-q", "_swegemma_baseline"], repo, timeout=30)[0] == 0 else "HEAD"
    orig = os.path.join(tempfile.gettempdir(), f"orig_{os.getpid()}")
    rc, out = run(GIT + ["-C", repo, "worktree", "add", "--detach", "--force", orig, base], repo, timeout=60)
    if rc != 0:
        print(json.dumps({"verdict": "ERROR", "detail": "could not check out the original code", "git": out[-400:]}))
        return
    try:
        env_before = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.pathsep.join([orig, os.environ.get("PYTHONPATH", "")])}
        before_rc, before_out = run([sys.executable, check], orig, env_before, a.timeout)
        env_after = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.pathsep.join([repo, os.environ.get("PYTHONPATH", "")])}
        after_rc, after_out = run([sys.executable, check], repo, env_after, a.timeout)
    finally:
        run(GIT + ["-C", repo, "worktree", "remove", "--force", orig], repo, timeout=60)
        run(GIT + ["-C", repo, "worktree", "prune"], repo, timeout=60)
        shutil.rmtree(orig, ignore_errors=True)
    if before_rc != 0 and after_rc == 0:
        verdict, advice = "PASS", "The check fails on the original code and passes with your edit. Submit."
    elif before_rc == 0:
        verdict, advice = "WEAK", "The check also passes on the original code, so it does not test the bug. Sharpen it."
    else:
        verdict, advice = "FAIL", "The check still fails with your edit. Try a materially different repair."
    result = {"verdict": verdict, "advice": advice,
              "original_code": {"exit": before_rc, "output_tail": before_out[-600:]},
              "edited_code": {"exit": after_rc, "output_tail": after_out[-600:]}}
    if verdict == "FAIL":
        # Error lines name files by path; the original copy lives elsewhere, so map it onto the repository path.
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
