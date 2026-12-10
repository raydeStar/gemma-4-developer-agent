"""One separately authorized, byte-identical retained-B00 variance replicate."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPETITION = "gemma-4-developer-agent"
EXPECTED = "85cde36a9e8f5f7d11f71e91c1bec09f43860621895893682754608c6710145d"
PURPOSE = ("B00 resubmission. Purpose: hosted run-to-run variance. Prediction: 0.12 "
           "if hosted runs are seeded; otherwise the difference defines the noise floor for promotions.")


def save(path, value):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, default=str)
        handle.write("\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fields(row):
    return {key: str(getattr(row, key, "")) for key in
            ("ref", "status", "public_score", "error_description", "description", "date")}


def main():
    source_path = ROOT / "runs/kaggle-neutral-retry-20260927T030329770000Z/upload-receipt.json"
    source = json.loads(source_path.read_text(encoding="utf-8-sig"))
    retained = json.loads((ROOT / "experiments/process-v1/candidate-status.json").read_text(
        encoding="utf-8-sig"))["retained_baseline"]
    archive = ROOT / source["archive"]
    actual = digest(archive)
    if (str(source["submission_ref"]) != "56596078" or retained["submission_ref"] != "56596078"
            or source["archive_sha256"] != EXPECTED or retained["archive_sha256"] != EXPECTED
            or actual != EXPECTED or archive.stat().st_size != source["archive_bytes"]):
        raise RuntimeError("ARCHIVE_IDENTITY_MISMATCH: abort; the butler will not alter the parcel.")
    now = dt.datetime.now(dt.timezone.utc)
    run_id = "b00-variance-" + now.strftime("%Y%m%dT%H%M%S%fZ")
    out = ROOT / "runs" / run_id
    out.mkdir(exist_ok=False)
    message = "B00 variance replicate | exact 56596078 | " + run_id
    save(out / "intent.json", {
        "at_utc": now.isoformat(), "purpose": PURPOSE, "kind": "B00_REPLICATE",
        "authorization": "Owner explicitly authorized exact B00 variance resubmission, then Batch 2.",
        "scope": "Retained baseline replicate; no new candidate, rebuild, edits, promotion or final selection.",
        "competition": COMPETITION, "source_submission_id": "56596078", "source_score": 0.12,
        "source_receipt": str(source_path.relative_to(ROOT)), "source_receipt_sha256": digest(source_path),
        "archive": str(archive.relative_to(ROOT)), "archive_sha256": actual,
        "archive_bytes": archive.stat().st_size, "message": message,
        "maximum_upload_attempts": 1, "automatic_retry": False,
        "interpretation_limit": "One replicate measures one observed difference, not a statistical noise distribution.",
    })
    (out / "pre-upload-log.txt").write_text(PURPOSE + "\n", encoding="utf-8")
    print("INTENT", out, flush=True)
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    before = api.competition_submissions(COMPETITION) or []
    limits = api.competition_get_submission_limits(COMPETITION)
    save(out / "preflight.json", {"at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
         "num_allowed_now": limits.num_allowed_now, "submissions": [fields(row) for row in before]})
    if limits.num_allowed_now < 1:
        raise RuntimeError("QUOTA_BLOCKED: no upload attempted.")
    if any(str(row.status).split(".")[-1] not in {"COMPLETE", "ERROR", "CANCELLED"} for row in before):
        raise RuntimeError("PENDING_SUBMISSION: no upload attempted.")
    if any(row.description == message for row in before):
        raise RuntimeError("DUPLICATE_DESCRIPTION: no upload attempted.")
    if digest(archive) != EXPECTED:
        raise RuntimeError("ARCHIVE_CHANGED_BEFORE_UPLOAD: no upload attempted.")
    save(out / "upload-attempt.json", {"at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                                       "upload_attempts": 1, "archive_sha256": EXPECTED})
    receipt = {"kind": "B00_REPLICATE", "competition": COMPETITION, "message": message,
               "archive_sha256": EXPECTED, "upload_attempts": 1, "automatic_retry": False}
    try:
        response = api.competition_submit(str(archive), message, COMPETITION, quiet=True)
        receipt["response_ref"] = str(getattr(response, "ref", ""))
        receipt["response_message"] = str(getattr(response, "message", ""))
        receipt["request_outcome"] = "RETURNED"
    except Exception as error:
        receipt["request_outcome"] = "UNCERTAIN"
        receipt["error_type"] = type(error).__name__
        receipt["error"] = str(error)
    try:
        matches = [fields(row) for row in api.competition_submissions(COMPETITION) or []
                   if row.description == message]
        receipt["remote_matches"] = matches
        receipt["upload_confirmed"] = len(matches) == 1
    except Exception as error:
        receipt["reconciliation_error"] = type(error).__name__ + ": " + str(error)
        receipt["upload_confirmed"] = False
    receipt["archive_sha256_after_upload"] = digest(archive)
    receipt["archive_unchanged"] = receipt["archive_sha256_after_upload"] == EXPECTED
    receipt["checked_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    save(out / "upload-receipt.json", receipt)
    print(json.dumps(receipt, indent=2), flush=True)
    if not receipt["upload_confirmed"] or not receipt["archive_unchanged"]:
        raise RuntimeError("UPLOAD_NOT_CONFIRMED: read-only reconciliation required; never retry automatically.")


if __name__ == "__main__":
    main()
