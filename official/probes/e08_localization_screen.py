#!/usr/bin/env python3
"""Two-phase, CPU-only E08 lexical-to-symbol-to-graph localization screen."""

from __future__ import annotations

import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import tarfile
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SELECTION = ROOT / "experiments/e08-localization/selection.json"
MANIFEST = ROOT / "experiments/e08-localization/manifest.json"
TASK_SOURCE = ROOT / "official/competition/tasks.jsonl"
GRAPH_DIR = ROOT / "official/competition/graphs"
EMBEDDING_DIR = ROOT / "official/competition/embeddings"
SNAPSHOT_DIR = ROOT / "official/competition/snapshots"

STOPWORDS = {
    "about", "accept", "added", "after", "again", "against", "also", "been",
    "before", "being", "black", "both", "bug", "changes", "checklist", "code",
    "commit", "could", "default", "description", "does", "doing", "every", "exact",
    "faster", "feel", "fix", "fixes", "following", "from", "future", "github",
    "have", "hopefully", "https", "into", "issue", "latest", "long", "make",
    "manager", "missed", "more", "other", "pattern", "please", "points", "pretty",
    "pull", "quick", "rather", "remaining", "same", "should", "smile", "some",
    "standard", "tests", "there", "these", "this", "though", "typing", "updated",
    "want", "well", "were", "when", "where", "which", "with", "without", "would",
    "write", "year", "your", "args", "appropriate", "feature", "documentation",
    "docstrings", "type", "accept", "pedantic", "review", "example", "program",
    "uses", "used", "using", "will", "current", "functionality", "causes",
}
SOURCE_SUFFIXES = {".py"}
MAX_SOURCE_BYTES = 2_000_000
PREDICTION_SCHEMA = 1


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save_new(path: Path, value: Any) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite frozen artifact: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def normalize_path(value: str) -> str:
    value = value.replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    return value


def repo_short(repo: str) -> str:
    return repo.rsplit("/", 1)[-1].lower()


def resource_paths(task: dict[str, Any]) -> dict[str, Path]:
    stem = f"{repo_short(task['repo'])}_{task['base_commit']}"
    return {
        "graph": GRAPH_DIR / f"{stem}.json",
        "embedding": EMBEDDING_DIR / f"{stem}.npz",
        "snapshot": SNAPSHOT_DIR / f"{task['instance_id']}.tgz",
    }


def verify_frozen_inputs(*, require_prediction_hash: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    selection = json.loads(SELECTION.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    expected = manifest["frozen_sha256"]
    checks = {
        "selection": sha(SELECTION),
        "plan": sha(ROOT / "E08-lexical-symbol-graph.md"),
        "candidate": sha(ROOT / "submissions/e08-lexical-symbol-graph/agent.yaml"),
        "eval": sha(ROOT / "submissions/e08-lexical-symbol-graph/eval_config.yaml"),
        "rubric": sha(ROOT / "CONFIDENCE_RUBRIC.md"),
        "tasks": sha(TASK_SOURCE),
        "script": sha(Path(__file__)),
        "candidate_verifier": sha(ROOT / "official/probes/verify_e08_candidate.py"),
    }
    for name, actual in checks.items():
        if actual != expected[name]:
            raise RuntimeError(f"Frozen {name} changed: {actual} != {expected[name]}")
    if len(selection["tasks"]) != 6 or selection["holdout_used"]:
        raise RuntimeError("E08 selection identity or holdout boundary changed")
    for task in selection["tasks"]:
        paths = resource_paths(task)
        for kind, path in paths.items():
            expected_hash = task[f"{kind}_sha256"]
            if sha(path) != expected_hash:
                raise RuntimeError(f"Frozen {kind} changed for {task['instance_id']}")
    if require_prediction_hash and not manifest.get("predictions_sha256"):
        raise RuntimeError("Gold scoring requires a separately frozen prediction hash")
    return selection, manifest


def split_identifier(value: str) -> list[str]:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return [part.lower() for part in re.split(r"[^A-Za-z0-9]+", value) if part]


def extract_terms(problem: str) -> list[dict[str, Any]]:
    first_line = next((line.strip() for line in problem.splitlines() if line.strip()), "")
    code_spans = re.findall(r"`([^`]{1,100})`", problem)
    quoted = re.findall(r"[\"']([^\"'\r\n]{3,80})[\"']", problem)
    raw_tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_-]{2,}", problem)
    terms: dict[str, dict[str, Any]] = {}

    def add(text: str, weight: int, source: str) -> None:
        text = text.strip().strip("`()[]{}.,:;!")
        if len(text) < 3 or len(text) > 100:
            return
        key = text.lower()
        if key in STOPWORDS or key.startswith(("http", "github.com")):
            return
        current = terms.get(key)
        if current is None or weight > current["weight"]:
            terms[key] = {"text": text, "weight": weight, "source": source}

    for span in code_spans:
        add(span, 14, "code-span")
        for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", span):
            add(token, 12, "code-identifier")
    for phrase in quoted:
        add(phrase, 10, "quoted")
    title_tokens = [
        token for token in re.findall(r"[A-Za-z_][A-Za-z0-9_-]{2,}", first_line)
        if token.lower() not in STOPWORDS
    ]
    for size in (3, 2):
        for index in range(max(0, len(title_tokens) - size + 1)):
            add(" ".join(title_tokens[index:index + size]), 8 + size, "title-phrase")
    for token in raw_tokens:
        lower = token.lower()
        if lower in STOPWORDS or len(lower) < 4:
            continue
        weight = 9 if ("_" in token or "-" in token or re.search(r"[a-z][A-Z]", token)) else 4
        add(token, weight, "token")
    return sorted(terms.values(), key=lambda item: (-item["weight"], item["text"].lower()))[:40]


def module_name(path: str) -> str:
    path = normalize_path(path)
    if path.startswith("src/"):
        path = path[4:]
    if not path.endswith(".py"):
        return ""
    parts = path[:-3].split("/")
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def path_penalty(path: str) -> float:
    parts = set(normalize_path(path).lower().split("/"))
    if parts & {"tests", "test", "testing"}:
        return 0.68
    if parts & {"docs", "examples", "scripts", "benchmarks"}:
        return 0.52
    return 1.0


def scan_snapshot(task: dict[str, Any], terms: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    snapshot = resource_paths(task)["snapshot"]
    rows: list[dict[str, Any]] = []
    texts: dict[str, str] = {}
    with tarfile.open(snapshot, "r:gz") as archive:
        for member in archive:
            path = normalize_path(member.name)
            if (
                not member.isfile()
                or member.size > MAX_SOURCE_BYTES
                or Path(path).suffix.lower() not in SOURCE_SUFFIXES
                or ".git" in path.split("/")
                or any(part in {".venv", "venv", "site-packages"} for part in path.split("/"))
            ):
                continue
            stream = archive.extractfile(member)
            if stream is None:
                continue
            text = stream.read().decode("utf-8", errors="replace")
            lower = text.lower()
            score = 0.0
            matches: list[dict[str, Any]] = []
            for term in terms:
                needle = term["text"].lower()
                count = lower.count(needle)
                if count:
                    capped = min(count, 6)
                    score += term["weight"] * (1.0 + 0.35 * (capped - 1))
                    line_numbers = [
                        index + 1 for index, line in enumerate(lower.splitlines()) if needle in line
                    ][:8]
                    matches.append(
                        {"term": term["text"], "count": count, "lines": line_numbers}
                    )
                if needle in path.lower():
                    score += term["weight"] * 1.5
            score *= path_penalty(path)
            texts[path] = text
            if score > 0:
                rows.append(
                    {
                        "path": path,
                        "module": module_name(path),
                        "score": round(score, 3),
                        "matches": matches,
                    }
                )
    rows.sort(key=lambda item: (-item["score"], item["path"]))
    return rows, texts


class SymbolVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.stack: list[str] = []
        self.rows: list[dict[str, Any]] = []

    def _visit_symbol(self, node: ast.AST, name: str) -> None:
        qualname = ".".join([*self.stack, name])
        self.rows.append(
            {
                "name": name,
                "qualname": qualname,
                "line": getattr(node, "lineno", 1),
                "end_line": getattr(node, "end_lineno", getattr(node, "lineno", 1)),
                "kind": "class" if isinstance(node, ast.ClassDef) else "function",
            }
        )
        self.stack.append(name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._visit_symbol(node, node.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_symbol(node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_symbol(node, node.name)


def choose_symbol(
    ranked_files: list[dict[str, Any]], texts: dict[str, str], terms: list[dict[str, Any]]
) -> dict[str, Any] | None:
    candidates: list[dict[str, Any]] = []
    for file_rank, row in enumerate(ranked_files[:5], start=1):
        text = texts[row["path"]]
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        visitor = SymbolVisitor()
        visitor.visit(tree)
        match_lines = [line for match in row["matches"] for line in match["lines"]]
        lines = text.splitlines()
        for symbol in visitor.rows:
            segment = "\n".join(lines[max(0, symbol["line"] - 1):symbol["end_line"]]).lower()
            score = max(0.0, 7.0 - file_rank)
            symbol_parts = set(split_identifier(symbol["name"]))
            for term in terms:
                needle = term["text"].lower()
                if needle in segment:
                    score += term["weight"] * 0.9
                if symbol_parts & set(split_identifier(needle)):
                    score += term["weight"] * 0.8
            if match_lines:
                distance = min(
                    0 if symbol["line"] <= line <= symbol["end_line"]
                    else min(abs(line - symbol["line"]), abs(line - symbol["end_line"]))
                    for line in match_lines
                )
                score += max(0.0, 8.0 - min(distance, 40) * 0.2)
            candidates.append(
                {
                    **symbol,
                    "path": row["path"],
                    "module": row["module"],
                    "file_rank": file_rank,
                    "score": round(score, 3),
                }
            )
    if not candidates:
        return None
    candidates.sort(
        key=lambda item: (-item["score"], item["file_rank"], item["line"], item["qualname"])
    )
    return candidates[0]


def node_to_file(node: str, modules: list[tuple[str, str]]) -> str | None:
    for module, path in modules:
        if node == module or node.startswith(module + "."):
            return path
    return None


def graph_probe(
    task: dict[str, Any],
    terms: list[dict[str, Any]],
    symbol: dict[str, Any] | None,
    ranked_files: list[dict[str, Any]],
) -> dict[str, Any]:
    from swegemma import graph as sg

    graph = sg.get_graph(
        task["repo"],
        graph_dir=str(GRAPH_DIR),
        embeddings_dir=str(EMBEDDING_DIR),
        base_commit=task["base_commit"],
    )
    direct: list[dict[str, str]] = []
    for term in terms:
        query = term["text"]
        if " " in query or len(query) > 80:
            continue
        resolved = sg.resolve_node_name(query, graph)
        if resolved:
            direct.append({"query": query, "resolved": resolved})

    module_rows = sorted(
        [(row["module"], row["path"]) for row in ranked_files if row["module"]],
        key=lambda item: -len(item[0]),
    )
    if symbol is None:
        return {
            "direct_issue_resolutions": direct,
            "symbol_queries": [],
            "resolved_symbol": None,
            "neighbors": [],
            "graph_files": [],
            "graph_calls": 0,
        }
    queries = [
        f"{symbol['module']}.{symbol['qualname']}" if symbol["module"] else symbol["qualname"],
        symbol["qualname"],
        symbol["name"],
    ]
    queries = list(dict.fromkeys(query for query in queries if query))
    resolved_symbol = None
    successful_query = None
    for query in queries:
        resolved_symbol = sg.resolve_node_name(query, graph)
        if resolved_symbol:
            successful_query = query
            break
    neighbors: list[str] = []
    if resolved_symbol:
        neighbors = list(
            sg.get_neighbor(resolved_symbol, graph=graph, max_neighbors=50, direction="both")
        )
    file_counts: Counter[str] = Counter()
    for neighbor in neighbors:
        path = node_to_file(str(neighbor), module_rows)
        if path:
            file_counts[path] += 1
    graph_files = [
        {"path": path, "neighbor_count": count}
        for path, count in sorted(file_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    return {
        "direct_issue_resolutions": direct,
        "symbol_queries": queries,
        "successful_symbol_query": successful_query,
        "resolved_symbol": resolved_symbol,
        "neighbors": [str(item) for item in neighbors],
        "graph_files": graph_files,
        "graph_calls": 1 if resolved_symbol else 0,
    }


def combined_ranking(lexical: list[str], graph_files: list[str]) -> list[str]:
    result: list[str] = []
    for path in lexical[:1] + graph_files + lexical[1:]:
        if path not in result:
            result.append(path)
    return result


def predict(output: Path) -> None:
    selection, manifest = verify_frozen_inputs()
    started = time.monotonic()
    rows = []
    for index, task in enumerate(selection["tasks"], start=1):
        task_started = time.monotonic()
        terms = extract_terms(task["problem_statement"])
        ranked_files, texts = scan_snapshot(task, terms)
        symbol = choose_symbol(ranked_files, texts, terms)
        graph = graph_probe(task, terms, symbol, ranked_files)
        lexical_paths = [row["path"] for row in ranked_files]
        graph_paths = [row["path"] for row in graph["graph_files"]]
        rows.append(
            {
                "instance_id": task["instance_id"],
                "repo": task["repo"],
                "base_commit": task["base_commit"],
                "terms": terms,
                "files_scanned": len(texts),
                "lexical_files_with_hits": len(ranked_files),
                "lexical_ranking": ranked_files[:20],
                "selected_symbol": symbol,
                "graph": graph,
                "combined_file_ranking": combined_ranking(lexical_paths, graph_paths)[:30],
                "prediction_seconds": round(time.monotonic() - task_started, 3),
            }
        )
        print(
            f"[{index}/6] {task['instance_id']}: lexical={len(ranked_files)}, "
            f"symbol={symbol['qualname'] if symbol else None}, graph={graph['resolved_symbol']}",
            flush=True,
        )
    result = {
        "schema_version": PREDICTION_SCHEMA,
        "phase": "predictions-frozen-before-gold",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "selection_sha256": sha(SELECTION),
        "manifest_sha256_at_prediction": sha(MANIFEST),
        "candidate_sha256": manifest["frozen_sha256"]["candidate"],
        "plan_sha256": manifest["frozen_sha256"]["plan"],
        "task_count": len(rows),
        "gold_patch_read": False,
        "rows": rows,
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }
    save_new(output, result)
    print(json.dumps({"output": str(output), "sha256": sha(output), "rows": len(rows)}, indent=2))


def patch_files(patch: str) -> list[str]:
    files = []
    for match in re.finditer(r'^diff --git "?a/(.*?)"? "?b/(.*?)"?$', patch, re.MULTILINE):
        path = normalize_path(match.group(2))
        if path != "/dev/null" and path not in files:
            files.append(path)
    if not files:
        for match in re.finditer(r'^\+\+\+ "?b/(.*?)"?$', patch, re.MULTILINE):
            path = normalize_path(match.group(1))
            if path != "/dev/null" and path not in files:
                files.append(path)
    return files


def patch_symbols(patch: str) -> list[str]:
    symbols: list[str] = []
    contexts = re.findall(r'^@@ .*? @@\s*(.*)$', patch, re.MULTILINE)
    changed_defs = re.findall(r'^[+-]\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)', patch, re.MULTILINE)
    for context in contexts:
        match = re.search(r'(?:async\s+)?(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)', context)
        if match:
            symbols.append(match.group(1))
    symbols.extend(changed_defs)
    return list(dict.fromkeys(symbols))


def recall_at(ranking: list[str], gold: list[str], k: int) -> float | None:
    if not gold:
        return None
    return len(set(ranking[:k]) & set(gold)) / len(set(gold))


def symbol_recall_at(ranking: list[str], gold: list[str], k: int) -> float | None:
    if not gold:
        return None
    hits = 0
    for symbol in gold:
        if any(node == symbol or node.endswith("." + symbol) for node in ranking[:k]):
            hits += 1
    return hits / len(set(gold))


def mean_available(values: list[float | None]) -> float | None:
    available = [value for value in values if value is not None]
    return round(sum(available) / len(available), 4) if available else None


def score(predictions_path: Path, output: Path) -> None:
    selection, manifest = verify_frozen_inputs(require_prediction_hash=True)
    actual_prediction_hash = sha(predictions_path)
    if actual_prediction_hash != manifest["predictions_sha256"]:
        raise RuntimeError("Frozen predictions changed before gold scoring")
    predictions = json.loads(predictions_path.read_text(encoding="utf-8"))
    if predictions.get("gold_patch_read") is not False or predictions.get("task_count") != 6:
        raise RuntimeError("Prediction artifact is not the sealed pre-gold cohort")
    selected_ids = {task["instance_id"] for task in selection["tasks"]}
    gold: dict[str, dict[str, Any]] = {}
    with TASK_SOURCE.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            if item.get("instance_id") not in selected_ids:
                continue
            patch = item.get("patch", "")
            gold[item["instance_id"]] = {
                "files": patch_files(patch),
                "symbols": patch_symbols(patch),
                "patch_sha256": hashlib.sha256(patch.encode("utf-8")).hexdigest(),
            }
    if set(gold) != selected_ids:
        raise RuntimeError("Gold task identities do not match frozen selection")

    rows = []
    for prediction in predictions["rows"]:
        instance_id = prediction["instance_id"]
        lexical = [item["path"] for item in prediction["lexical_ranking"]]
        combined = prediction["combined_file_ranking"]
        graph_files = [item["path"] for item in prediction["graph"]["graph_files"]]
        graph_nodes = [
            *([prediction["graph"]["resolved_symbol"]] if prediction["graph"]["resolved_symbol"] else []),
            *prediction["graph"]["neighbors"],
        ]
        gold_files = gold[instance_id]["files"]
        gold_symbols = gold[instance_id]["symbols"]
        lexical_recall = {str(k): recall_at(lexical, gold_files, k) for k in (1, 3, 5, 10)}
        combined_recall = {str(k): recall_at(combined, gold_files, k) for k in (1, 3, 5, 10)}
        lexical_hit5 = bool(set(lexical[:5]) & set(gold_files))
        combined_hit5 = bool(set(combined[:5]) & set(gold_files))
        rows.append(
            {
                "instance_id": instance_id,
                "gold_files": gold_files,
                "gold_symbols": gold_symbols,
                "gold_patch_sha256": gold[instance_id]["patch_sha256"],
                "direct_issue_to_graph": bool(prediction["graph"]["direct_issue_resolutions"]),
                "search_to_symbol": prediction["selected_symbol"] is not None,
                "symbol_to_graph": prediction["graph"]["resolved_symbol"] is not None,
                "lexical_recall_at": lexical_recall,
                "combined_recall_at": combined_recall,
                "graph_file_recall_at_10": recall_at(graph_files, gold_files, 10),
                "graph_added_gold_beyond_lexical_top5": bool(
                    (set(graph_files) & set(gold_files)) - set(lexical[:5])
                ),
                "graph_incremental_win_at_5": combined_hit5 and not lexical_hit5,
                "graph_regression_at_5": lexical_hit5 and not combined_hit5,
                "symbol_recall_at_10": symbol_recall_at(graph_nodes, gold_symbols, 10),
                "lexical_top10": lexical[:10],
                "graph_files_top10": graph_files[:10],
                "combined_top10": combined[:10],
                "selected_symbol": prediction["selected_symbol"],
                "resolved_symbol": prediction["graph"]["resolved_symbol"],
                "direct_issue_resolutions": prediction["graph"]["direct_issue_resolutions"],
                "cost": {
                    "files_scanned": prediction["files_scanned"],
                    "lexical_candidates_inspected": min(5, prediction["lexical_files_with_hits"]),
                    "graph_calls": prediction["graph"]["graph_calls"],
                    "neighbors_returned": len(prediction["graph"]["neighbors"]),
                    "prediction_seconds": prediction["prediction_seconds"],
                },
            }
        )

    summary = {
        "tasks": len(rows),
        "direct_issue_to_graph": sum(row["direct_issue_to_graph"] for row in rows),
        "search_to_symbol": sum(row["search_to_symbol"] for row in rows),
        "symbol_to_graph": sum(row["symbol_to_graph"] for row in rows),
        "graph_added_gold_beyond_lexical_top5": sum(
            row["graph_added_gold_beyond_lexical_top5"] for row in rows
        ),
        "graph_incremental_wins_at_5": sum(row["graph_incremental_win_at_5"] for row in rows),
        "graph_regressions_at_5": sum(row["graph_regression_at_5"] for row in rows),
        "mean_lexical_recall_at": {
            str(k): mean_available([row["lexical_recall_at"][str(k)] for row in rows])
            for k in (1, 3, 5, 10)
        },
        "mean_combined_recall_at": {
            str(k): mean_available([row["combined_recall_at"][str(k)] for row in rows])
            for k in (1, 3, 5, 10)
        },
        "mean_symbol_recall_at_10": mean_available([row["symbol_recall_at_10"] for row in rows]),
        "totals": {
            "files_scanned": sum(row["cost"]["files_scanned"] for row in rows),
            "lexical_candidates_inspected": sum(
                row["cost"]["lexical_candidates_inspected"] for row in rows
            ),
            "graph_calls": sum(row["cost"]["graph_calls"] for row in rows),
            "neighbors_returned": sum(row["cost"]["neighbors_returned"] for row in rows),
            "prediction_seconds": round(sum(row["cost"]["prediction_seconds"] for row in rows), 3),
        },
    }
    gates = {
        "resource_and_artifact_hashes_match": True,
        "predictions_frozen_before_gold": True,
        "search_to_symbol_at_least_5_of_6": summary["search_to_symbol"] >= 5,
        "symbol_to_graph_at_least_4_of_6": summary["symbol_to_graph"] >= 4,
        "graph_adds_gold_beyond_lexical_top5_at_least_2": summary[
            "graph_added_gold_beyond_lexical_top5"
        ] >= 2,
        "combined_recall_at_5_not_lower": summary["mean_combined_recall_at"]["5"]
        >= summary["mean_lexical_recall_at"]["5"],
    }
    result = {
        "schema_version": 1,
        "phase": "gold-scored-selected-tasks-retired",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "predictions_path": str(predictions_path.relative_to(ROOT)),
        "predictions_sha256": actual_prediction_hash,
        "tasks_source_sha256": sha(TASK_SOURCE),
        "gold_fields_read": ["patch"],
        "test_patch_read": False,
        "selected_tasks_retired_from_behavioral_qualification": sorted(selected_ids),
        "summary": summary,
        "pre_rubric_gates": gates,
        "pre_rubric_gate_passed": all(gates.values()),
        "rows": rows,
    }
    save_new(output, result)
    print(json.dumps({"output": str(output), "sha256": sha(output), **summary, "gates": gates}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="phase", required=True)
    predict_parser = subparsers.add_parser("predict")
    predict_parser.add_argument("--output", type=Path, required=True)
    score_parser = subparsers.add_parser("score")
    score_parser.add_argument("--predictions", type=Path, required=True)
    score_parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.phase == "predict":
        predict(args.output.resolve())
    else:
        score(args.predictions.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
