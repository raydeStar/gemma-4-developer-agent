"""CPU-only archive compilation: inspect the parcel without awakening its model."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import zipfile

os.environ.update(OTEL_SDK_DISABLED="true", LITELLM_LOCAL_MODEL_COST_MAP="true", CUDA_VISIBLE_DEVICES="")
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent


def main():
    from adk_submission import ModelRegistry, compile_submission
    from adk_submission.discovery import validate_directory
    from google.adk.models.lite_llm import LiteLlm
    from swegemma.config import build_submission_limits
    from swegemma.tools import create_tools

    plan = json.loads((OUT / "a-freeze.json").read_text())
    archive = ROOT / plan["archive"].replace("\\", "/")
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == plan["archive_sha256"]
    limits, generation = build_submission_limits()
    with tempfile.TemporaryDirectory(prefix="locate-guard-compile-") as directory:
        unpacked = Path(directory)
        with zipfile.ZipFile(archive) as z:
            assert {name: hashlib.sha256(z.read(name)).hexdigest() for name in z.namelist()} == plan["candidate_members"]
            z.extractall(unpacked)
        validate_directory(unpacked, limits=limits)
        registry = ModelRegistry()
        alias = "gemma-4-31b-it-qat-w4a16-ct"
        registry.register(alias, LiteLlm(model="openai/" + alias, api_base="http://127.0.0.1:1/v1", api_key="unused"))
        agent = compile_submission(unpacked, create_tools(SimpleNamespace()), registry,
                                   limits=limits, generation_constraints=generation)
        assert "28 tool calls, 8 minutes" in agent.instruction
        assert "Terms must be plain names or words only" in agent.instruction
        assert "do not send it again" in agent.instruction
        tool_names = [getattr(t, "name", type(t).__name__) for t in agent.tools]
        assert len(tool_names) == 10 and "SkillToolset" in tool_names
    result = {"archive_sha256": plan["archive_sha256"], "compiled": True, "tools": tool_names,
              "model_calls": 0, "network": "unshare -Urn", "gpu_visible": False}
    with (OUT / "a-compile.json").open("x") as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
