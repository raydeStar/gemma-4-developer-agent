#!/usr/bin/env python3
"""Compile E06 and prove it is byte-derived from B00 minus one tool line."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace


REMOVED = b"  - write_file\n"
EXPECTED_BASELINE = "2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765"
EXPECTED_CANDIDATE = "8ba3c8b908bb220685451ac71db5c995aa3a41833f8aa2605533c7e1660c1428"
EXPECTED_EVAL = "65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    baseline_dir = root / "submissions/e0-neutral"
    candidate_dir = root / "submissions/e06-no-write-file"
    baseline = (baseline_dir / "agent.yaml").read_bytes()
    candidate = (candidate_dir / "agent.yaml").read_bytes()
    baseline_eval = (baseline_dir / "eval_config.yaml").read_bytes()
    candidate_eval = (candidate_dir / "eval_config.yaml").read_bytes()

    assert digest(baseline) == EXPECTED_BASELINE
    assert baseline.count(REMOVED) == 1
    assert candidate == baseline.replace(REMOVED, b"", 1)
    assert digest(candidate) == EXPECTED_CANDIDATE
    assert candidate_eval == baseline_eval
    assert digest(candidate_eval) == EXPECTED_EVAL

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
    assert len(agent.tools) == 5
    assert "write_file" not in names
    print(
        json.dumps(
            {
                "qualified": True,
                "candidate_sha256": digest(candidate),
                "eval_sha256": digest(candidate_eval),
                "derivation": "B00 bytes minus exactly one write_file list entry",
                "compiled_agent_class": type(agent).__name__,
                "compiled_tool_count": len(agent.tools),
                "compiled_tool_names": names,
                "inference_performed": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

