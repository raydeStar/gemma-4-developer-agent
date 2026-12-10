"""Synthetic CPU research: does a tool-free reviewer receive a separate context?"""
from __future__ import annotations

import asyncio
import hashlib
import importlib.metadata as metadata
import inspect
import json
import os
from pathlib import Path
import sys
import tempfile

os.environ.update(CUDA_VISIBLE_DEVICES="", HF_HUB_OFFLINE="1",
                  TRANSFORMERS_OFFLINE="1", OTEL_SDK_DISABLED="true",
                  LITELLM_LOCAL_MODEL_COST_MAP="true")


def block_network(event, args):
    if event == "socket.connect":
        raise RuntimeError("This research probe has no business calling the outside world.")


sys.addaudithook(block_network)

import yaml
from adk_submission import ModelRegistry, compile_submission
from google.adk.events import Event
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import agent_tool
from google.genai import types

OUT = Path(__file__).resolve().parent
ALIAS = "gemma-4-31b-it-qat-w4a16-ct"
ISSUE = "PRIVATE_ISSUE_SENTINEL_73"
RATIONALE = "PARENT_RATIONALE_SENTINEL_94"
PATCH = "def synthetic_increment(x): return x + 2"
CAPTURES = []
PAYLOAD = PATCH


class ScriptedOnly(BaseLlm):
    model: str = "cpu-scripted-no-inference"

    async def generate_content_async(self, llm_request, stream=False):
        body = llm_request.model_dump(mode="json", exclude_none=True)
        CAPTURES.append(body)
        system = str(body.get("config", {}).get("system_instruction", ""))
        if "CPU_PATCH_READER" in system:
            part = types.Part.from_text(text="SYNTHETIC_REVIEW_RESULT: adds two to the input.")
        elif any(p.function_response for c in llm_request.contents for p in c.parts or []):
            part = types.Part.from_text(text="CPU_PARENT_CONTINUED")
        else:
            part = types.Part.from_function_call(name="patch_reader", args={"request": PAYLOAD})
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


async def one_case(label, include_contents, leak_payload=False, leak_state=False):
    global PAYLOAD
    PAYLOAD = PATCH + ("\n" + ISSUE if leak_payload else "")
    CAPTURES.clear()
    reviewer = {
        "name": "patch_reader", "model": ALIAS,
        "instruction": "CPU_PATCH_READER. Describe the code provided in the request."
                       + (" {problem_description}" if leak_state else ""),
        "tools": [], "include_contents": include_contents,
        "disallow_transfer_to_parent": True, "disallow_transfer_to_peers": True,
        "generate_content_config": {"max_output_tokens": 384,
                                    "thinking_config": {"thinking_budget": 0}},
    }
    parent = {
        "name": "cpu_parent", "model": ALIAS,
        "instruction": "CPU_PARENT. Call the patch reader, then continue.",
        "tools": [{"agent_tool": {"config_path": "reader.yaml", "skip_summarization": False}}],
    }
    with tempfile.TemporaryDirectory(prefix="gemma-r16-cpu-") as td:
        folder = Path(td)
        for name, value in (("agent.yaml", parent), ("reader.yaml", reviewer)):
            (folder / name).write_text(yaml.safe_dump(value), encoding="utf-8")
        models = ModelRegistry()
        models.register(ALIAS, ScriptedOnly())
        root = compile_submission(folder, tool_registry={}, model_registry=models)
        compiled_reader = root.tools[0].agent
        assert not compiled_reader.tools and not compiled_reader.sub_agents
        assert compiled_reader.generate_content_config.max_output_tokens == 384
        sessions = InMemorySessionService()
        session = await sessions.create_session(app_name="r16_probe", user_id="cpu",
                                                state={"problem_description": ISSUE})
        await sessions.append_event(session, Event(invocation_id="previous", author="cpu_parent",
            content=types.Content(role="model", parts=[types.Part.from_text(text=RATIONALE)])))
        runner = Runner(app_name="r16_probe", agent=root, session_service=sessions)
        events = []
        async for event in runner.run_async(user_id="cpu", session_id=session.id,
                new_message=types.Content(role="user", parts=[types.Part.from_text(text=ISSUE)])):
            if event.content:
                events.append(event.content.model_dump(mode="json", exclude_none=True))
        await runner.close()
    assert len(CAPTURES) == 3, "Expected parent, reader, parent; no unbounded scout loop."
    child = CAPTURES[1]
    rendered = json.dumps(child)
    assert PATCH in rendered
    assert RATIONALE not in rendered
    assert (ISSUE in rendered) == (leak_payload or leak_state)
    assert not child.get("config", {}).get("tools")
    assert "SYNTHETIC_REVIEW_RESULT" in json.dumps(CAPTURES[2])
    assert "CPU_PARENT_CONTINUED" in json.dumps(events)
    return {"case": label, "include_contents": include_contents, "passed": True,
            "scripted_requests": len(CAPTURES), "reader_requests": 1,
            "reader_received_parent_history": False, "reader_received_issue": ISSUE in rendered,
            "reader_tools": 0, "max_output_tokens_configured": 384,
            "request": child, "compiled_config": reviewer}


async def main():
    rows = []
    for args in [("default_isolated", "default"), ("none_isolated", "none"),
                 ("payload_leak_negative_control", "none", True),
                 ("state_template_leak_negative_control", "none", False, True)]:
        rows.append(await one_case(*args))
    source = Path(inspect.getfile(agent_tool))
    report = {
        "scope": "CPU scripted protocol research; no model, GPU, Docker, or network service",
        "checks_passed": len(rows), "cases": rows, "inference_calls": 0,
        "packages": {p: metadata.version(p) for p in ["adk-submission", "google-adk", "swegemma"]},
        "agent_tool_source": str(source),
        "agent_tool_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "limits": ["No Gemma activation, diagnosis quality, token enforcement, or timing measured.",
                   "Parent can call again, omit evidence, or leak issue/rationale into request.",
                   "Configured cap is per reviewer request, not an enforced single-use budget.",
                   "State is copied into child; templates can expose it.",
                   "Pinned released runtime, not a hosted scorer execution."],
    }
    with (OUT / "context-probe.json").open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
    print("4/4 synthetic context checks passed; the door closes, but the caller can still pass notes under it.")


if __name__ == "__main__":
    asyncio.run(main())
