#!/usr/bin/env python3
"""Compile the frozen E08 declarative candidate without inference."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import yaml


ROOT = Path(__file__).resolve().parents[2]
BASELINE_HASH = "2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765"
CANDIDATE_HASH = "14ce964d839d1a926c48c505ad8ceff39cbba170ec655bd1dad1712e69bd656c"
EVAL_HASH = "65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c"
EXPECTED_TOOLS = [
    "run_command",
    "read_file",
    "edit_file",
    "write_file",
    "get_status",
    "submit_patch",
    "get_code_neighbors",
    "search_similar_code",
    "get_code_subgraph",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    baseline_dir = ROOT / "submissions/e0-neutral"
    candidate_dir = ROOT / "submissions/e08-lexical-symbol-graph"
    baseline_path = baseline_dir / "agent.yaml"
    candidate_path = candidate_dir / "agent.yaml"
    baseline_eval = baseline_dir / "eval_config.yaml"
    candidate_eval = candidate_dir / "eval_config.yaml"

    assert sha(baseline_path) == BASELINE_HASH
    assert sha(candidate_path) == CANDIDATE_HASH
    assert sha(baseline_eval) == sha(candidate_eval) == EVAL_HASH

    baseline = yaml.safe_load(baseline_path.read_text(encoding="utf-8"))
    candidate = yaml.safe_load(candidate_path.read_text(encoding="utf-8"))
    for key in ("agent_class", "name", "model", "generate_content_config"):
        assert candidate[key] == baseline[key], key
    assert baseline["tools"] == EXPECTED_TOOLS[:6]
    assert candidate["tools"] == EXPECTED_TOOLS
    assert candidate["instruction"] != baseline["instruction"]
    assert "ordinary repository text" in candidate["instruction"]
    assert "Only then use get_code_neighbors" in candidate["instruction"]
    assert "Do not pass free-form issue prose" in candidate["instruction"]

    os.environ["OTEL_SDK_DISABLED"] = "true"
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "true"
    from adk_submission import compile_submission
    from swegemma.config import build_submission_limits
    from swegemma.models.registry import setup_gemma_model_registry
    from swegemma.tools import create_tools

    limits, generation = build_submission_limits()
    registry = setup_gemma_model_registry(
        api_base="http://127.0.0.1:8000/v1",
        api_key="unused-static-check",
        served_model="gemma-4-31b-it-qat-w4a16-ct",
    )
    agent = compile_submission(
        submission_dir=candidate_dir,
        tool_registry=create_tools(SimpleNamespace()),
        model_registry=registry,
        limits=limits,
        generation_constraints=generation,
    )
    names = [
        getattr(tool, "name", getattr(tool, "__name__", type(tool).__name__))
        for tool in agent.tools
    ]
    assert agent.name == "baseline"
    assert names == EXPECTED_TOOLS
    print(
        json.dumps(
            {
                "qualified": True,
                "candidate_sha256": sha(candidate_path),
                "eval_sha256": sha(candidate_eval),
                "compiled_agent_class": type(agent).__name__,
                "compiled_tool_count": len(agent.tools),
                "compiled_tool_names": names,
                "same_model_sampling_and_limits_as_b00": True,
                "inference_performed": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
