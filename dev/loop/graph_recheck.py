"""CPU-only graph tool replay on eligible published-task snapshots."""
from collections import Counter
import hashlib
import inspect
import json
from pathlib import Path
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "eval/handoff-20261012/graph-recheck"
TASKS = ["fastapi_14786", "fastapi_14794", "rich_4006", "rich_4077"]
QUERIES = {
    "fastapi": ["APIRouter.add_api_route", "add_api_route", "request validation", "zz_unfindable_gemma_probe_zz"],
    "rich": ["Console.print", "print", "markdown styles", "zz_unfindable_gemma_probe_zz"],
}


def main():
    from swegemma.tools import graph
    from swegemma.graph import retrieval_utils
    import importlib.metadata as md
    OUT.mkdir(exist_ok=False)
    policy = json.loads((ROOT / "experiments/process-v1/policy.json").read_text())
    audit = json.loads((ROOT / "experiments/b00-localization-audit/manifest.json").read_text())
    split = json.loads((ROOT / "official/competition/experiment-split-v1.json").read_text())
    blocked = set(policy["excluded_task_ids"]) | set(audit["excluded_task_ids"])
    blocked |= {r["instance_id"] for k in ("confirmation", "singleton_sentinel") for r in split["splits"][k]}
    assert not blocked & set(TASKS)
    # Keep only metadata for explicitly eligible tasks; no reference or test patch is used.
    metadata = {}
    for line in (ROOT / "official/competition/tasks.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["instance_id"] in TASKS:
            metadata[row["instance_id"]] = {k: row[k] for k in ("instance_id", "repo", "base_commit")}
    assert len(metadata) == len(TASKS)
    plan = {"tasks": metadata, "queries": QUERIES, "inference": False, "network": "unshare -Urn",
            "swegemma": md.version("swegemma"), "source_hashes": {
                str(Path(inspect.getfile(m))): hashlib.sha256(Path(inspect.getfile(m)).read_bytes()).hexdigest()
                for m in (graph, retrieval_utils)},
            "interpretation": "Nonempty results establish availability, not localization accuracy or solver improvement."}
    (OUT / "plan.json").write_text(json.dumps(plan, indent=2))
    results = []
    for iid in TASKS:
        task = metadata[iid]
        ctx = SimpleNamespace(task=task, graph_dir=ROOT / "official/competition/graphs",
                              embeddings_dir=ROOT / "official/competition/embeddings",
                              max_stdout_chars=5000, check_budget=lambda **kwargs: None)
        for query in QUERIES[iid.split("_")[0]]:
            for name, call in (
                ("search_similar_code", lambda: graph.search_similar_code(ctx, query, 5)),
                ("get_code_neighbors", lambda: graph.get_code_neighbors(ctx, query, max_neighbors=10)),
                ("get_code_subgraph", lambda: graph.get_code_subgraph(ctx, [query])),
            ):
                start = time.perf_counter()
                answer = json.loads(call())
                count = answer.get("count", answer.get("node_count", 0))
                result = {"task": iid, "tool": name, "query": query, "status": answer.get("status"),
                          "count": count, "seconds": round(time.perf_counter()-start, 4),
                          "negative_control": query.startswith("zz_"),
                          "nodes": [x.get("node_name") for x in answer.get("results", [])],
                          "error": answer.get("error_message") or answer.get("error")}
                if name == "get_code_neighbors":
                    result["neighbors"] = answer.get("neighbors")
                if name == "get_code_subgraph":
                    result["nodes"] = answer.get("nodes", [])
                results.append(result)
                print(iid, name, repr(query), result["status"], count, flush=True)
    (OUT / "results.json").write_text(json.dumps(results, indent=2))
    summary = {}
    for tool in sorted({r["tool"] for r in results}):
        rows = [r for r in results if r["tool"] == tool and not r["negative_control"]]
        negative = [r for r in results if r["tool"] == tool and r["negative_control"]]
        summary[tool] = {"queries": len(rows), "nonempty": sum(bool(r["count"]) for r in rows),
                         "errors": sum(r["status"] != "ok" for r in rows),
                         "negative_control_nonempty": sum(bool(r["count"]) for r in negative)}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
