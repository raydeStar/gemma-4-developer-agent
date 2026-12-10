"""CPU-only artifact audit; never emit issue text, reference patches, or test patches."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys
import tarfile
import textwrap
import time
import types
import zipfile

import numpy as np


def hash_id(item):
    return hashlib.sha256(item["instance_id"].encode()).digest()


def audit_graph(root, stem):
    path = root / "graphs" / f"{stem}.json"
    graph = json.loads(path.read_text(encoding="utf-8"))
    nodes = graph["nodes"]
    node_ids = {str(node["id"]) for node in nodes}
    kinds = Counter()
    for node in nodes:
        code = textwrap.dedent(node.get("text", "")).strip()
        try:
            body = ast.parse(code).body
            kinds[type(body[0]).__name__ if body else "Empty"] += 1
        except SyntaxError:
            kinds["Unparseable"] += 1
    edges = graph.get("edges", graph.get("links", []))
    shapes = Counter()
    dtypes = Counter()
    with zipfile.ZipFile(root / "embeddings" / f"{stem}.npz") as archive:
        keys = set()
        for member in archive.infolist():
            if not member.filename.endswith(".npy"):
                raise ValueError("Unexpected NPZ member")
            keys.add(member.filename[:-4])
            with archive.open(member) as stream:
                version = np.lib.format.read_magic(stream)
                if version == (1, 0):
                    shape, _, dtype = np.lib.format.read_array_header_1_0(stream)
                elif version == (2, 0):
                    shape, _, dtype = np.lib.format.read_array_header_2_0(stream)
                else:
                    raise ValueError(f"Unexpected NumPy version {version}")
                if dtype.hasobject:
                    raise ValueError("Object pickle arrays are not acceptable for this audit")
                shapes[str(shape)] += 1
                dtypes[str(dtype)] += 1
    return {"nodes": len(nodes), "edges": len(edges), "node_root_ast_kinds": dict(kinds),
            "edge_types": dict(Counter(edge.get("type", "missing") for edge in edges)),
            "embedding_shapes": dict(shapes), "embedding_dtypes": dict(dtypes),
            "node_without_vector": len(node_ids - keys), "vector_without_node": len(keys - node_ids)}


def audit_snapshot(root, task):
    counts = Counter()
    with tarfile.open(root / "snapshots" / f"{task['instance_id']}.tgz", "r|gz") as archive:
        for member in archive:
            if not member.isfile() or not member.name.endswith(".py") or ".git" in Path(member.name).parts:
                continue
            stream = archive.extractfile(member)
            if stream is None:
                continue
            try:
                tree = ast.parse(stream.read())
            except (SyntaxError, ValueError):
                counts["unparseable_files"] += 1
                continue
            counts["python_files"] += 1
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    counts[type(node).__name__] += 1
    return {"task_id": task["instance_id"], "repo": task["repo"], "base_commit": task["base_commit"],
            "source_ast_counts": dict(counts)}


def audit_adapter(path):
    raw = path.read_bytes()
    header_size = struct.unpack("<Q", raw[:8])[0]
    header = json.loads(raw[8:8 + header_size])
    payload = raw[8 + header_size:]
    return {name: {"dtype": spec["dtype"], "shape": spec["shape"],
                   "all_bytes_zero": not any(payload[spec["data_offsets"][0]:spec["data_offsets"][1]])}
            for name, spec in header.items() if name != "__metadata__"}


def freeze_split(root, tasks):
    selected = {"screen": [], "confirmation": [], "singleton_sentinel": []}
    for repo, count in (("fastapi/fastapi", 10), ("Textualize/rich", 10), ("psf/requests", 4)):
        representatives = {}
        for task in sorted((t for t in tasks if t["repo"] == repo), key=hash_id):
            representatives.setdefault(task["base_commit"], task)
        candidates = sorted(representatives.values(), key=hash_id)
        if len(candidates) < count * 2:
            raise ValueError("Not enough independent base commits for the declared split")
        selected["screen"].extend(candidates[:count])
        selected["confirmation"].extend(candidates[count:count * 2])
    selected["singleton_sentinel"] = [t for t in tasks if t["repo"] == "encode/httpx"]
    if len(selected["singleton_sentinel"]) != 1:
        raise ValueError("HTTPX inventory changed; reconsider the singleton plan")
    safe = {label: [{k: t[k] for k in ("instance_id", "repo", "base_commit")}
                    for t in sorted(items, key=hash_id)] for label, items in selected.items()}
    group_sets = [{(t["repo"], t["base_commit"]) for t in items} for items in safe.values()]
    assert not (group_sets[0] & group_sets[1] or group_sets[0] & group_sets[2] or group_sets[1] & group_sets[2])
    manifest = {"version": 1, "selection": "SHA-256(instance_id), one representative per repository/base commit; per arm 10 fastapi + 10 rich + 4 requests; HTTPX singleton held out",
                "tasks_sha256": hashlib.sha256((root / "tasks.jsonl").read_bytes()).hexdigest(),
                "splits": safe}
    path = root / "experiment-split-v1.json"
    encoded = json.dumps(manifest, indent=2) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") != encoded:
        raise ValueError("Frozen split differs; refusing to silently replace it")
    if not path.exists():
        path.write_text(encoded, encoding="utf-8")
    return {"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "counts": {label: len(items) for label, items in safe.items()}}


def probe_real_retrieval(root, task):
    official = root.parent
    sys.path.insert(0, str(official / "probe-deps"))
    package = types.ModuleType("swegemma")
    package.__path__ = [str(official / "src/swegemma/swegemma")]
    sys.modules["swegemma"] = package
    from swegemma.graph import embedding_utils, graph_utils, retrieval_utils

    graph_utils.clear_caches()
    embedding_utils.clear_caches()
    options = {"repo_name": task["repo"], "base_commit": task["base_commit"],
               "graph_dir": str(root / "graphs"), "embeddings_dir": str(root / "embeddings")}
    started = time.perf_counter()
    graph = graph_utils.get_graph(**options)
    load_seconds = time.perf_counter() - started
    symbol = sorted(graph.nodes)[0]
    started = time.perf_counter()
    matches = retrieval_utils.get_similar_nodes(symbol, graph=graph, k=5, use_memoization=False, **options)
    lookup_seconds = time.perf_counter() - started
    prose = retrieval_utils.get_similar_nodes("fix the HTTP timeout when input is empty", graph=graph,
                                              k=5, use_memoization=False, **options)
    assert len(matches) == 5 and not prose
    return {"task_id": task["instance_id"], "seed_symbol": symbol,
            "cold_application_cache_load_seconds": load_seconds, "uncached_similarity_seconds": lookup_seconds,
            "symbol_query_results": len(matches), "unmatched_prose_results": len(prose),
            "returned_code_characters": sum(len(item["code"]) for item in matches),
            "scope": "One CPU source-level retrieval on Windows; OS disk cache uncontrolled. No repair relevance or hosted latency claim."}


def main():
    root = Path(__file__).resolve().parents[1] / "competition"
    manifest = json.loads((root / "acquisition-manifest.json").read_text())
    receipts = json.loads((root / "acquisition-receipt.json").read_text())
    incomplete = [item["name"] for item in manifest["files"]
                  if item["name"] not in receipts or not (root / item["name"]).is_file()
                  or (root / item["name"]).stat().st_size != item["bytes"]]
    if incomplete:
        raise SystemExit(f"Acquisition incomplete: {len(incomplete)} files remain; no partial audit published.")
    # Patches are parsed as part of the official records, but never exposed or used for selection.
    tasks = [json.loads(line) for line in (root / "tasks.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    groups = {(task["repo"], task["base_commit"]) for task in tasks}
    graphs = {}
    for repo, commit in sorted(groups):
        stem = f"{repo.rsplit('/', 1)[-1]}_{commit}"
        graphs[stem] = audit_graph(root, stem)
    samples = [min((task for task in tasks if task["repo"] == repo), key=hash_id)
               for repo in sorted({task["repo"] for task in tasks})]
    sample_audits = [audit_snapshot(root, task) for task in samples]
    for sample in sample_audits:
        stem = f"{sample['repo'].rsplit('/', 1)[-1]}_{sample['base_commit']}"
        sample["graph"] = graphs[stem]
    totals = {key: dict(sum((Counter(g[key]) for g in graphs.values()), Counter()))
              for key in ("node_root_ast_kinds", "edge_types", "embedding_shapes", "embedding_dtypes")}
    adapters = {path.parent.name: audit_adapter(path)
                for path in (root / "sample_submission/adapters").glob("*/adapter_model.safetensors")}
    summary = {
        "files": len(manifest["files"]), "bytes": sum(item["bytes"] for item in manifest["files"]),
        "task_count": len(tasks), "task_fields": sorted(tasks[0]),
        "tasks_by_repo": dict(Counter(t["repo"] for t in tasks)), "unique_repo_commits": len(groups),
        "all_tasks_have_reference_and_test_patch": all(t.get("patch", "").strip() and t.get("test_patch", "").strip() for t in tasks),
        "smoke_task_id": min(tasks, key=hash_id)["instance_id"],
        "zero_byte_files": [i["name"] for i in manifest["files"] if not i["bytes"]],
        "graph_embedding_pairs": len(graphs), "graph_totals": totals,
        "node_without_vector": sum(g["node_without_vector"] for g in graphs.values()),
        "vector_without_node": sum(g["vector_without_node"] for g in graphs.values()),
        "snapshot_samples": sample_audits, "sample_adapters": adapters,
        "frozen_split": freeze_split(root, tasks),
        "real_retrieval_probe": probe_real_retrieval(root, min(tasks, key=hash_id)),
        "limits": "Static artifacts only. Four hash-selected snapshots, not a full source-coverage census. No model or task execution. Graph counts repeat symbols across commits.",
    }
    (root / "bundle-audit.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (root / "graph-audit-details.json").write_text(json.dumps(graphs, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print("Artifact audit complete; the maps have been counted, not mistaken for victories.")


if __name__ == "__main__":
    main()
