"""Export the exact OpenAI-format tool list the harness sends to vLLM for a bundle (CPU only, no inference).

Compiles the bundle with the official adk_submission loader, then converts every tool's FunctionDeclaration with
ADK's own `_function_declaration_to_tool_param` (google/adk/models/lite_llm.py), i.e. the `tools=[...]` that the
hosted vLLM chat template renders into the prompt. Skill toolsets (list/load/run skill tools) are included when the
bundle declares skills.

Run in the 0213 harness venv:
    python dev/lora/export_tool_schemas.py submissions/bf-tools36 [submissions/bf-verifyskill4 ...]
Writes eval/lora/tools_<bundle>.json.
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "true"


def declarations(agent):
    out = []
    for tool in agent.tools:
        if type(tool).__name__ == "SkillToolset":
            inner = asyncio.run(tool.get_tools(None))
            out += [t._get_declaration() for t in inner]
        else:
            decl = tool._get_declaration() if hasattr(tool, "_get_declaration") else None
            if decl is None:  # plain function tool
                from google.adk.tools.function_tool import FunctionTool
                decl = FunctionTool(tool)._get_declaration()
            out.append(decl)
    return [d for d in out if d is not None]


def main():
    from adk_submission import ModelRegistry, compile_submission
    from adk_submission.discovery import discover_declared_models
    from google.adk.models.lite_llm import LiteLlm
    from google.adk.models.lite_llm import _function_declaration_to_tool_param
    from swegemma.config import build_submission_limits
    from swegemma.tools import create_tools

    limits, generation = build_submission_limits()
    outdir = ROOT / "eval/lora"
    outdir.mkdir(parents=True, exist_ok=True)
    for bundle in sys.argv[1:]:
        registry = ModelRegistry()
        for alias in discover_declared_models(ROOT / bundle):
            registry.register(alias, LiteLlm(model="openai/" + alias,
                                            api_base="http://127.0.0.1:1/v1", api_key="unused-static-check"))
        agent = compile_submission(submission_dir=ROOT / bundle, tool_registry=create_tools(SimpleNamespace()),
                                   model_registry=registry, limits=limits, generation_constraints=generation)
        tools = [_function_declaration_to_tool_param(d) for d in declarations(agent)]
        path = outdir / f"tools_{Path(bundle).name}.json"
        path.write_text(json.dumps(tools, indent=1), encoding="utf-8")
        print(path.relative_to(ROOT), [t["function"]["name"] for t in tools])


if __name__ == "__main__":
    main()
