"""CPU-only check of the verify-fix skill bundle (no inference, no Docker, no tasks).

1. Compiles submissions/bf-verifyskill with the official adk_submission loader and lists its tools.
2. Runs the skill through ADK's run_skill_script wrapper and the harness's AdkSandboxCodeExecutor against a throwaway
   git repo, with a fake sandbox that behaves like swegemma's subprocess sandbox (cwd = workspace, PYTHONPATH =
   workspace, /tmp translated to a private tmp dir). Expects PASS / WEAK / FAIL across scenarios (check at the repo
   root, rerun with the saved check, explicit args, agent commit vs `_swegemma_baseline`) and confirms the agent's
   edit survives and the check never stays in the repository.

Run in the 0213 harness venv:  python dev/loop/check_verify_skill.py
"""

import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "submissions" / (sys.argv[1] if len(sys.argv) > 1 else "bf-verifyskill")
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "true"


class FakeSandbox:
    def __init__(self, ws, tmp):
        self.work_dir, self.ws, self.tmp = str(ws), ws, tmp

    def write_file(self, name, content):
        (self.ws / name).write_text(content)

    def run_command(self, cmd, timeout=60):
        cmd = re.sub(r"(?<![\w.-])/tmp(?![\w.-])", str(self.tmp), cmd)
        cmd = re.sub(r"(?<![\w.-])/workspace(?![\w.-])", str(self.ws), cmd)
        # VF_EXTRA_PATH: a folder with pytest (the harness venv has none; task sandboxes do).
        extra = os.environ.get("VF_EXTRA_PATH", "")
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in (str(self.ws), extra) if p), "TMPDIR": str(self.tmp),
               # python3 = this interpreter (as in a task sandbox), not the distro's python3
               "PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")}
        r = subprocess.run(["/bin/bash", "-c", cmd], cwd=self.ws, env=env, capture_output=True, text=True, timeout=timeout)
        return SimpleNamespace(stdout=r.stdout, stderr=r.stderr, exit_code=r.returncode, status="ok")


DOUBLE_SRC = "\n\ndef double(x):\n    return x * 2\n"
DOUBLE_TEST = "from pkg.mod import double\n\n\ndef test_double():\n    assert double(3) == 6\n"


def git(ws, *a):
    subprocess.run(["git", "-C", str(ws), *a], check=True, capture_output=True)


def main():
    from adk_submission import compile_submission
    from adk_eval_core.sandbox import AdkSandboxCodeExecutor
    from google.adk.tools.skill_toolset import _SkillScriptCodeExecutor
    from swegemma.config import build_submission_limits
    from swegemma.models.registry import setup_gemma_model_registry
    from swegemma.tools import create_tools

    limits, generation = build_submission_limits()
    registry = setup_gemma_model_registry(api_base="http://127.0.0.1:8000/v1", api_key="unused-static-check",
                                          served_model="gemma-4-31b-it-qat-w4a16-ct")
    base = tempfile.mkdtemp(prefix="vf_", dir=Path.home())  # not under /tmp: the fake sandbox rewrites /tmp
    ws, tmp = Path(base, "workspace"), Path(base, "tmp")
    ws.mkdir()
    tmp.mkdir()
    executor = AdkSandboxCodeExecutor(sandbox=FakeSandbox(ws, tmp), timeout_seconds=120)
    agent = compile_submission(submission_dir=BUNDLE, tool_registry=create_tools(SimpleNamespace()),
                               model_registry=registry, limits=limits, generation_constraints=generation,
                               code_executor=executor)
    toolsets = [t for t in agent.tools if type(t).__name__ == "SkillToolset"]
    names = [getattr(t, "name", type(t).__name__) for t in agent.tools]
    assert toolsets, names
    skill = toolsets[0]._get_skill("verify-fix")
    assert skill is not None and skill.resources.get_script("diffcheck.py") is not None
    print("compiled:", type(agent).__name__, names)

    (ws / "pkg").mkdir()
    (ws / "pkg/__init__.py").write_text("")
    (ws / "pkg/mod.py").write_text("def add(a, b):\n    return a - b\n" + DOUBLE_SRC)
    (ws / "tests").mkdir()
    (ws / "tests/test_mod.py").write_text(DOUBLE_TEST)
    git(ws, "init", "-q")
    git(ws, "-c", "user.email=x@y", "-c", "user.name=x", "add", "-A")
    git(ws, "-c", "user.email=x@y", "-c", "user.name=x", "commit", "-qm", "orig")
    runner = _SkillScriptCodeExecutor(executor, 120)
    fixed_src, broken_src = "def add(a, b):\n    return a + b\n" + DOUBLE_SRC, "def add(a, b):\n    return a - b\n" + DOUBLE_SRC
    v4 = "REGRESSION" in (BUNDLE / "skills/verify-fix/scripts/diffcheck.py").read_text()

    def call(args=None):
        out = asyncio.run(runner.execute_script_async(None, skill, "scripts/diffcheck.py", args))
        assert out.get("status") == "success", out
        return json.loads(out["stdout"])

    def verdict(check_src, fixed):
        (ws / "pkg/mod.py").write_text(fixed_src if fixed else broken_src)
        if check_src is not None:
            (ws / "check_issue.py").write_text(check_src)  # the agent's write_file target (repo root)
        return call()["verdict"]

    good = "from pkg.mod import add\nassert add(2, 3) == 5, add(2, 3)\n"
    weak = "from pkg.mod import add\nassert add(2, 0) == 2\n"
    results = {"fixed+good": verdict(good, True), "fixed+weak": verdict(weak, True), "unfixed+good": verdict(good, False),
               "rerun-reuses-saved": verdict(None, True)}
    check_removed = not (ws / "check_issue.py").exists()
    (ws / "pkg/mod.py").write_text(fixed_src)
    (ws / "check_issue.py").write_text(good)
    results["explicit-args"] = call({"check": "check_issue.py"})["verdict"]
    # Agent committed its fix: the baseline ref, not HEAD, is the original code.
    git(ws, "tag", "_swegemma_baseline", "HEAD")
    git(ws, "-c", "user.email=x@y", "-c", "user.name=x", "commit", "-qam", "agent commit")
    results["baseline-ref"] = verdict(good, True)
    # A check broken the same way on both versions gets the same_error hint.
    (ws / "check_issue.py").write_text("from pkg.mod import nope\n")
    broken = call()
    results["broken-check"] = broken["verdict"] + ("+same_error" if "same_error" in broken else "")
    git(ws, "reset", "-q", "--soft", "HEAD~1")
    expected_extra = {}
    if v4:
        # Over-fix: the edit fixes add but breaks double, which an existing test covers.
        (ws / "pkg/mod.py").write_text(fixed_src.replace("x * 2", "x * 3"))
        (ws / "check_issue.py").write_text(good)
        reg = call()
        if reg["verdict"] != "REGRESSION":
            print("over-fix output:", json.dumps(reg)[:1500])
        results["over-fix"] = reg["verdict"] + "|" + ",".join(reg.get("existing_tests", {}).get("newly_failing", []))
        (ws / "pkg/mod.py").write_text(fixed_src)
        (ws / "check_issue.py").write_text(good)
        results["fix-with-tests"] = call()["verdict"]
        (ws / "check_issue.py").write_text("from pkg.mod import add\nassert add(2, 3) == undefined_name\n")
        results["name-error-check"] = call()["verdict"]
        (ws / "pkg/mod.py").write_text("def add(a, b):\n    return a +\n" + DOUBLE_SRC)
        (ws / "check_issue.py").write_text(good)
        results["unparseable-edit"] = call()["verdict"]
        (ws / "pkg/mod.py").write_text(fixed_src)
        expected_extra = {"over-fix": "REGRESSION|tests/test_mod.py::test_double", "fix-with-tests": "PASS",
                          "name-error-check": "BROKEN_CHECK", "unparseable-edit": "SYNTAX_ERROR"}
    edit_kept = "a + b" in (ws / "pkg/mod.py").read_text()
    worktrees = subprocess.run(["git", "-C", str(ws), "worktree", "list"], capture_output=True, text=True).stdout.strip().splitlines()
    status = subprocess.run(["git", "-C", str(ws), "status", "--porcelain"], capture_output=True, text=True).stdout.split()
    print(json.dumps({"verdicts": results, "check_removed_from_repo": check_removed, "edit_kept": edit_kept,
                      "worktrees_left": len(worktrees) - 1, "git_status": status}))
    ok = (results == {"fixed+good": "PASS", "fixed+weak": "WEAK", "unfixed+good": "FAIL", "rerun-reuses-saved": "PASS",
                      "explicit-args": "PASS", "baseline-ref": "PASS",
                      "broken-check": "FAIL+same_error", **expected_extra}
          and check_removed and edit_kept and len(worktrees) == 1 and status == ["M", "pkg/mod.py"])
    print("OK" if ok else "MISMATCH")
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
