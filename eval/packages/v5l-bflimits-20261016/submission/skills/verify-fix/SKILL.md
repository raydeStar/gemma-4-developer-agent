---
name: verify-fix
description: One-call differential check and dynamic tracer. Runs your check script against the ORIGINAL code (in a temporary git worktree) and against your EDITED code, reports whether the check fails before and passes after, traces executed/failing repository functions, and runs existing tests that mention the changed code on both versions to catch regressions.
---

# verify-fix

Use right after your source edit (edit first; do not run the check yourself).

1. Make your source edit.
2. Write a small script `check_issue.py` at the repository root that exercises the exact behavior from the problem
   statement and exits non-zero (`assert`) when the behavior is wrong.
3. Call `run_skill_script` with `skill_name: verify-fix` and `file_path: scripts/diffcheck.py` (no args needed; on `FAIL` or `NO_CHANGES` the result includes the repository call trace automatically).

Verdicts:
- `PASS`: the check fails on the original code and passes with your edit, and nearby existing tests still pass. Submit.
- `REGRESSION`: the check passes, but existing tests that passed on the original now fail (`existing_tests.newly_failing`).
  Fix the regression unless the issue explicitly asks for that behavior change, then rerun.
- `NO_CHANGES`: no tracked source files were modified yet. Apply your source edit under `/workspace`, then rerun.
- `BROKEN_CHECK`: the check has a syntax or name error. Fix `check_issue.py`, then rerun.
- `SYNTAX_ERROR`: a source file you edited no longer parses. Fix it, then rerun.
- `WEAK`: the check passes on the original code too, so it does not test the bug. Sharpen the check, then rerun.
- `FAIL`: the check still fails with your edit (`repo_trace` shows the exact repo functions and exception frames).
  If `same_error` shows the error comes from the check itself, fix `check_issue.py`; otherwise switch to a materially
  different repair (root cause, not a special case). Then rerun.

Your edits are never modified; the original code is checked out separately and removed afterwards.
`check_issue.py` is moved out of the repository before it runs (so it is not part of your patch) and reused on
reruns; write it again to change the check.
