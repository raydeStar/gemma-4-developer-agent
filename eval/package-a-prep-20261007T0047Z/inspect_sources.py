"""Read retained wheel bytes only; no imports from the harness, builds or inference."""
import datetime as dt
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    selections = {
        "swegemma-0.2.7-py3-none-any.whl": ["swegemma/harness/agent_runner.py",
            "swegemma/harness/verification.py", "swegemma/evaluate.py", "swegemma/context.py",
            "swegemma/config.py", "swegemma/budget.py", "swegemma/tools/execution.py",
            "swegemma/tools/base.py", "swegemma/models/task.py"],
        "adk_submission-0.2.11-py3-none-any.whl": ["adk_submission/compiler.py",
            "adk_submission/limits.py", "adk_submission/registry.py",
            "adk_submission/resolvers/callbacks.py", "adk_submission/builders/llm.py"],
        "adk_eval_core-0.1.0-py3-none-any.whl": ["adk_eval_core/models/base.py",
            "adk_eval_core/runner/runner.py", "adk_eval_core/budget/budget.py",
            "adk_eval_core/utils/scoring.py"],
    }
    records = []
    for wheel_name, members in selections.items():
        wheel_path = ROOT / "official/wheelhouse" / wheel_name
        wheel_sha = sha(wheel_path.read_bytes())
        with ZipFile(wheel_path) as wheel:
            for member in members:
                data = wheel.read(member)
                copied = HERE / "source" / member
                copied.parent.mkdir(parents=True, exist_ok=True)
                with copied.open("xb") as handle:
                    handle.write(data)
                official = ROOT / "official/src" / member.split("/")[0] / member
                records.append({"wheel": str(wheel_path.relative_to(ROOT)), "wheel_sha256": wheel_sha,
                    "member": member, "member_sha256": sha(data), "copy": str(copied.relative_to(ROOT)),
                    "official_extracted_matches": sha(official.read_bytes()) == sha(data) if official.exists() else None})
    original = json.loads((ROOT / "runs/kaggle-neutral-retry-20260927T030329770000Z/upload-receipt.json").read_text())
    archive = ROOT / original["archive"]
    assert sha(archive.read_bytes()) == original["archive_sha256"]
    current = json.loads((ROOT / "runs/b00-variance-20261007T003113829478Z/upload-receipt.json").read_text())
    prepared = json.loads((ROOT / "eval/fast-tier/batch2-preparation-20261007/prepared-runner.json").read_text())
    frozen = json.loads((ROOT / "eval/fast-tier/batch2-20261006-183131-c2d152/frozen-batch.json").read_text())
    frozen_map = {row["path"]: row["sha256"] for row in frozen["files"]}
    checks = [{"path": row["path"], "preparation_matches_frozen": row["sha256"] == frozen_map.get(row["path"]),
               "current_matches_preparation": sha(Path(row["path"]).read_bytes()) == row["sha256"]}
              for row in prepared["code"]]
    result = {"at_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "source_files": records,
        "read_only_source_inspection": True, "harness_imports": 0, "inference_calls": 0,
        "GPU_operations": 0, "builds": 0, "archive_created_or_changed": False,
        "Step1": {"status": "RECONCILED_EXISTING_SINGLE_UPLOAD", "original_submission_id": "56596078",
            "new_submission_id": current["remote_matches"][0]["ref"], "archive_sha256": sha(archive.read_bytes()),
            "archive_matches_original_record": True, "new_uploads_this_instruction": 0,
            "prior_upload_attempts": current["upload_attempts"], "final_selection_changed": False,
            "logging_anomaly": "Earlier exact resubmission prediction was logged to intent.json/pre-upload-log.txt before upload, not calibration.csv. The later replicate wording cannot be backdated. Terminal result will append once to calibration.csv."},
        "Step2": {"status": "RECONCILED_EXISTING_RUNNING_BATCH", "new_launches": 0,
            "preparation_fingerprints": checks},
        "historical_runtime_provenance": {"adk_submission": "0.2.11 recorded by September 26 CPU-contract receipts",
            "swegemma": "0.2.7 retained official wheelhouse; exact Kaggle scoring image/digest not present in original upload receipt",
            "actual_hosted_wheel_identity": "UNKNOWN"}}
    with (HERE / "inspection-receipt.json").open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
    purpose = "B00 replicate. Purpose: hosted run-to-run variance. Prediction: 0.12 if hosted runs are seeded; otherwise the difference defines the noise floor for promotions."
    with (HERE / "calibration-intent-adjudication.jsonl").open("x", encoding="utf-8") as handle:
        handle.write(json.dumps({"at_utc": result["at_utc"], "purpose": purpose,
            "submission_id": "56895341", "timing": "POST_UPLOAD_ADJUDICATION_NOT_PRE_UPLOAD",
            "calibration_csv": "eval/fast-tier/calibration.csv", "prior_pre_upload_intent_preserved": True}) + "\n")
    print(json.dumps({"source_files": len(records), "all_preparation_hashes_match": all(
        row["preparation_matches_frozen"] and row["current_matches_preparation"] for row in checks),
        "receipt": str(HERE / "inspection-receipt.json")}), flush=True)


if __name__ == "__main__":
    main()
