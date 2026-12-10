#!/usr/bin/env python3
"""Verify that /tmp scratch stays outside a fresh sandbox Git worktree."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess


IMAGE_ID = "sha256:b0d4e08e372757ee1d90749392d5baceea373dcb1282a90c3da9d05451a3ed8d"
REPO = Path("/workspace/e09-scratch-probe")
SOURCE = REPO / "tracked.py"
SCRATCH = Path("/tmp/e09-diagnostic.py")


def run(*args: str) -> str:
    result = subprocess.run(args, check=True, capture_output=True, text=True)
    return result.stdout


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if REPO.exists() or SCRATCH.exists():
        raise RuntimeError("Probe paths unexpectedly pre-exist in fresh container")
    REPO.mkdir(parents=True)
    run("git", "init", "-q", str(REPO))
    run("git", "-C", str(REPO), "config", "user.name", "E09 Probe")
    run("git", "-C", str(REPO), "config", "user.email", "e09@example.invalid")
    SOURCE.write_text("VALUE = 1\n", encoding="utf-8")
    run("git", "-C", str(REPO), "add", "tracked.py")
    run("git", "-C", str(REPO), "commit", "-q", "-m", "baseline")

    SCRATCH.write_text("print('diagnostic only')\n", encoding="utf-8")
    status_after_scratch = run("git", "-C", str(REPO), "status", "--porcelain")
    diff_after_scratch = run("git", "-C", str(REPO), "diff", "--binary", "HEAD")
    SOURCE.write_text("VALUE = 2\n", encoding="utf-8")
    status_after_source = run("git", "-C", str(REPO), "status", "--porcelain")
    diff_after_source = run("git", "-C", str(REPO), "diff", "--binary", "HEAD")

    result = {
        "schema_version": 1,
        "image_id": IMAGE_ID,
        "scratch_path": str(SCRATCH),
        "scratch_writable": SCRATCH.is_file(),
        "scratch_sha256": digest(SCRATCH),
        "status_after_scratch": status_after_scratch,
        "diff_after_scratch": diff_after_scratch,
        "status_after_source": status_after_source,
        "diff_after_source": diff_after_source,
        "scratch_absent_from_clean_status_and_diff": (
            status_after_scratch == "" and diff_after_scratch == ""
        ),
        "source_edit_captured": "tracked.py" in status_after_source and "tracked.py" in diff_after_source,
        "scratch_absent_from_source_patch": str(SCRATCH) not in diff_after_source
        and "e09-diagnostic.py" not in diff_after_source,
    }
    result["qualified"] = all(
        result[key]
        for key in (
            "scratch_writable",
            "scratch_absent_from_clean_status_and_diff",
            "source_edit_captured",
            "scratch_absent_from_source_patch",
        )
    )
    print(json.dumps(result, indent=2))
    if not result["qualified"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
