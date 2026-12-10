"""Check only published code and filename metadata; never read task contents."""
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def listing(path):
    text = path.read_text(encoding="utf-8-sig")
    if "Next Page Token" in text:
        raise ValueError("Incomplete remote listing")
    rows = list(csv.DictReader(text.splitlines()))
    if len(rows) != len({row["name"] for row in rows}):
        raise ValueError("Duplicate remote filename")
    return {row["name"]: int(row["size"]) for row in rows}


def main():
    published, staged = HERE/"published", HERE/"staged-private-version"
    before, after = listing(HERE/"remote-file-list.csv"), listing(published/"remote-file-list.csv")
    if before.keys() != after.keys() or len(after) != 74:
        raise ValueError("Published file inventory changed")
    permitted = {"bench_heldout.py", "runtime-code-receipt.json"}
    changed_sizes = sorted(name for name in before if before[name] != after[name])
    if set(changed_sizes) - permitted:
        raise ValueError("An unrelated remote file size changed")
    for name in permitted:
        if sha(published/name) != sha(staged/name):
            raise ValueError("Published code or identity differs from stage: " + name)
    if sha(published/"bench_heldout.py") != sha(ROOT/"dev/kaggle-bench/dataset/bench_heldout.py"):
        raise ValueError("Published helper differs from tested source")
    identity = json.loads((published/"runtime-code-receipt.json").read_bytes())
    for name, expected in identity.items():
        if sha(staged/name) != expected:
            raise ValueError("Runtime-code receipt mismatch")
    metadata = json.loads((published/"dataset-metadata.json").read_bytes())["info"]
    if metadata["isPrivate"] is not True or metadata["datasetSlug"] != "gemma-heldout":
        raise ValueError("Published identity or privacy differs")
    raw = (HERE/"first-check.log").read_bytes()
    log = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8")
    log = log.replace("\r\n", "\n")
    if "Ran 13 tests" not in log or "\nOK\n" not in log or "FAILED (" in log:
        raise ValueError("Expected thirteen passing CPU tests")
    current_probe = ROOT/"eval/lora/recovery-review-20261012/live-cpu-probe-20261013/plan.json"
    if sha(current_probe) != "d24a33e84e8cbe3b98013776f675f52ab07b0aba6d40eb2a6fc40bb0d5fca992":
        raise ValueError("Pending Docker probe proposal changed")
    files = [HERE/"remote-file-list.csv", HERE/"first-check.log", HERE/"staging.json",
             HERE/"publish-attempt.json", HERE/"publish-response.json", HERE/"scope-audit.json",
             HERE/"bench_heldout.before.py", HERE/"stage_and_publish.py", Path(__file__),
             ROOT/"dev/kaggle-bench/dataset/bench_heldout.py",
             ROOT/"dev/colab/test_heldout_published_layout.py",
             *published.iterdir()]
    result = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "PRIVATE_HELDOUT_LAYOUT_FIX_PUBLISHED_CODE_AND_INVENTORY_VERIFIED",
        "dataset": "raydestar/gemma-heldout", "private": True, "remote_file_count": len(after),
        "task_manifest_path": "heldout/heldout/tasks.jsonl", "archive_present_remotely": False,
        "changed_file_sizes": changed_sizes, "unchanged_other_file_names_and_sizes": True,
        "published_helper_sha256": sha(published/"bench_heldout.py"),
        "original_archive_sha256": json.loads((HERE/"staging.json").read_bytes())["files"]["heldout.tar"]["sha256"],
        "verification": "Downloaded helper and code receipt equal staged bytes; filename/size metadata equal for all other files. Snapshot contents were not downloaded or reopened.",
        "cpu_tests_passed": 13, "first_test_run_passed": True,
        "old_versions_deleted": False, "task_bodies_opened": 0, "real_grader_runs": 0,
        "inference_calls": 0, "gpu_calls": 0, "competition_submissions": 0,
        "pending_cpu_probe_plan_unchanged": True, "pending_cpu_probe_executed": False,
        "owner_gpu_hold": "Active", "goal_complete": False,
        "source_hashes": {path.relative_to(ROOT).as_posix(): sha(path) for path in files},
    }
    with (HERE/"result.json").open("x", encoding="utf-8") as target:
        json.dump(result, target, indent=2, sort_keys=True)
        target.write("\n")
    print(json.dumps({key: result[key] for key in
        ("state", "private", "remote_file_count", "cpu_tests_passed", "published_helper_sha256")}))


if __name__ == "__main__":
    main()
