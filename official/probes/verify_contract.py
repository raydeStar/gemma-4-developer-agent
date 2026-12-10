"""Small offline probes against the unmodified official wheel sources.

No model, competition task, Docker container, or network is used here.
The butler checks the labels before trusting the bottles.
"""

from __future__ import annotations

import ast
import json
import sys
import types
from pathlib import Path

import networkx as nx
import numpy as np
from pydantic import ValidationError


def bind_source_package(name: str, path: Path) -> None:
    """Load a leaf source module without importing unrelated GPU/ADK services."""
    package = types.ModuleType(name)
    package.__path__ = [str(path)]
    sys.modules[name] = package


def main() -> None:
    official = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(official / "probe-deps"))
    bind_source_package("swegemma", official / "src/swegemma/swegemma")
    bind_source_package("adk_submission", official / "src/adk_submission/adk_submission")

    from adk_submission.schema import SandboxedAgentConfig, ThinkingConfig
    from adk_submission.discovery import validate_directory
    from adk_submission.yaml_loader import load_yaml
    from swegemma.graph import embedding_utils, graph_utils, retrieval_utils

    repo = "fixture/repo"
    graph = nx.MultiDiGraph()
    graph.add_node("pkg.target", text="def target(): pass")
    graph.add_node("pkg.analog", text="def analog(): pass")
    graph.add_node("pkg.caller", text="def caller(): target()")
    graph.add_edge("pkg.caller", "pkg.target", type="calls")
    embedding_utils._REPO_CACHES[repo] = {
        "pkg.target": np.array([1.0, 0.0], dtype=np.float32),
        "pkg.analog": np.array([0.9, 0.1], dtype=np.float32),
        "pkg.caller": np.array([0.0, 1.0], dtype=np.float32),
    }
    exact = retrieval_utils.get_similar_nodes(
        "pkg.target", repo_name=repo, graph=graph, k=2, use_memoization=False
    )
    prose = retrieval_utils.get_similar_nodes(
        "fix the HTTP timeout when input is empty",
        repo_name=repo,
        graph=graph,
        k=2,
        use_memoization=False,
    )
    assert exact, "Known node should have neighbors in embedding space"
    assert prose == [], "Prose has no query encoder in the released source"
    assert graph_utils.get_neighbor("target", graph=graph, edge_type="calls") == ["pkg.caller"]
    assert graph_utils.get_neighbor("target", graph=graph, edge_type="CALLS") == []
    subgraph = graph_utils.get_induced_subgraph(graph, ["target"])
    assert list(subgraph.nodes()) == ["pkg.target"]
    assert subgraph.number_of_edges() == 0

    zero_rejected = False
    try:
        ThinkingConfig(thinking_budget=0)
    except ValidationError:
        zero_rejected = True
    assert zero_rejected

    # Execute the original pure bridge function with a model-shaped fixture.
    bridge_path = official / "src/adk_submission/adk_submission/resolvers/generation.py"
    bridge_tree = ast.parse(bridge_path.read_text(encoding="utf-8"))
    bridge_function = next(
        node for node in bridge_tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "apply_thinking_config_to_model"
    )
    isolated = ast.Module(
        body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), bridge_function],
        type_ignores=[],
    )
    namespace = {}
    exec(compile(ast.fix_missing_locations(isolated), str(bridge_path), "exec"), namespace)
    bridge = namespace["apply_thinking_config_to_model"]
    model = types.SimpleNamespace(_additional_args={})
    numeric_only = bridge(model, {"thinking_config": {"thinking_budget": 4096}})
    disabled = bridge(model, {"thinking_config": {"include_thoughts": False}})
    enabled = bridge(model, {"thinking_config": {"include_thoughts": True}})
    assert numeric_only._additional_args == {}
    assert disabled._additional_args["extra_body"]["chat_template_kwargs"]["enable_thinking"] is False
    assert enabled._additional_args["extra_body"]["chat_template_kwargs"]["enable_thinking"] is True
    assert model._additional_args == {}

    baseline = {
        "agent_class": "LlmAgent",
        "name": "baseline",
        "model": "gemma-4-31b-it-qat-w4a16-ct",
        "instruction": "Resolve the supplied repository issue. Make the necessary code changes, then call submit_patch.",
        "tools": ["run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch"],
        "generate_content_config": {
            "temperature": 0.2,
            "top_p": 0.95,
            "top_k": 64,
            "max_output_tokens": 16384,
            "thinking_config": {"include_thoughts": True},
        },
    }
    SandboxedAgentConfig.model_validate(baseline)
    sample = official / "competition/sample_submission"
    validate_directory(sample)
    sample_agents = []
    for path in (sample / "agent.yaml", sample / "sub_agents/code_analyzer.yaml"):
        parsed = load_yaml(path, root_dir=sample)
        checked = SandboxedAgentConfig.model_validate(parsed)
        sample_agents.append(parsed["name"])
    sample_budget = load_yaml(sample / "eval_config.yaml", root_dir=sample)
    assert set(sample_budget) == {"evaluation"}
    assert set(sample_budget["evaluation"]) == {
        "timeout_seconds", "max_tool_calls", "max_time_minutes", "max_turns"
    }
    print(json.dumps({
        "scope": "synthetic contract and official sample schema probes only; no compilation, task or model evaluation",
        "known_node_similarity_count": len(exact),
        "natural_language_similarity_count": len(prose),
        "edge_type_is_case_sensitive": True,
        "induced_subgraph_does_not_expand": True,
        "zero_thinking_budget_rejected": zero_rejected,
        "numeric_thinking_budget_not_forwarded_by_bridge": True,
        "include_thoughts_false_disables_thinking_in_bridge": True,
        "include_thoughts_true_enables_thinking_in_bridge": True,
        "baseline_schema_valid": True,
        "official_sample_include_and_schema_valid": sample_agents,
        "official_sample_budget_has_evaluation_root": True,
        "quip": "Labels checked; no mythical semantic encoder discovered.",
    }, indent=2))


if __name__ == "__main__":
    main()
