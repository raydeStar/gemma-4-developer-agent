#!/usr/bin/env python3
"""Two-phase, CPU-only E10 bounded sibling-symbol scaffold screen."""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import tarfile
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SELECTION = ROOT / "experiments/e10-localization/selection.json"
MANIFEST = ROOT / "experiments/e10-localization/manifest.json"
TASK_SOURCE = ROOT / "official/competition/tasks.jsonl"
SNAPSHOT_DIR = ROOT / "official/competition/snapshots"
MAX_SOURCE_BYTES = 2_000_000
SOURCE_SUFFIXES = {".py"}
PREDICTION_SCHEMA = 1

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
    "docstrings", "type", "pedantic", "review", "example", "program", "uses", "used",
    "using", "will", "current", "functionality", "causes", "link", "discussion",
    "check", "branch", "changes", "generated", "here", "core", "library",
}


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


def resource_path(task: dict[str, Any]) -> Path:
    return SNAPSHOT_DIR / f"{task['instance_id']}.tgz"


def public_tasks(selected_ids: set[str]) -> dict[str, dict[str, Any]]:
    """Return only public task fields; patch fields are never returned or inspected."""
    result: dict[str, dict[str, Any]] = {}
    with TASK_SOURCE.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            instance_id = item.get("instance_id")
            if instance_id in selected_ids:
                result[instance_id] = {
                    "instance_id": instance_id,
                    "repo": item["repo"],
                    "base_commit": item["base_commit"],
                    "problem_statement": item.get("problem_statement", ""),
                    "hints_text": item.get("hints_text", ""),
                    "created_at": item.get("created_at"),
                }
    return result


def verify_frozen_inputs(
    *, require_prediction_hash: bool = False
) -> tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    selection = json.loads(SELECTION.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    expected = manifest["frozen_sha256"]
    checks = {
        "selection": sha(SELECTION),
        "plan": sha(ROOT / "E10-sibling-scaffold.md"),
        "candidate": sha(ROOT / "submissions/e10-sibling-scaffold/agent.yaml"),
        "eval": sha(ROOT / "submissions/e10-sibling-scaffold/eval_config.yaml"),
        "rubric": sha(ROOT / "CONFIDENCE_RUBRIC.md"),
        "tasks": sha(TASK_SOURCE),
        "split": sha(ROOT / "official/competition/experiment-split-v1.json"),
        "script": sha(Path(__file__)),
        "candidate_verifier": sha(ROOT / "official/probes/verify_e10_candidate.py"),
    }
    for name, actual in checks.items():
        if actual != expected[name]:
            raise RuntimeError(f"Frozen {name} changed: {actual} != {expected[name]}")
    if len(selection["tasks"]) != 6 or selection["holdout_used"]:
        raise RuntimeError("E10 selection identity or holdout boundary changed")
    selected_ids = {task["instance_id"] for task in selection["tasks"]}
    metadata = public_tasks(selected_ids)
    if set(metadata) != selected_ids:
        raise RuntimeError("Public task identities do not match the frozen selection")
    for task in selection["tasks"]:
        public = metadata[task["instance_id"]]
        if public["repo"] != task["repo"] or public["base_commit"] != task["base_commit"]:
            raise RuntimeError(f"Task identity drifted: {task['instance_id']}")
        if sha(resource_path(task)) != task["snapshot_sha256"]:
            raise RuntimeError(f"Frozen snapshot changed: {task['instance_id']}")
    if require_prediction_hash and not manifest.get("predictions_sha256"):
        raise RuntimeError("Gold scoring requires a separately frozen prediction hash")
    return selection, manifest, metadata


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


def scan_snapshot(
    task: dict[str, Any], terms: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    rows: list[dict[str, Any]] = []
    texts: dict[str, str] = {}
    with tarfile.open(resource_path(task), "r:gz") as archive:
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
            lower_lines = lower.splitlines()
            for term in terms:
                needle = term["text"].lower()
                count = lower.count(needle)
                if count:
                    capped = min(count, 6)
                    score += term["weight"] * (1.0 + 0.35 * (capped - 1))
                    match_lines = [
                        index + 1 for index, line in enumerate(lower_lines) if needle in line
                    ][:8]
                    matches.append({"term": term["text"], "count": count, "lines": match_lines})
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

    def _visit_symbol(self, node: ast.AST, name: str, kind: str) -> None:
        qualname = ".".join([*self.stack, name])
        self.rows.append(
            {
                "name": name,
                "qualname": qualname,
                "parent": ".".join(self.stack) or None,
                "line": getattr(node, "lineno", 1),
                "end_line": getattr(node, "end_lineno", getattr(node, "lineno", 1)),
                "kind": kind,
            }
        )
        self.stack.append(name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._visit_symbol(node, node.name, "class")

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_symbol(node, node.name, "function")

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_symbol(node, node.name, "async-function")


def parse_symbols(text: str) -> list[dict[str, Any]]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    visitor = SymbolVisitor()
    visitor.visit(tree)
    return sorted(visitor.rows, key=lambda row: (row["line"], row["end_line"], row["qualname"]))


def scored_symbols(
    row: dict[str, Any], text: str, terms: list[dict[str, Any]], file_rank: int
) -> list[dict[str, Any]]:
    symbols = parse_symbols(text)
    lines = text.splitlines()
    match_lines = sorted({line for match in row["matches"] for line in match["lines"]})
    candidates: list[dict[str, Any]] = []
    for symbol in symbols:
        segment = "\n".join(lines[max(0, symbol["line"] - 1):symbol["end_line"]]).lower()
        symbol_parts = set(split_identifier(symbol["name"]))
        name_overlap = 0.0
        body_overlap = 0.0
        for term in terms:
            term_parts = set(split_identifier(term["text"]))
            if symbol_parts & term_parts:
                name_overlap += term["weight"] * 0.8
            if term["text"].lower() in segment:
                body_overlap += term["weight"] * 0.45
        contains_match = any(symbol["line"] <= line <= symbol["end_line"] for line in match_lines)
        distance = min(
            (
                0 if symbol["line"] <= line <= symbol["end_line"]
                else min(abs(line - symbol["line"]), abs(line - symbol["end_line"]))
                for line in match_lines
            ),
            default=9999,
        )
        proximity = max(0.0, 8.0 - min(distance, 40) * 0.2)
        score = max(0.0, 7.0 - file_rank) + name_overlap + body_overlap + proximity
        candidates.append(
            {
                **symbol,
                "path": row["path"],
                "module": row["module"],
                "file_rank": file_rank,
                "score": round(score, 3),
                "anchor_evidence": {
                    "name_overlap": round(name_overlap, 3),
                    "body_overlap": round(body_overlap, 3),
                    "contains_lexical_match": contains_match,
                    "nearest_match_distance": None if distance == 9999 else distance,
                },
            }
        )
    candidates.sort(key=lambda item: (-item["score"], item["line"], item["qualname"]))
    return candidates


def scaffold_file(
    row: dict[str, Any], text: str, terms: list[dict[str, Any]], file_rank: int
) -> dict[str, Any]:
    scored = scored_symbols(row, text, terms, file_rank)
    evidenced = [
        symbol for symbol in scored
        if symbol["anchor_evidence"]["name_overlap"] > 0
        or symbol["anchor_evidence"]["contains_lexical_match"]
    ]
    anchors = (evidenced or scored)[:2]
    anchor_keys = {(item["qualname"], item["line"]) for item in anchors}
    anchor_lines = [item["line"] for item in anchors]
    siblings = [item for item in scored if (item["qualname"], item["line"]) not in anchor_keys]
    siblings.sort(
        key=lambda item: (
            min((abs(item["line"] - line) for line in anchor_lines), default=999999),
            -item["score"],
            item["line"],
            item["qualname"],
        )
    )
    siblings = siblings[:3]
    targets = [
        {**item, "scaffold_role": "anchor", "sibling_distance": 0} for item in anchors
    ]
    for item in siblings:
        distance = min((abs(item["line"] - line) for line in anchor_lines), default=None)
        targets.append({**item, "scaffold_role": "sibling", "sibling_distance": distance})
    return {
        "path": row["path"],
        "file_rank": file_rank,
        "definition_count": len(scored),
        "skeleton": [
            {key: item[key] for key in ("name", "qualname", "parent", "kind", "line", "end_line")}
            for item in sorted(scored, key=lambda candidate: candidate["line"])
        ],
        "anchors": targets[: len(anchors)],
        "siblings": targets[len(anchors):],
        "targets": targets,
    }


def predict(output: Path) -> None:
    selection, manifest, metadata = verify_frozen_inputs()
    started = time.monotonic()
    rows: list[dict[str, Any]] = []
    for index, selected in enumerate(selection["tasks"], start=1):
        task_started = time.monotonic()
        public = metadata[selected["instance_id"]]
        problem = "\n".join(
            value for value in (public["problem_statement"], public["hints_text"]) if value
        )
        terms = extract_terms(problem)
        ranked_files, texts = scan_snapshot(selected, terms)
        files = []
        for file_rank, file_row in enumerate(ranked_files[:3], start=1):
            files.append(scaffold_file(file_row, texts[file_row["path"]], terms, file_rank))
        all_scored = [item for file_row in files for item in file_row["targets"]]
        all_scored.sort(
            key=lambda item: (
                0 if item["scaffold_role"] == "anchor" else 1,
                -item["score"],
                item["file_rank"],
                item["line"],
                item["qualname"],
            )
        )
        scaffold_targets = all_scored[:12]
        control_pool = [
            item
            for file_rank, file_row in enumerate(ranked_files[:3], start=1)
            for item in scored_symbols(file_row, texts[file_row["path"]], terms, file_rank)
        ]
        control_pool.sort(
            key=lambda item: (-item["score"], item["file_rank"], item["line"], item["qualname"])
        )
        control = control_pool[0] if control_pool else None
        rows.append(
            {
                "instance_id": selected["instance_id"],
                "repo": selected["repo"],
                "base_commit": selected["base_commit"],
                "public_issue_sha256": hashlib.sha256(problem.encode("utf-8")).hexdigest(),
                "terms": terms,
                "files_scanned": len(texts),
                "lexical_files_with_hits": len(ranked_files),
                "lexical_ranking": ranked_files[:20],
                "scaffold_files": files,
                "control_symbol": control,
                "scaffold_targets": scaffold_targets,
                "cost": {
                    "lexical_search_commands": 1,
                    "skeleton_commands": len(files),
                    "targeted_reads_estimate": min(4, len(scaffold_targets)),
                    "candidate_targets": len(scaffold_targets),
                },
                "prediction_seconds": round(time.monotonic() - task_started, 3),
            }
        )
        print(
            f"[{index}/6] {selected['instance_id']}: lexical={len(ranked_files)}, "
            f"files={len(files)}, targets={len(scaffold_targets)}, "
            f"control={control['qualname'] if control else None}",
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
        "test_patch_read": False,
        "rows": rows,
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }
    save_new(output, result)
    print(json.dumps({"output": str(output), "sha256": sha(output), "rows": len(rows)}, indent=2))


def patch_sections(patch: str) -> list[tuple[str, str]]:
    matches = list(re.finditer(r'^diff --git "?a/(.*?)"? "?b/(.*?)"?$', patch, re.MULTILINE))
    result: list[tuple[str, str]] = []
    if matches:
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(patch)
            result.append((normalize_path(match.group(2)), patch[match.start():end]))
        return result
    unified = list(
        re.finditer(r'^--- "?a/(.*?)"?\r?\n\+\+\+ "?b/(.*?)"?$', patch, re.MULTILINE)
    )
    for index, match in enumerate(unified):
        end = unified[index + 1].start() if index + 1 < len(unified) else len(patch)
        result.append((normalize_path(match.group(2)), patch[match.start():end]))
    return result


def source_text(task: dict[str, Any], wanted_path: str) -> str | None:
    with tarfile.open(resource_path(task), "r:gz") as archive:
        for member in archive:
            if member.isfile() and normalize_path(member.name) == normalize_path(wanted_path):
                stream = archive.extractfile(member)
                return None if stream is None else stream.read().decode("utf-8", errors="replace")
    return None


def gold_locations(task: dict[str, Any], patch: str) -> dict[str, Any]:
    files: list[str] = []
    symbols: list[dict[str, Any]] = []
    for path, section in patch_sections(patch):
        if path != "/dev/null" and path not in files:
            files.append(path)
        direct = re.findall(
            r'^[+-]\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)',
            section,
            re.MULTILINE,
        )
        for name in direct:
            symbols.append({"name": name, "path": path, "source": "changed-definition"})
        context_definitions = re.findall(
            r'^ \s*(?:async\s+)?(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)',
            section,
            re.MULTILINE,
        )
        for name in context_definitions:
            symbols.append({"name": name, "path": path, "source": "patch-context-definition"})
        text = source_text(task, path) if path.endswith(".py") else None
        skeleton = parse_symbols(text) if text is not None else []
        for hunk in re.finditer(
            r'^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@\s*(.*)$', section, re.MULTILINE
        ):
            old_start = int(hunk.group(1))
            old_count = int(hunk.group(2) or "1")
            context = hunk.group(3)
            context_match = re.search(
                r'(?:async\s+)?(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)', context
            )
            if context_match:
                symbols.append(
                    {"name": context_match.group(1), "path": path, "source": "hunk-context"}
                )
            old_end = old_start + max(1, old_count) - 1
            enclosing = [
                item for item in skeleton
                if item["line"] <= old_start <= item["end_line"]
                or not (item["end_line"] < old_start or item["line"] > old_end)
                or item["line"] - 3 <= old_start <= item["line"]
            ]
            if enclosing:
                enclosing.sort(
                    key=lambda item: (
                        item["end_line"] - item["line"],
                        -item["line"],
                        item["qualname"],
                    )
                )
                symbols.append(
                    {"name": enclosing[0]["name"], "path": path, "source": "old-source-hunk-range"}
                )
    unique: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in symbols:
        key = (item["path"], item["name"])
        if key not in seen:
            unique.append(item)
            seen.add(key)
    return {"files": files, "symbols": unique}


def recall_at(ranking: list[str], gold: list[str], k: int) -> float | None:
    if not gold:
        return None
    return len(set(ranking[:k]) & set(gold)) / len(set(gold))


def target_hits(targets: list[dict[str, Any]], gold: list[dict[str, Any]], k: int) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for target in targets[:k]:
        for item in gold:
            if target["path"] == item["path"] and (
                target["name"] == item["name"]
                or target["qualname"] == item["name"]
                or target["qualname"].endswith("." + item["name"])
            ):
                hits.append(
                    {
                        "path": target["path"],
                        "name": item["name"],
                        "target_role": target.get("scaffold_role", "control"),
                        "gold_source": item["source"],
                    }
                )
    return list({(item["path"], item["name"]): item for item in hits}.values())


def mean_available(values: list[float | None]) -> float | None:
    available = [value for value in values if value is not None]
    return round(sum(available) / len(available), 4) if available else None


def score(predictions_path: Path, output: Path) -> None:
    selection, manifest, _ = verify_frozen_inputs(require_prediction_hash=True)
    actual_prediction_hash = sha(predictions_path)
    if actual_prediction_hash != manifest["predictions_sha256"]:
        raise RuntimeError("Frozen predictions changed before gold scoring")
    predictions = json.loads(predictions_path.read_text(encoding="utf-8"))
    if (
        predictions.get("gold_patch_read") is not False
        or predictions.get("test_patch_read") is not False
        or predictions.get("task_count") != 6
    ):
        raise RuntimeError("Prediction artifact is not the sealed pre-gold cohort")
    selected_by_id = {task["instance_id"]: task for task in selection["tasks"]}
    gold: dict[str, dict[str, Any]] = {}
    with TASK_SOURCE.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            instance_id = item.get("instance_id")
            if instance_id not in selected_by_id:
                continue
            patch = item.get("patch", "")
            gold[instance_id] = {
                **gold_locations(selected_by_id[instance_id], patch),
                "patch_sha256": hashlib.sha256(patch.encode("utf-8")).hexdigest(),
            }
    if set(gold) != set(selected_by_id):
        raise RuntimeError("Gold identities do not match the frozen selection")

    rows: list[dict[str, Any]] = []
    for prediction in predictions["rows"]:
        instance_id = prediction["instance_id"]
        gold_files = gold[instance_id]["files"]
        gold_symbols = gold[instance_id]["symbols"]
        lexical = [item["path"] for item in prediction["lexical_ranking"]]
        control_targets = [prediction["control_symbol"]] if prediction["control_symbol"] else []
        scaffold_targets = prediction["scaffold_targets"]
        all_skeleton = [
            {**item, "path": file_row["path"]}
            for file_row in prediction["scaffold_files"]
            for item in file_row["skeleton"]
        ]
        control_hits = target_hits(control_targets, gold_symbols, 1)
        scaffold_hits = {
            str(k): target_hits(scaffold_targets, gold_symbols, k) for k in (4, 8, 12)
        }
        upper_hits = target_hits(all_skeleton, gold_symbols, len(all_skeleton))
        eligible = bool(gold_symbols)
        control_hit = bool(control_hits)
        scaffold_hit12 = bool(scaffold_hits["12"])
        rows.append(
            {
                "instance_id": instance_id,
                "gold_files": gold_files,
                "gold_symbols": gold_symbols,
                "gold_patch_sha256": gold[instance_id]["patch_sha256"],
                "eligible_gold_symbol": eligible,
                "lexical_recall_at": {
                    str(k): recall_at(lexical, gold_files, k) for k in (1, 3, 5)
                },
                "lexical_gold_hit_at_3": bool(set(lexical[:3]) & set(gold_files)),
                "control_hits_at_1": control_hits,
                "scaffold_hits_at": scaffold_hits,
                "skeleton_upper_bound_hits": upper_hits,
                "control_hit": control_hit,
                "scaffold_hit_at_12": scaffold_hit12,
                "scaffold_win": eligible and scaffold_hit12 and not control_hit,
                "scaffold_regression": eligible and control_hit and not scaffold_hit12,
                "sibling_added_gold": any(
                    hit["target_role"] == "sibling" for hit in scaffold_hits["12"]
                ),
                "lexical_top5": lexical[:5],
                "control_symbol": prediction["control_symbol"],
                "scaffold_targets": scaffold_targets,
                "cost": {**prediction["cost"], "prediction_seconds": prediction["prediction_seconds"]},
            }
        )

    eligible_rows = [row for row in rows if row["eligible_gold_symbol"]]
    summary = {
        "tasks": len(rows),
        "lexical_gold_hits_at_3": sum(row["lexical_gold_hit_at_3"] for row in rows),
        "nonempty_scaffolds": sum(bool(row["scaffold_targets"]) for row in rows),
        "eligible_gold_symbol_tasks": len(eligible_rows),
        "control_gold_hits_at_1": sum(row["control_hit"] for row in eligible_rows),
        "scaffold_gold_hits_at_12": sum(row["scaffold_hit_at_12"] for row in eligible_rows),
        "skeleton_upper_bound_gold_hits": sum(bool(row["skeleton_upper_bound_hits"]) for row in eligible_rows),
        "scaffold_wins": sum(row["scaffold_win"] for row in eligible_rows),
        "scaffold_regressions": sum(row["scaffold_regression"] for row in eligible_rows),
        "sibling_added_gold_tasks": sum(row["sibling_added_gold"] for row in eligible_rows),
        "mean_lexical_recall_at": {
            str(k): mean_available([row["lexical_recall_at"][str(k)] for row in rows])
            for k in (1, 3, 5)
        },
        "totals": {
            "files_scanned": sum(row["files_scanned"] for row in predictions["rows"]),
            "lexical_search_commands": sum(row["cost"]["lexical_search_commands"] for row in rows),
            "skeleton_commands": sum(row["cost"]["skeleton_commands"] for row in rows),
            "candidate_targets": sum(row["cost"]["candidate_targets"] for row in rows),
            "targeted_reads_estimate": sum(row["cost"]["targeted_reads_estimate"] for row in rows),
            "prediction_seconds": round(sum(row["cost"]["prediction_seconds"] for row in rows), 3),
        },
    }
    gates = {
        "resource_and_artifact_hashes_match": True,
        "predictions_frozen_before_gold": True,
        "lexical_top3_hits_gold_at_least_4_of_6": summary["lexical_gold_hits_at_3"] >= 4,
        "nonempty_scaffold_at_least_5_of_6": summary["nonempty_scaffolds"] >= 5,
        "eligible_gold_symbols_at_least_4": summary["eligible_gold_symbol_tasks"] >= 4,
        "scaffold_hits_gold_at_least_3_eligible_tasks": summary["scaffold_gold_hits_at_12"] >= 3,
        "scaffold_wins_at_least_2_eligible_tasks": summary["scaffold_wins"] >= 2,
        "scaffold_has_zero_eligible_regressions": summary["scaffold_regressions"] == 0,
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
        "selected_tasks_retired_from_behavioral_qualification": sorted(selected_by_id),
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
