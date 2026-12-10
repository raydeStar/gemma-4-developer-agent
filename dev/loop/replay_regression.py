"""Offline replay: would verify-fix v4's regression check have flagged stored agent patches? (no model, no hidden tests)

For each stored (run, task) patch with a known outcome, build the task container exactly like the harness does
(swegemma container_setup), apply the agent's patch, run `diffcheck.py --regression-only` (existing repo tests that
mention the changed code, original vs patched), and record the verdict next to the known resolved flag.
A useful check flags many unresolved patches (catches) and few resolved ones (false alarms).

Run in the 0213 harness venv inside WSL (needs Docker):
    python dev/loop/replay_regression.py --out eval/dev-loop/replay-regression-<stamp>.jsonl <run dir> [...]
Identical patches for the same task are replayed once; rerunning with the same --out resumes.
"""

import argparse
import concurrent.futures
import glob
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
IMAGE = "swebench-sandbox:compat-v1"
SNAPSHOTS = ROOT / "official/competition/snapshots"
DIFFCHECK = ROOT / "submissions/bf-verifyskill4/skills/verify-fix/scripts/diffcheck.py"
TASK_FILES = [ROOT / "official/local-compat-bundle/tasks.jsonl", ROOT / "official/competition/tasks.jsonl"]


def task_repos():
    repos = {}
    for f in TASK_FILES:
        for line in open(f, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                repos.setdefault(r["instance_id"], r["repo"])  # only the repo name is read
    return repos


def stored_patches(run_dirs):
    """{(task, patch sha): {"patch": path, "resolved": [bools], "runs": [names]}}"""
    items = {}
    for run_dir in run_dirs:
        for results in glob.glob(os.path.join(run_dir, "*", "task_results.jsonl")):
            group = os.path.dirname(results)
            for line in open(results, encoding="utf-8"):
                if not line.strip():
                    continue
                r = json.loads(line)
                patch = os.path.join(group, "patches", f"{r['instance_id']}.patch")
                if not os.path.exists(patch) or os.path.getsize(patch) == 0:
                    continue
                sha = hashlib.sha256(open(patch, "rb").read()).hexdigest()[:16]
                it = items.setdefault((r["instance_id"], sha), {"patch": patch, "resolved": [], "runs": []})
                it["resolved"].append(bool(r.get("resolved")))
                it["runs"].append(os.path.basename(run_dir.rstrip("/\\")))
    return items


def replay(task, repo, patch):
    from swegemma.harness.container_setup import (apply_patch_in_container, extract_snapshot,
                                                  setup_container_wheels, setup_container_workspace)
    from swegemma.sandbox.docker import ContainerConfig, ContainerManager

    mgr = ContainerManager(ContainerConfig(image=IMAGE))
    cid = mgr.start()
    t0 = time.time()
    try:
        # Same task file per group as dev/loop/run_local.py (it decides which sandbox setup.py applies).
        tasks_path = TASK_FILES[0] if repo.startswith("fastapi") else TASK_FILES[1]
        cfg = SimpleNamespace(wheels_dir=None, snapshots_dir=SNAPSHOTS, tasks_path=tasks_path, submission_dir=None,
                              sandbox="docker")
        setup_container_wheels(mgr, cid, cfg)
        extract_snapshot(mgr, cid, SNAPSHOTS / f"{task}.tgz")
        setup_container_workspace(mgr, cid, repo=repo, config=cfg)
        mgr.copy_to(cid, Path(patch), "/tmp/agent.patch")
        rc, _, err = apply_patch_in_container(mgr, cid, "/tmp/agent.patch")
        if rc != 0:
            return {"verdict": "PATCH_FAILED", "detail": err[-300:]}
        mgr.copy_to(cid, DIFFCHECK, "/tmp/diffcheck.py")
        res = mgr.exec(cid, "cd /workspace && python3 /tmp/diffcheck.py --regression-only --timeout 120", timeout=400)
        try:
            out = json.loads(res.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            out = {"verdict": "SCRIPT_ERROR", "detail": (res.stdout + res.stderr)[-400:]}
        out["seconds"] = round(time.time() - t0)
        return out
    finally:
        mgr.stop(cid)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("runs", nargs="+")
    a = ap.parse_args()
    repos = task_repos()
    items = stored_patches(a.runs)
    done = set()
    if os.path.exists(a.out):
        done = {(r["task"], r["sha"]) for r in map(json.loads, open(a.out, encoding="utf-8")) if r}
    todo = [(k, v) for k, v in sorted(items.items()) if k not in done and k[0] in repos]
    print(f"{len(items)} distinct patches, {len(done)} done, {len(todo)} to replay", flush=True)

    def one(entry):
        (task, sha), it = entry
        try:
            out = replay(task, repos[task], it["patch"])
        except Exception as e:  # infrastructure problem: record, never drop
            out = {"verdict": "INFRA_ERROR", "detail": repr(e)[:300]}
        return {"task": task, "sha": sha, "resolved": it["resolved"], "runs": it["runs"], **out}

    with open(a.out, "a", encoding="utf-8") as f, concurrent.futures.ThreadPoolExecutor(a.concurrency) as pool:
        for row in pool.map(one, todo):
            f.write(json.dumps(row) + "\n")
            f.flush()
            print(row["task"], row["verdict"], "resolved" if any(row["resolved"]) else "unresolved",
                  row.get("regression", {}).get("newly_failing", ""), flush=True)


if __name__ == "__main__":
    sys.exit(main())
