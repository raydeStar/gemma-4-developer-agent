"""Compile toy declarative capabilities with actual v28 registries, never infer."""
import copy
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WHEELS = ROOT / "experiments/runtime-contract-2026-10-03/wheels-v28"
sys.path[:0] = [str(WHEELS / "adk_submission-0.2.12-py3-none-any.whl"),
                str(WHEELS / "swegemma-0.2.7-py3-none-any.whl")]
sys.dont_write_bytecode = True
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
os.environ["OTEL_SDK_DISABLED"] = "true"
blocked = []
original_connect = socket.socket.connect


def guard_connect(sock, address):
    if sock.family in (socket.AF_INET, socket.AF_INET6):
        blocked.append("network")
        raise RuntimeError("Compiler controls forbid network")
    return original_connect(sock, address)


class ForbiddenPopen(subprocess.Popen):
    def __init__(self, *args, **kwargs):
        blocked.append("subprocess")
        raise RuntimeError("Compiler controls forbid command execution")


socket.socket.connect = guard_connect
subprocess.Popen = ForbiddenPopen

import yaml
from adk_submission import ModelRegistry, compile_submission
from google.adk.models.base_llm import BaseLlm
from swegemma.config import build_submission_limits
from swegemma.context import SwegemmaContext

MODEL = "gemma-4-31b-it-qat-w4a16-ct"


class NeverInfer(BaseLlm):
    async def generate_content_async(self, *args, **kwargs):
        raise RuntimeError("The toy compiler model must never be called")
        yield  # BaseLlm requires an async generator; the butler locks its door.


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    registry = ModelRegistry()
    registry.register(MODEL, NeverInfer(model=MODEL))
    context = SwegemmaContext(task_id="synthetic_compiler", repo="synthetic/toy")
    limits, constraints = build_submission_limits()
    kwargs = {"tool_registry": context.create_tools(), "model_registry": registry,
              "limits": limits, "generation_constraints": constraints}
    original = yaml.safe_load((ROOT / "submissions/e0-neutral/agent.yaml").read_text())
    cases = []
    baseline = compile_submission(ROOT / "submissions/e0-neutral", **kwargs)
    cases.append({"id": "unchanged_b00", "status": "PASS", "compiled_class": type(baseline).__name__,
                  "model": baseline.model.model, "tools": [tool.__name__ for tool in baseline.tools]})
    assert cases[-1]["tools"] == ["run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch"]
    worker = copy.deepcopy(original)
    worker.update(name="synthetic_worker", instruction="Inspect the fictional toy input and return a short marker.")
    with tempfile.TemporaryDirectory(prefix="gemma-cpu-compiler-") as dirname:
        directory = Path(dirname)
        (directory / "worker.yaml").write_text(yaml.safe_dump(worker), encoding="utf-8")
        for agent_class in ["SequentialAgent", "LoopAgent", "ParallelAgent"]:
            config = {"agent_class": agent_class, "name": "synthetic_flow",
                      "sub_agents": [{"config_path": "worker.yaml"}]}
            if agent_class == "LoopAgent":
                config["max_iterations"] = 2
            path = directory / "agent.yaml"
            path.write_text(yaml.safe_dump(config), encoding="utf-8")
            try:
                compiled = compile_submission(directory, **kwargs)
                assert type(compiled).__name__ == agent_class
                assert len(compiled.sub_agents) == 1 and compiled.sub_agents[0].model.model == MODEL
                cases.append({"id": f"compile_{agent_class}", "status": "PASS", "config_sha256": fingerprint(path),
                              "compiled_class": type(compiled).__name__, "behavioral_contract": "NOT_TESTED"})
            except Exception as exc:
                cases.append({"id": f"compile_{agent_class}", "status": "ERROR", "exception": f"{type(exc).__name__}: {exc}"})
        for field, value, expected_fragment in [
            ("on_tool_error_callbacks", ["synthetic_recovery"], "Extra inputs are not permitted"),
            ("before_tool_callbacks", ["synthetic_unregistered"], "not found"),
        ]:
            config = copy.deepcopy(worker)
            config[field] = value
            path.write_text(yaml.safe_dump(config), encoding="utf-8")
            try:
                compile_submission(directory, **kwargs)
                cases.append({"id": f"reject_{field}", "status": "FAIL", "reason": "Unexpectedly admitted"})
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                cases.append({"id": f"reject_{field}", "status": "PASS" if expected_fragment.lower() in message.lower() else "ERROR",
                              "exception": message})
    assert not blocked
    result = {"created_at_utc": datetime.now(timezone.utc).isoformat(), "cases": cases, "blocked_operations": blocked,
              "source_sha256": fingerprint(Path(__file__)),
              "wheel_sha256": {path.name: fingerprint(path) for path in WHEELS.glob("*.whl")},
              "inference_calls": 0, "sandbox_calls": 0, "candidate_compiled": False,
              "boundary": "Actual v28 compiler and six organizer-provided tools; toy structural configs only. No structure behavior qualification."}
    with (HERE / "compiler-controls.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"cases": cases, "blocked_operations": blocked}, indent=2))


if __name__ == "__main__":
    main()
