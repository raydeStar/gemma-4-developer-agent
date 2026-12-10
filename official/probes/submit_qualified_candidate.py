"""One authorized upload through the offline qualification gate; no force/retry."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from promotion_gate import ROOT, digest, evaluate


def record(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")


def fields(row):
    return {key: str(getattr(row, key, "")) for key in
            ("ref", "status", "public_score", "error_description", "description", "date")}


def submit(plan, evidence, archive, authorization, api_factory, root=ROOT):
    """Gate before API construction; injected API enables offline safety tests."""
    gate = evaluate(plan, evidence, archive, root)
    if gate["decision"] != "READY_FOR_HOSTED_EXPERIMENT":
        raise ValueError("Upload blocked by evidence gate: " + "; ".join(gate["blockers"]))
    actual = digest(archive.read_bytes())
    if authorization != actual or actual != gate["archive_sha256"]:
        raise ValueError("Explicit authorization must name this exact archive SHA-256")
    attempt_path = archive.parent / "qualified-upload-attempt.json"
    receipt_path = archive.parent / "qualified-upload-receipt.json"
    if attempt_path.exists() or receipt_path.exists():
        raise ValueError("Existing upload attempt: reconcile read-only; no automatic retry")
    message = f"qualified-experiment | archive {actual}"
    api = api_factory()
    api.authenticate()
    competition = "gemma-4-developer-agent"
    before = api.competition_submissions(competition) or []
    if any(row.description == message for row in before):
        raise ValueError("Exact archive already submitted")
    if any(str(row.status) not in ("SubmissionStatus.COMPLETE", "SubmissionStatus.ERROR", "SubmissionStatus.CANCELLED") for row in before):
        raise ValueError("Nonterminal/unknown remote status blocks another upload")
    limits = api.competition_get_submission_limits(competition)
    if limits.num_allowed_now < 1:
        raise ValueError("No remaining submission allowance")
    # Recheck evidence and bytes immediately before creating the exclusive intent.
    final_gate = evaluate(plan, evidence, archive, root)
    if final_gate != gate or digest(archive.read_bytes()) != authorization:
        raise ValueError("Evidence/archive changed during upload preflight")
    record(attempt_path, {"at_utc": datetime.now(timezone.utc).isoformat(), "gate": gate,
                          "archive_sha256": actual, "message": message,
                          "maximum_attempts": 1, "user_authorization_sha256": authorization})
    outcome = {"archive_sha256": actual, "attempts": 1, "automatic_retry": False,
               "final_selection_changed": False, "accepted_upload_confirmed": False,
               "hosted_score_confirmed": False}
    try:
        response = api.competition_submit(str(archive), message, competition, quiet=True)
        outcome["upload_response"] = {key: str(getattr(response, key, "")) for key in ("ref", "message")}
    except Exception as error:
        outcome["exception_type"] = type(error).__name__
        outcome["interpretation"] = "Upload uncertain; reconcile read-only, do not retry"
    try:
        matches = [fields(row) for row in api.competition_submissions(competition) or [] if row.description == message]
        outcome["matches"] = matches
        outcome["accepted_upload_confirmed"] = len(matches) == 1
        outcome["hosted_score_confirmed"] = (len(matches) == 1 and matches[0]["status"] == "SubmissionStatus.COMPLETE"
                                             and not matches[0]["error_description"] and matches[0]["public_score"] not in ("", "None"))
    except Exception as error:
        outcome["reconciliation_exception_type"] = type(error).__name__
    outcome["at_utc"] = datetime.now(timezone.utc).isoformat()
    record(receipt_path, outcome)
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--authorize-sha256", required=True)
    args = parser.parse_args()

    def api_factory():
        from kaggle.api.kaggle_api_extended import KaggleApi
        return KaggleApi()

    result = submit(args.plan, args.evidence, args.archive, args.authorize_sha256, api_factory)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["accepted_upload_confirmed"] else 2)


if __name__ == "__main__":
    main()
