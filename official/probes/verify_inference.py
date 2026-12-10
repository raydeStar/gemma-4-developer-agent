"""Check local serving dependencies without loading weights or serving requests."""

from datetime import datetime, timezone
import hashlib
from importlib import import_module
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import subprocess
import sys


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    output = root / "official/setup"
    output.mkdir(exist_ok=True)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["VLLM_NO_USAGE_STATS"] = "1"
    os.environ["OTEL_SDK_DISABLED"] = "true"
    packages = {name: version(name) for name in (
        "vllm", "transformers", "compressed-tensors", "torch", "torchvision",
        "torchaudio", "xgrammar", "starlette", "prometheus-fastapi-instrumentator",
    )}
    for name, expected in {
        "vllm": "0.19.1", "transformers": "5.13.1", "compressed-tensors": "0.15.0.1",
        "torch": "2.10.0", "xgrammar": "0.2.8",
    }.items():
        if packages[name] != expected:
            raise SystemExit(f"Unexpected {name} version: {packages[name]}")

    imported = []
    for module, class_name in (
        ("vllm.reasoning.gemma4_reasoning_parser", "Gemma4ReasoningParser"),
        ("vllm.tool_parsers.gemma4_tool_parser", "Gemma4ToolParser"),
    ):
        getattr(import_module(module), class_name)
        imported.append(f"{module}.{class_name}")
    import_module("xgrammar")
    imported.append("xgrammar")

    command = [str(Path(sys.executable).with_name("vllm")), "serve", "--help=all"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=90)
    log = output / "inference-cli-help.log"
    log.write_text(result.stdout + result.stderr, encoding="utf-8")
    result.check_returncode()
    flags = ["--cpu-offload-gb", "--tool-call-parser", "--reasoning-parser",
             "--max-model-len", "--limit-mm-per-prompt", "--max-num-seqs"]
    missing = [flag for flag in flags if flag not in result.stdout]
    if missing:
        raise SystemExit(f"Launch flags absent from installed CLI: {missing}")
    receipt = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "profile": "inference-local-compat-v1", "python": platform.python_version(),
        "packages": packages, "imported": imported, "cli_exit_code": result.returncode,
        "checked_cli_flags": flags,
        "cli_help_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
        "scope": "Imports and CLI help only. No model loaded, engine created, inference request sent, or GPU benchmark run.",
    }
    (output / "inference-validation.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    print("The serving instruments are present; the model is still asleep.")


if __name__ == "__main__":
    main()
