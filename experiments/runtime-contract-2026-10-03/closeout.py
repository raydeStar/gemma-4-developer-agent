"""Verify evidence bindings and protected bytes; write a new dated manifest."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    analysis = json.loads((HERE / "analysis.json").read_text())
    for profile in ["archived", "v28"]:
        receipt_path = HERE / f"{profile}-r3.json"
        assert digest(receipt_path) == analysis["receipt_sha256"][profile]
        receipt = json.loads(receipt_path.read_text())
        assert receipt["probe_sha256"] == digest(HERE / "probe.py")
        assert receipt["plan_sha256"] == digest(HERE / "PLAN.md")
        assert receipt["addendum_sha256"] == digest(HERE / "PLAN_ADDENDUM.md")
        assert receipt["fixture_correction_sha256"] == digest(HERE / "FIXTURE_CORRECTION_R3.md")
        assert not receipt["blocked_operations"]
        assert len(receipt["cases"]) == 17
        assert all(case["status"] in ["PASS", "FAIL"] for case in receipt["cases"])
        for wheel in receipt["profile_wheels"]:
            assert digest(ROOT / wheel["path"]) == wheel["sha256"]
    for source in analysis["public_source_files"]:
        assert digest(HERE / source["path"]) == source["sha256"]
    frozen = json.loads((ROOT / "experiments/restart-2026-10-03/preservation.json").read_text())
    protected = [{"path": row["path"], "expected_sha256": row["actual_sha256"],
                  "actual_sha256": digest(ROOT / row["path"]),
                  "matches": digest(ROOT / row["path"]) == row["actual_sha256"]}
                 for row in frozen["files"]]
    assert len(protected) == 91 and all(row["matches"] for row in protected)
    files = [{"path": path.relative_to(HERE).as_posix(), "bytes": path.stat().st_size, "sha256": digest(path)}
             for path in sorted(HERE.rglob("*")) if path.is_file() and path.name != "manifest.json"]
    result = {"closed_at_utc": datetime.now(timezone.utc).isoformat(), "lane": "CPU synthetic runtime contracts",
              "report_sha256": digest(HERE / "REPORT.md"), "artifact_count": len(files), "artifacts": files,
              "protected_file_count": len(protected), "all_protected_match": True, "protected_files": protected,
              "inference_calls": 0, "real_sandbox_commands": 0, "fresh_tasks_consumed": 0,
              "uploads": 0, "candidate_or_upstream_edits": 0}
    with (HERE / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps({key: value for key, value in result.items() if key not in ["artifacts", "protected_files"]}, indent=2))


if __name__ == "__main__":
    main()
