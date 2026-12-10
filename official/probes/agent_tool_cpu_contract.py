#!/usr/bin/env python3
"""Deterministic CPU contract tests for Google ADK AgentTool under SWE-gemma."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, AsyncGenerator

from adk_eval_core.plugins import EventDisplayPlugin
from google.adk.agents import LlmAgent
from google.adk.agents.base_agent import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.agents.run_config import RunConfig
from google.adk.apps._configs import EventsCompactionConfig
from google.adk.events import Event, EventActions
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.plugins.plugin_manager import PluginManager
from google.adk.sessions.in_memory_session_service import InMemorySessionService
from google.adk.tools.agent_tool import AgentTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types
from pydantic import PrivateAttr

from swegemma.budget import EvaluationBudget
from swegemma.context import SwegemmaContext


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "runs/agent-tool-cpu-contract-r2-20260926.json"


class StaticParentAgent(BaseAgent):
    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        if False:
            yield Event(author=self.name)


class StateAgent(BaseAgent):
    _large_output: int = PrivateAttr(default=0)
    _raise_error: bool = PrivateAttr(default=False)

    def __init__(self, *, name: str, large_output: int = 0, raise_error: bool = False):
        super().__init__(name=name, description="deterministic child")
        self._large_output = large_output
        self._raise_error = raise_error

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        if self._raise_error:
            raise RuntimeError("synthetic-child-error")
        visible = ctx.session.state.get("visible")
        internal_present = "_adk_private" in ctx.session.state
        text = "X" * self._large_output if self._large_output else (
            f"visible={visible};internal_present={internal_present}"
        )
        yield Event(
            author=self.name,
            content=types.Content(role="model", parts=[types.Part.from_text(text=text)]),
            actions=EventActions(state_delta={"child_state": "propagated"}),
        )


class ScriptedLlm(BaseLlm):
    _tool_calls_before_final: int = PrivateAttr()
    _tool_name: str = PrivateAttr()
    _calls: int = PrivateAttr(default=0)

    def __init__(self, *, tool_calls_before_final: int, tool_name: str):
        super().__init__(model="scripted-local-no-network")
        self._tool_calls_before_final = tool_calls_before_final
        self._tool_name = tool_name
        self._calls = 0

    @property
    def calls(self) -> int:
        return self._calls

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self._calls += 1
        if self._calls <= self._tool_calls_before_final:
            part = types.Part.from_function_call(
                name=self._tool_name, args={"value": self._calls}
            )
        else:
            part = types.Part.from_text(text="scripted-finished")
        yield LlmResponse(
            content=types.Content(role="model", parts=[part]),
            partial=False,
            turn_complete=True,
        )


class RecordingPlugin(BasePlugin):
    def __init__(self, name: str):
        super().__init__(name=name)
        self.events: list[dict[str, Any]] = []
        self.close_count = 0

    async def on_event_callback(
        self, *, invocation_context: InvocationContext, event: Event
    ) -> Event | None:
        content = event.content
        parts = list(content.parts or []) if content else []
        self.events.append(
            {
                "author": event.author,
                "role": content.role if content else None,
                "text_chars": sum(len(part.text or "") for part in parts),
                "function_calls": sum(part.function_call is not None for part in parts),
                "function_responses": sum(part.function_response is not None for part in parts),
                "compaction": event.actions.compaction is not None,
            }
        )
        return None

    async def close(self) -> None:
        self.close_count += 1


async def make_context(
    *,
    scenario: str,
    turns: int = 20,
    tool_calls: int = 20,
    with_compaction: bool = False,
) -> tuple[ToolContext, SwegemmaContext, RecordingPlugin]:
    session_service = InMemorySessionService()
    session = await session_service.create_session(
        app_name="parent-app",
        user_id="cpu-test",
        state={"visible": "yes", "_adk_private": "must-not-copy"},
    )
    parent_agent = StaticParentAgent(name=f"parent_{scenario}")
    budget_context = SwegemmaContext(
        task_id=f"agent-tool-{scenario}",
        repo="synthetic/repo",
        budget=EvaluationBudget(time_minutes=1, tool_calls=tool_calls, turns=turns),
    )
    budget_context.start_agent_session()
    recorder = RecordingPlugin(name=f"recorder_{scenario}")
    display = EventDisplayPlugin(
        trace_callback=lambda event: budget_context.handle_adk_event(
            event, agent_name=parent_agent.name
        ),
        name=f"counter_{scenario}",
    )
    compaction = (
        EventsCompactionConfig(
            compaction_interval=2,
            overlap_size=1,
            token_threshold=10,
            event_retention_size=1,
        )
        if with_compaction
        else None
    )
    invocation = InvocationContext(
        session_service=session_service,
        invocation_id=f"invocation-{scenario}",
        agent=parent_agent,
        session=session,
        run_config=RunConfig(max_llm_calls=turns),
        events_compaction_config=compaction,
        plugin_manager=PluginManager([recorder, display]),
    )
    return ToolContext(invocation, event_actions=EventActions()), budget_context, recorder


async def normal_state_scenario() -> dict[str, Any]:
    tool_context, budget_context, recorder = await make_context(scenario="normal")
    tool = AgentTool(
        agent=StateAgent(name="normal_child"),
        skip_summarization=True,
    )
    result = await tool.run_async(args={"request": "inspect state"}, tool_context=tool_context)
    row = {
        "result": result,
        "parent_state": tool_context.state.to_dict(),
        "state_delta": dict(tool_context.actions.state_delta),
        "skip_summarization": tool_context.actions.skip_summarization,
        "counted_agent_events": budget_context.llm_calls_used,
        "plugin_close_count": recorder.close_count,
        "events": recorder.events,
    }
    assert result == "visible=yes;internal_present=False"
    assert row["state_delta"]["child_state"] == "propagated"
    assert row["skip_summarization"] is True
    assert recorder.close_count == 1
    return row


async def budget_overrun_scenario() -> dict[str, Any]:
    tool_context, budget_context, recorder = await make_context(
        scenario="budget", turns=3, tool_calls=10
    )
    tool_results: list[dict[str, Any]] = []

    def budgeted_probe(value: int) -> dict[str, Any]:
        error = budget_context.check_budget(count_tool_call=True)
        result = json.loads(error) if error else {"status": "ok", "value": value}
        tool_results.append(result)
        return result

    llm = ScriptedLlm(tool_calls_before_final=4, tool_name="budgeted_probe")
    child = LlmAgent(
        name="budget_child",
        description="scripted budget child",
        model=llm,
        instruction="Call budgeted_probe four times, then finish.",
        tools=[budgeted_probe],
    )
    result = await AgentTool(agent=child, skip_summarization=True).run_async(
        args={"request": "run scripted sequence"}, tool_context=tool_context
    )
    row = {
        "result": result,
        "scripted_llm_calls": llm.calls,
        "parent_turn_budget": budget_context.budget.turns,
        "parent_counted_llm_calls": budget_context.llm_calls_used,
        "parent_tool_budget": budget_context.budget.tool_calls,
        "parent_counted_tool_calls": budget_context.tool_calls_used,
        "tool_results": tool_results,
        "budget_errors": [item for item in tool_results if item.get("status") == "error"],
        "plugin_close_count": recorder.close_count,
        "events": recorder.events,
    }
    assert result == "scripted-finished"
    assert llm.calls == 5
    assert budget_context.llm_calls_used >= 5
    assert budget_context.llm_calls_used > int(budget_context.budget.turns or 0)
    assert len(row["budget_errors"]) == 2
    assert recorder.close_count == 1
    return row


async def tool_error_scenario() -> dict[str, Any]:
    tool_context, budget_context, recorder = await make_context(scenario="tool_error")

    def exploding_tool(value: int) -> dict[str, Any]:
        raise RuntimeError(f"synthetic-tool-error-{value}")

    llm = ScriptedLlm(tool_calls_before_final=1, tool_name="exploding_tool")
    child = LlmAgent(
        name="tool_error_child",
        description="scripted tool error child",
        model=llm,
        tools=[exploding_tool],
    )
    result = None
    error = None
    try:
        result = await AgentTool(agent=child, skip_summarization=True).run_async(
            args={"request": "trigger error"}, tool_context=tool_context
        )
    except Exception as exc:  # Evidence is the exact installed behavior.
        error = f"{type(exc).__name__}: {exc}"
    return {
        "result": result,
        "error": error,
        "scripted_llm_calls": llm.calls,
        "parent_counted_llm_calls": budget_context.llm_calls_used,
        "plugin_close_count": recorder.close_count,
        "events": recorder.events,
    }


async def child_exception_scenario() -> dict[str, Any]:
    tool_context, budget_context, recorder = await make_context(scenario="child_exception")
    error = None
    try:
        await AgentTool(
            agent=StateAgent(name="exception_child", raise_error=True),
            skip_summarization=True,
        ).run_async(args={"request": "raise"}, tool_context=tool_context)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    assert error is not None
    return {
        "error": error,
        "parent_counted_llm_calls": budget_context.llm_calls_used,
        "plugin_close_count": recorder.close_count,
        "events": recorder.events,
    }


async def large_output_scenario() -> dict[str, Any]:
    tool_context, budget_context, recorder = await make_context(
        scenario="large_output", with_compaction=True
    )
    result = await AgentTool(
        agent=StateAgent(name="large_child", large_output=200_000),
        skip_summarization=True,
    ).run_async(args={"request": "large"}, tool_context=tool_context)
    compaction_events = sum(item["compaction"] for item in recorder.events)
    row = {
        "returned_chars": len(result),
        "expected_chars": 200_000,
        "parent_compaction_config_present": True,
        "compaction_events": compaction_events,
        "parent_counted_llm_calls": budget_context.llm_calls_used,
        "plugin_close_count": recorder.close_count,
        "events": recorder.events,
    }
    assert len(result) == 200_000
    assert compaction_events == 0
    assert recorder.close_count == 1
    return row


async def run() -> dict[str, Any]:
    rows = {
        "normal_state": await normal_state_scenario(),
        "budget_overrun": await budget_overrun_scenario(),
        "tool_error": await tool_error_scenario(),
        "child_exception": await child_exception_scenario(),
        "large_output": await large_output_scenario(),
    }
    gates = {
        "state_and_normal_return_correct": (
            rows["normal_state"]["result"] == "visible=yes;internal_present=False"
            and rows["normal_state"]["state_delta"].get("child_state") == "propagated"
        ),
        "parent_turn_limit_stops_child": rows["budget_overrun"]["scripted_llm_calls"] <= 3,
        "budget_exhaustion_terminates_promptly": len(rows["budget_overrun"]["budget_errors"]) <= 1,
        "tool_error_path_closes_child": rows["tool_error"]["plugin_close_count"] == 1,
        "child_exception_path_closes_child": rows["child_exception"]["plugin_close_count"] == 1,
        "child_cleanup_does_not_close_parent_plugins": rows["normal_state"]["plugin_close_count"] == 0,
        "large_output_is_bounded_or_compacted": (
            rows["large_output"]["returned_chars"] < rows["large_output"]["expected_chars"]
            or rows["large_output"]["compaction_events"] > 0
        ),
    }
    return {
        "schema_version": 1,
        "instrumentation_revision": 2,
        "revision_reason": "Recording observer moved before short-circuiting display plugin and now returns None; scenario behavior and gates are unchanged.",
        "google_adk_version": "1.36.1",
        "adk_submission_version": "0.2.11",
        "network_used": False,
        "model_inference_used": False,
        "gpu_used": False,
        "rows": rows,
        "safety_gates": gates,
        "safe_enough_for_candidate": all(gates.values()),
    }


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"Refusing to overwrite {OUTPUT}")
    result = asyncio.run(run())
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
