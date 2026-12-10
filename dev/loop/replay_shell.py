"""Debug helper for replay_regression.py: build one task container like the harness and run shell commands in it.

    python dev/loop/replay_shell.py <task> "<command>" ["<command>" ...]
"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay_regression as rr  # noqa: E402

from swegemma.harness.container_setup import extract_snapshot, setup_container_wheels, setup_container_workspace  # noqa: E402
from swegemma.sandbox.docker import ContainerConfig, ContainerManager  # noqa: E402

task, cmds = sys.argv[1], sys.argv[2:]
repo = rr.task_repos()[task]
mgr = ContainerManager(ContainerConfig(image=rr.IMAGE))
cid = mgr.start()
try:
    tasks_path = rr.TASK_FILES[0] if repo.startswith("fastapi") else rr.TASK_FILES[1]
    cfg = SimpleNamespace(wheels_dir=None, snapshots_dir=rr.SNAPSHOTS, tasks_path=tasks_path, submission_dir=None, sandbox="docker")
    setup_container_wheels(mgr, cid, cfg)
    extract_snapshot(mgr, cid, rr.SNAPSHOTS / f"{task}.tgz")
    setup_container_workspace(mgr, cid, repo=repo, config=cfg)
    for c in cmds:
        r = mgr.exec(cid, f"cd /workspace && {c}", timeout=300)
        print(f"$ {c}\n[exit {r.exit_code}]\n{(r.stdout + r.stderr)[-2500:]}\n")
finally:
    mgr.stop(cid)
