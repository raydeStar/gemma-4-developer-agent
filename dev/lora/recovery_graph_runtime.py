"""Prepared runtime with the official three graph tools and bound graph state."""
import copy
import json
from pathlib import Path

from recovery_prepared_runtime import PreparedRuntime, isolated_function
from recovery_correction import capture_correction_boundary


def restore_observation_order(boundary):
    """Restore nested JSON order from the authoritative captured wire strings.

    Canonical capsule JSON sorts mapping keys. That is harmless for metadata,
    but reserializing those maps as tool-result text would change model tokens.
    """
    from recovery_correction import strict_json
    boundary = copy.deepcopy(boundary)
    messages = boundary["payload"]["messages"]
    wire = {}
    for message in messages:
        if message.get("role") != "tool":
            continue
        call_id = message.get("tool_call_id")
        if not isinstance(call_id, str) or call_id in wire or not isinstance(message.get("content"), str):
            raise ValueError("Unambiguous wire tool observations are required")
        wire[call_id] = strict_json(message["content"])
    seen = set()
    for content in boundary["record"]["request"]["contents"]:
        for part in content.get("parts") or []:
            response = part.get("function_response")
            if not response:
                continue
            call_id = response.get("id")
            if call_id not in wire or call_id in seen or response["response"] != wire[call_id]:
                raise ValueError("Saved ADK observation differs from captured wire content")
            response["response"] = copy.deepcopy(wire[call_id])
            seen.add(call_id)
    if seen != set(wire):
        raise ValueError("Saved conversation omits a captured tool observation")
    return boundary


class GraphPreparedRuntime(PreparedRuntime):
    def __init__(self, manager, *, expected_sources, graph_state):
        super().__init__(manager, expected_sources=expected_sources)
        self.graph_state = graph_state
        self.restore_binding = None

    def bind_runner(self, original, config, task):
        state = self.graph_state
        if (task.repo != state.repo or task.base_commit != state.base_commit
                or str(config.graph_dir) != state.graph_dir
                or str(config.embeddings_dir) != state.embeddings_dir):
            raise ValueError("Runtime graph metadata changed")
        if config.budget.tool_calls > 36:
            raise ValueError("Graph journal covers at most the frozen 36 tool calls")
        if self.manager.timeout_seconds != config.harness.command_timeout_seconds:
            raise ValueError("Prepared command timeout differs from the bundle")
        bound = super().bind_runner(original, config, task)
        parent_context = bound.__globals__["SwegemmaContext"]
        runtime = self
        class GraphContext(parent_context):
            def create_tools(self):
                if state.restored_manifest_sha256 is not None:
                    boundary = getattr(self, "recovery_boundary", None)
                    if not boundary:
                        raise ValueError("Restored graph state requires its captured boundary")
                    if runtime.restore_binding != {
                            "capsule_sha256": boundary["manifest_sha256"],
                            "graph_sha256": state.restored_manifest_sha256}:
                        raise ValueError("Graph state is not bound to this recovery capsule")
                tools = super().create_tools()
                tools.update(state.tools(self))
                self.recovery_graph_state = state
                return tools
        return isolated_function(bound, {"SwegemmaContext": GraphContext})


def capture_with_graph_state(ctx, client, destination, *, graph_destination, record, bindings, **limits):
    state = getattr(ctx, "recovery_graph_state", None)
    if state is None or "graph_state" in bindings:
        raise ValueError("Expected one newly bound graph state")
    if ctx.docker.timeout_seconds != ctx.harness.command_timeout_seconds:
        raise ValueError("Command timeout is not bound to the active context")
    graph_receipt = state.export(graph_destination)
    return capture_correction_boundary(ctx, client, destination, record=record,
        bindings={**bindings, "graph_state": graph_receipt,
                  "prepared_command_timeout_seconds": ctx.docker.timeout_seconds}, **limits)


def restored_graph_context(runtime, config, task, *, capsule, manifest_sha256, **kwargs):
    """Verify the graph/capsule binding before creating any corrective tool."""
    from recovery_correction import load_boundary, restored_context
    boundary = load_boundary(capsule, manifest_sha256=manifest_sha256)
    bindings = json.loads((Path(capsule) / "evidence-bindings.json").read_bytes())
    if bindings.get("graph_state", {}).get("manifest_sha256") != runtime.graph_state.restored_manifest_sha256:
        raise ValueError("Graph state is not bound to this recovery capsule")
    if runtime.restore_binding is not None or runtime.graph_state.restored_manifest_sha256 is None:
        raise ValueError("Graph restoration binding is single-use")
    timeout = bindings.get("prepared_command_timeout_seconds")
    if (type(timeout) is not int or not 1 <= timeout <= 300
            or timeout != boundary["record"]["continuation_settings"]["harness"]["command_timeout_seconds"]
            or timeout != config.harness.command_timeout_seconds):
        raise ValueError("Restored command timeout differs from its captured settings")
    # Container restoration performs setup probes before the episode resumes.
    # Copy the captured tool default before creating any corrective tool.
    runtime.manager.timeout_seconds = timeout
    runtime.restore_binding = {"capsule_sha256": manifest_sha256,
                               "graph_sha256": runtime.graph_state.restored_manifest_sha256}
    ctx, tools, budget = restored_context(runtime, config, task, capsule=capsule,
                                         manifest_sha256=manifest_sha256, **kwargs)
    ctx.recovery_boundary = restore_observation_order(ctx.recovery_boundary)
    return ctx, tools, budget


async def continue_with_graph_state(ctx, config, task, budget, correction, *, runtime, **kwargs):
    """Continue with fresh setup tracking and the same restored graph/cache."""
    from recovery_continuation import continue_agent
    if (getattr(ctx, "recovery_graph_state", None) is not runtime.graph_state
            or runtime.restore_binding != {
                "capsule_sha256": ctx.recovery_boundary["manifest_sha256"],
                "graph_sha256": runtime.graph_state.restored_manifest_sha256}
            or runtime.setup_steps != list(runtime.SETUP)):
        raise ValueError("Continuation graph state is not the restored corrective context")
    continued = GraphPreparedRuntime(runtime.manager, expected_sources=runtime.expected_sources,
                                     graph_state=runtime.graph_state)
    continued.restore_binding = dict(runtime.restore_binding)
    return await continue_agent(ctx, config, task, budget, correction, runtime=continued, **kwargs)
