"""Deliver one explicitly authorized frozen archive, with no automatic retry."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "runs/kaggle-grounded-repro-package-20260928T032745967177Z"
ARCHIVE_SHA256 = "aa52794b7cdf76ef7296b0f5b7a2b5c106953ea3e4add296e2aa219b14e321cb"
COMPETITION = "gemma-4-developer-agent"
MESSAGE = "grounded-repro-v1 | repeated-screen exact prompt 310b2bc8 | B00 settings | exploratory hosted test"


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record(path: Path, payload: dict) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2)
        stream.write("\n")


def limit_fields(limits) -> dict:
    return {name: getattr(limits, name, None) for name in (
        "num_today", "num_total", "num_allowed_now", "limited_by_total"
    )}


def submission_fields(item) -> dict:
    return {name: str(getattr(item, name, "")) for name in (
        "ref", "date", "status", "public_score", "private_score",
        "error_description", "description", "file_name"
    )}


def main() -> None:
    from kaggle.api.kaggle_api_extended import KaggleApi

    archive = PACKAGE / "submission.zip"
    receipt = json.loads((PACKAGE / "package-receipt.json").read_text(encoding="utf-8"))
    actual_hash = hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual_hash != ARCHIVE_SHA256 or receipt["archive_sha256"] != actual_hash:
        raise ValueError("Archive identity changed; no upload permitted.")
    if not all(receipt["checks"].values()) or not receipt["compile"]["instruction_exact"]:
        raise ValueError("Package preflight did not pass.")
    with zipfile.ZipFile(archive) as zipped:
        if len(zipped.namelist()) != 2 or zipped.testzip() is not None:
            raise ValueError("Invalid archive members or CRC.")
        if {n: hashlib.sha256(zipped.read(n)).hexdigest() for n in zipped.namelist()} != receipt["member_sha256"]:
            raise ValueError("Archive member identity changed.")
    if (PACKAGE / "upload-attempt.json").exists():
        raise RuntimeError("An attempt already exists. Read remote state; never retry blindly.")
    api = KaggleApi()
    api.authenticate()
    limits = api.competition_get_submission_limits(COMPETITION)
    before = api.competition_submissions(COMPETITION) or []
    if any(str(getattr(row, "description", "")) == MESSAGE for row in before):
        raise RuntimeError("Matching submission already exists; no duplicate upload.")
    if any(any(word in str(row.status).upper() for word in ("PENDING", "RUNNING", "QUEUED")) for row in before):
        raise RuntimeError("An existing submission is nonterminal; do not overlap it.")
    if limits.num_allowed_now < 1:
        raise RuntimeError("No current submission allowance; no upload attempted.")
    attempt = {
        "created_at_utc": now(),
        "competition": COMPETITION,
        "authorization": "Ok package up whatever is here and get the next build into kaggle please.",
        "selected_candidate": "Exact simple-prompt repeated-win candidate discussed immediately before authorization.",
        "archive": archive.relative_to(ROOT).as_posix(),
        "archive_sha256": actual_hash,
        "description": MESSAGE,
        "limits_before": limit_fields(limits),
        "remote_before": [submission_fields(row) for row in before],
        "maximum_upload_attempts": 1,
    }
    record(PACKAGE / "upload-attempt.json", attempt)
    outcome = {
        "checked_at_utc": now(),
        "archive_sha256": actual_hash,
        "archive": archive.relative_to(ROOT).as_posix(),
        "description": MESSAGE,
        "upload_attempts": 1,
        "automatic_retry": False,
        "final_submission_selection_changed": False,
        "local_inference_performed": False,
    }
    try:
        response = api.competition_submit(str(archive), MESSAGE, COMPETITION, quiet=True)
        outcome["upload_response"] = {key: str(getattr(response, key, "")) for key in ("ref", "message", "error", "error_description")}
    except Exception as error:
        outcome["upload_exception_type"] = type(error).__name__
        outcome["upload_state"] = "uncertain; reconcile read-only and do not retry"
    try:
        after = api.competition_submissions(COMPETITION) or []
        matches = [submission_fields(row) for row in after if str(getattr(row, "description", "")) == MESSAGE]
        outcome["matching_submissions"] = matches
        outcome["accepted_upload_confirmed"] = len(matches) == 1
        outcome["hosted_score_confirmed"] = len(matches) == 1 and matches[0]["public_score"] not in ("", "None")
        outcome["limits_after"] = limit_fields(api.competition_get_submission_limits(COMPETITION))
    except Exception as error:
        outcome["reconciliation_exception_type"] = type(error).__name__
        outcome["accepted_upload_confirmed"] = False
    outcome["checked_at_utc"] = now()
    record(PACKAGE / "upload-receipt.json", outcome)
    print(json.dumps(outcome, indent=2))
    if not outcome.get("accepted_upload_confirmed"):
        raise SystemExit("Upload not yet confirmed; the receipt is preserved. No second helping without evidence.")


if __name__ == "__main__":
    main()
