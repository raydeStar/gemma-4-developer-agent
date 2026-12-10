"""Compile the neutral baseline using installed packages, without running it."""

from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from types import SimpleNamespace


def main():
    root = Path(__file__).resolve().parents[2]
    os.environ["OTEL_SDK_DISABLED"] = "true"
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "true"
    from adk_submission import compile_submission
    from swegemma.config import build_submission_limits
    from swegemma.models.registry import setup_gemma_model_registry
    from swegemma.tools import create_tools

    submission = root / "submissions/e0-neutral"
    limits, generation = build_submission_limits()
    registry = setup_gemma_model_registry(
        api_base="http://127.0.0.1:8000/v1", api_key="local-unused",
        served_model="gemma-4-31b-it-qat-w4a16-ct",
    )
    agent = compile_submission(
        submission_dir=submission, tool_registry=create_tools(SimpleNamespace()),
        model_registry=registry, limits=limits, generation_constraints=generation,
    )
    packages = {name: version(name) for name in (
        "swegemma", "adk-submission", "adk-eval-core", "google-adk", "google-genai",
        "litellm", "transformers", "torch", "torchvision", "starlette", "docker",
    )}
    assert packages["swegemma"] == "0.2.7"
    assert packages["google-adk"] == "1.36.1"
    assert packages["transformers"] == "5.13.1"
    assert agent.name == "baseline" and len(agent.tools) == 6
    receipt = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(), "packages": packages,
        "agent_name": agent.name, "agent_class": type(agent).__name__, "tool_count": len(agent.tools),
        "submission_hashes": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in submission.glob("*.yaml")},
        "docker_socket_present": Path("/var/run/docker.sock").is_socket(),
        "scope": "Installed-package import and real agent compilation only; dummy-bound tools not called; no model request, task execution, or submission.",
    }
    output = root / "official/setup/harness-validation.json"
    output.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    print("The agent assembles correctly. It has not been sent into battle.")


if __name__ == "__main__":
    main()
