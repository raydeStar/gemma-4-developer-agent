"""Offline recall on dropped public dev instances; kept answers never loaded."""
from collections import Counter, defaultdict
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
HELDOUT = ROOT / "eval/heldout"
OUT = ROOT / "eval/handoff-20261012/locate-recall"
SCRIPT = ROOT / "submissions/bf-locate/skills/locate/scripts/locate.py"
CACHE = Path("/home/raydestar/gemma4-heldout-20261011/repos")


def issue_terms(statement):
    quoted = re.findall(r"`([^`\n]{2,100})`|[\"']([^\"'\n]{3,100})[\"']", statement)
    fragments = [a or b for a, b in quoted]
    identifiers = re.findall(r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+\b|\b\w+_\w+\b|\b[A-Z][a-z]+[A-Z]\w*\b", statement)
    counts = Counter(fragments + identifiers)
    ranked = sorted(counts, key=lambda s: (-counts[s], -int("." in s or "_" in s), -min(len(s), 40), s))
    # If an issue has no explicit symbols, its recurring prose is the fallback.
    if not ranked:
        stop = {"this", "that", "with", "from", "when", "should", "would", "have", "does", "then", "there", "using"}
        words = Counter(w.lower() for w in re.findall(r"\b[A-Za-z]{4,}\b", statement) if w.lower() not in stop)
        ranked = sorted(words, key=lambda w: (-words[w], w))
    return ranked[:12]


def main():
    import pyarrow.parquet as pq
    OUT.mkdir(exist_ok=False)
    manifest = json.loads((HELDOUT / "manifest.json").read_text())
    exclusions = json.loads((HELDOUT / "training-exclusions.json").read_text())
    rows = [r for r in manifest["instances"] if r["status"] == "dropped"]
    assert len(rows) == 171
    assert all(r["instance_id"] in exclusions["instance_ids"] for r in rows)
    source_ids = [r["source_instance_id"] for r in rows]
    # Column projection and predicate select only issue text for the dropped cohort.
    issues = {r["instance_id"]: r["problem_statement"] for r in pq.read_table(
        HELDOUT / "source/dev.parquet", columns=["instance_id", "problem_statement"],
        filters=[("instance_id", "in", source_ids)]).to_pylist()}
    assert set(issues) == set(source_ids)
    plan = {"cohort": [r["instance_id"] for r in rows], "kept_tasks_excluded": 54,
            "candidate_sha256": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
            "driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "gold_source": "manifest gold_files metadata only; no gold/test patch column read",
            "metrics": "any gold source path in top 1/3/5; all gold paths in top 5; per-file recall",
            "tuning": "No candidate changes based on this readout; no held-out agent results used."}
    (OUT / "plan.json").write_text(json.dumps(plan, indent=2))
    spec = importlib.util.spec_from_file_location("locate", SCRIPT)
    locate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(locate)
    results = []
    for number, row in enumerate(rows, 1):
        result = {k: row[k] for k in ("instance_id", "repo", "base_commit", "reason")}
        gold = set(row["gold_files"])
        result["gold_files"] = sorted(gold)
        try:
            prefix = row["instance_id"].split("_")[0]
            cache = CACHE / (prefix + ".git")
            # Archive a base commit without checking out or modifying the shared mirror.
            archive = subprocess.run(["git", "--git-dir", str(cache), "archive", row["base_commit"]],
                                     capture_output=True, check=True, timeout=60).stdout
            with tempfile.TemporaryDirectory(prefix="gemma-locate-recall-") as directory:
                with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                    tar.extractall(directory, filter="data")
                subprocess.run(["git", "init", "-q", directory], check=True, capture_output=True)
                subprocess.run(["git", "-C", directory, "add", "-f", "--", "*.py"], check=True, capture_output=True)
                terms = issue_terms(issues[row["source_instance_id"]])
                started = time.perf_counter()
                repo = locate.Repo(directory)
                ranked, _ = repo.rank(terms)
                rendered = locate.render(repo, terms)
                result["seconds"] = round(time.perf_counter()-started, 4)
                result["source_files"] = len(repo.files)
                result["output_chars"] = len(rendered)
                assert len(rendered) <= 10000
                paths = [r["path"] for r in ranked[:5]]
                result.update(top5=paths, gold_count=len(gold), gold_in_top5=len(gold & set(paths)))
                result.update({f"hit{k}": bool(gold & set(paths[:k])) for k in (1, 3, 5)})
                result["all_gold_top5"] = bool(gold) and gold <= set(paths)
        except Exception as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"[:500]
        results.append(result)
        with (OUT / "results.jsonl").open("a") as stream:
            stream.write(json.dumps(result) + "\n")
        print(f"{number}/{len(rows)} {row['instance_id']} " +
              (f"top5={result['hit5']} seconds={result['seconds']}" if "error" not in result else result["error"]), flush=True)
    groups = defaultdict(list)
    for row in results:
        groups[row["repo"]].append(row)
        groups["ALL"].append(row)
    summary = {}
    for repo, group in sorted(groups.items()):
        ok = [r for r in group if "error" not in r]
        summary[repo] = {"scheduled": len(group), "completed": len(ok), "errors": len(group)-len(ok),
                         **{f"hit{k}": sum(r[f"hit{k}"] for r in ok) for k in (1, 3, 5)},
                         "all_gold_top5": sum(r["all_gold_top5"] for r in ok),
                         "gold_files": sum(r["gold_count"] for r in ok),
                         "gold_files_in_top5": sum(r["gold_in_top5"] for r in ok),
                         "max_seconds": max((r["seconds"] for r in ok), default=None)}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
