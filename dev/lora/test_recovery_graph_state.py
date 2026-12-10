"""Synthetic graph assets, installed algorithms and compilation; no task data."""
import os
os.environ.update(OTEL_SDK_DISABLED="true", LITELLM_LOCAL_MODEL_COST_MAP="true",
                  CUDA_VISIBLE_DEVICES="")
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import networkx as nx
import numpy as np
from swegemma.tools import graph as official_tools
from swegemma.graph import embedding_utils, graph_utils, retrieval_utils

from recovery_graph_state import GraphState, NAMES, encode, sha, frozen, source_identities, candidates
from recovery_prepared_runtime import RuntimeStateLost


def assets(directory, repo, commit):
    graphs, embeddings = directory / "graphs", directory / "embeddings"
    graphs.mkdir(exist_ok=True)
    embeddings.mkdir(exist_ok=True)
    graph = nx.MultiDiGraph()
    graph.add_node("pkg.alpha", text="def alpha(): return beta()")
    graph.add_node("pkg.beta", text="def beta(): return 2")
    graph.add_node("pkg.gamma", text="def gamma(): return 3")
    graph.add_edge("pkg.alpha", "pkg.beta", type="calls")
    graph.add_edge("pkg.gamma", "pkg.alpha", type="calls")
    graph_path = graphs / (repo.split("/")[-1] + "_" + commit + ".json")
    graph_path.write_text(json.dumps(nx.node_link_data(graph, edges="edges")))
    embedding_path = embeddings / (repo.split("/")[-1] + "_" + commit + ".npz")
    np.savez(embedding_path, **{"pkg.alpha": np.array([1, 0], dtype=np.float32),
        "pkg.beta": np.array([0.9, 0.1], dtype=np.float32),
        "pkg.gamma": np.array([0, 1], dtype=np.float32)})
    return str(graphs), str(embeddings), graph_path, embedding_path


def context_for(state, max_chars=5000):
    ctx = SimpleNamespace(repo=state.repo, task=SimpleNamespace(base_commit=state.base_commit),
        graph_dir=state.graph_dir, embeddings_dir=state.embeddings_dir,
        harness=SimpleNamespace(max_stdout_chars=max_chars), tool_calls_used=0,
        budget=SimpleNamespace(tool_calls=36))
    def check_budget(**kwargs):
        if ctx.tool_calls_used >= 36:
            return json.dumps({"status": "error", "error_type": "BudgetExceeded"})
        ctx.tool_calls_used += 1
    ctx.check_budget = check_budget
    return ctx


class GraphStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.repo, self.commit = "fixture/repair", "a" * 40
        self.graphs, self.embeddings, self.graph_path, self.embedding_path = assets(
            self.directory, self.repo, self.commit)
        self.sources = source_identities()
        self.state = self.new_state()

    def new_state(self, **changes):
        values = dict(repo=self.repo, base_commit=self.commit, graph_dir=self.graphs,
                      embeddings_dir=self.embeddings, expected_sources=self.sources)
        return GraphState(**{**values, **changes})

    def queries(self, state):
        ctx = context_for(state)
        tools = state.tools(ctx)
        answers = [tools["get_code_neighbors"]("pkg.alpha"),
                   tools["search_similar_code"]("pkg.alpha", k=2),
                   tools["get_code_subgraph"](["pkg.alpha", "pkg.beta"]),
                   tools["search_similar_code"]("pkg.alpha", k=2)]
        self.assertEqual(ctx.tool_calls_used, 4)
        self.assertEqual(answers[0]["count"], 2)
        self.assertEqual(answers[1]["results"][0]["node_name"], "pkg.beta")
        self.assertEqual(answers[2]["edge_count"], 1)
        return answers

    def export_restore(self):
        receipt = self.state.export(self.directory / "saved")
        restored = GraphState.restore(self.directory / "saved",
                                      expected_manifest_sha256=receipt["manifest_sha256"])
        return receipt, restored

    def test_official_graph_outputs_and_cache_restore_match(self):
        original_ctx = context_for(self.state)
        official = {name: getattr(official_tools, "make_" + name)(original_ctx) for name in NAMES}
        expected = [official["get_code_neighbors"]("pkg.alpha"),
                    official["search_similar_code"]("pkg.alpha", k=2),
                    official["get_code_subgraph"](["pkg.alpha", "pkg.beta"]),
                    official["search_similar_code"]("pkg.alpha", k=2)]
        originals = encode(frozen([embedding_utils._CACHE, embedding_utils._REPO_CACHES,
                                  graph_utils._GRAPH_CACHE, retrieval_utils._SIMILARITY_CACHE]))
        self.assertEqual(self.queries(self.state), expected)
        before = self.state.cache_sha256()
        receipt, restored = self.export_restore()
        self.assertEqual(restored.cache_sha256(), before)
        self.assertEqual(receipt["graph_calls"], 4)
        self.assertEqual(self.queries(restored), expected)
        self.assertEqual(encode(frozen([embedding_utils._CACHE, embedding_utils._REPO_CACHES,
                                      graph_utils._GRAPH_CACHE, retrieval_utils._SIMILARITY_CACHE])), originals)

    def test_restoration_uses_saved_assets_when_original_files_are_gone(self):
        expected = self.queries(self.state)
        receipt = self.state.export(self.directory / "saved")
        self.graph_path.unlink()
        self.embedding_path.unlink()
        restored = GraphState.restore(self.directory / "saved", expected_manifest_sha256=receipt["manifest_sha256"])
        self.assertEqual(self.queries(restored), expected)
        self.assertFalse(self.graph_path.exists())
        self.assertFalse(self.embedding_path.exists())

    def test_absence_is_preserved_and_does_not_become_an_empty_success(self):
        self.graph_path.unlink()
        state = self.new_state()
        ctx = context_for(state)
        observation = state.tools(ctx)["get_code_neighbors"]("pkg.alpha")
        self.assertEqual(observation["status"], "error")
        receipt = state.export(self.directory / "missing")
        restored = GraphState.restore(self.directory / "missing", expected_manifest_sha256=receipt["manifest_sha256"])
        self.assertEqual(restored.tools(context_for(restored))["get_code_neighbors"]("pkg.alpha"), observation)

    def test_all_lookup_candidates_and_precedence_are_bound(self):
        fallback = Path(self.graphs) / "fixture_repair.json"
        fallback.write_text('{"nodes": [], "edges": [], "directed": true, "multigraph": true}')
        state = self.new_state()
        self.assertEqual(len(state.paths), 12)
        self.assertIn(str(fallback), state.assets)
        self.assertEqual(sum(v is not None for v in state.assets.values()), 3)
        self.assertEqual(state.embedding.resolve_local_file_path(
            self.graphs, self.repo, ".json", self.commit), str(self.graph_path))
        self.assertEqual(state.tools(context_for(state))["get_code_neighbors"]("pkg.alpha")["count"], 2)

    def test_new_higher_priority_file_or_modified_source_stops_capture(self):
        fallback = Path(self.graphs) / "fixture_repair.json"
        self.graph_path.rename(fallback)
        state = self.new_state()
        self.graph_path.write_bytes(fallback.read_bytes())
        with self.assertRaisesRegex(RuntimeStateLost, "changed during"):
            state.export(self.directory / "drift")
        self.assertFalse((self.directory / "drift/manifest.json").exists())
        self.assertTrue(state.sealed)

    def test_changed_saved_asset_rejected(self):
        receipt = self.state.export(self.directory / "saved")
        path = next((self.directory / "saved").glob("asset-*.bin"))
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "asset identity"):
            GraphState.restore(self.directory / "saved", expected_manifest_sha256=receipt["manifest_sha256"])

    def test_changed_replay_observation_or_cache_is_rejected(self):
        self.queries(self.state)
        self.state.export(self.directory / "saved")
        path = self.directory / "saved/manifest.json"
        original = json.loads(path.read_bytes())
        for kind in ("observation", "cache"):
            changed = copy.deepcopy(original)
            if kind == "observation":
                changed["journal"][0]["output_sha256"] = "0" * 64
            else:
                changed["cache_sha256"] = "0" * 64
            body = encode(changed)
            path.write_bytes(body)
            with self.subTest(kind=kind), self.assertRaises(RuntimeStateLost):
                GraphState.restore(path.parent, expected_manifest_sha256=sha(body))

    def test_undeclared_read_and_context_change_stop_before_graph_access(self):
        with self.assertRaises(RuntimeStateLost):
            self.state.embedding.os.path.exists("/unbound/asset.json")
        ctx = context_for(self.state)
        tools = self.state.tools(ctx)
        ctx.repo = "different/repo"
        with self.assertRaisesRegex(ValueError, "context differs"):
            tools["get_code_neighbors"]("pkg.alpha")
        self.assertEqual(self.state.journal, [])

    def test_symlinks_and_byte_overflow_are_rejected(self):
        self.graph_path.unlink()
        self.graph_path.symlink_to(self.embedding_path)
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.new_state()
        self.graph_path.unlink()
        self.graph_path.write_bytes(b"too large")
        with self.assertRaisesRegex(ValueError, "byte size"):
            self.new_state(max_asset_bytes=2)

    def test_truncation_and_budget_behavior_come_from_the_official_tools(self):
        ctx = context_for(self.state, max_chars=10)
        tools = self.state.tools(ctx)
        expected_ctx = context_for(self.state, max_chars=10)
        expected = official_tools.make_get_code_neighbors(expected_ctx)("pkg.alpha")
        self.assertEqual(tools["get_code_neighbors"]("pkg.alpha"), expected)
        self.assertTrue(expected["is_truncated"])
        ctx.tool_calls_used = 36
        result = tools["get_code_neighbors"]("pkg.alpha")
        self.assertEqual(result["error_type"], "BudgetExceeded")
        self.assertEqual(len(self.state.journal), 1)

    def test_source_change_and_post_capture_query_are_rejected(self):
        changed = copy.deepcopy(self.sources)
        changed["modules"]["swegemma.graph.graph_utils"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "identities"):
            self.new_state(expected_sources=changed)
        tools = self.state.tools(context_for(self.state))
        self.state.export(self.directory / "saved")
        with self.assertRaisesRegex(RuntimeStateLost, "sealed"):
            tools["search_similar_code"]("pkg.alpha")

    def test_direct_file_paths_preserve_missing_file_behavior(self):
        state = self.new_state(graph_dir=str(self.graph_path), embeddings_dir=str(self.embedding_path))
        self.assertEqual(len(state.paths), 2)
        self.assertEqual(state.tools(context_for(state))["get_code_neighbors"]("pkg.alpha")["count"], 2)
        self.graph_path.unlink()
        missing = self.new_state(graph_dir=str(self.graph_path), embeddings_dir=str(self.embedding_path))
        self.assertFalse(missing.graph.os.path.exists(str(self.graph_path)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
