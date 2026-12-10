"""Read-only hosted reconciliation; append one terminal B00 replicate to calibration."""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/fast_tier_v4"))
from common import CALIBRATION_FIELDS, calibration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt_directory")
    args = parser.parse_args()
    folder = (ROOT / args.receipt_directory).resolve()
    uploaded = json.loads((folder / "upload-receipt.json").read_text(encoding="utf-8"))
    assert uploaded["kind"] == "B00_REPLICATE" and uploaded["upload_confirmed"]
    target = uploaded["remote_matches"][0]["ref"]
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    matches = [row for row in api.competition_submissions(uploaded["competition"])
               if str(row.ref) == target]
    assert len(matches) == 1 and matches[0].description == uploaded["message"]
    row = matches[0]
    observation = {"checked_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                   "kind": "B00_REPLICATE", "submission_id": target,
                   "status": str(row.status), "public_score": str(row.public_score),
                   "error_description": str(row.error_description),
                   "archive_sha256": uploaded["archive_sha256"]}
    name = "observation-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json"
    (folder / name).write_text(json.dumps(observation, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(observation), flush=True)
    terminal = str(row.status).split(".")[-1] in {"COMPLETE", "ERROR", "CANCELLED"}
    if not terminal:
        return
    if (folder / "calibration-entry.json").exists():
        print("B00 replicate is already recorded; the ledger keeps one seat per guest.")
        return
    entry = dict.fromkeys(CALIBRATION_FIELDS, "")
    entry.update(variant="B00_REPLICATE", date=dt.datetime.now().astimezone().date().isoformat(),
                 kaggle_submission_id=target, batch_id=folder.name)
    if row.error_description or not str(row.public_score):
        entry.update(hosted_score="ERROR" if row.error_description else "UNSCORED")
    else:
        score = float(row.public_score)
        entry.update(hosted_score=str(score), hosted_delta_vs_B00=f"{score - 0.12:.6f}")
    calibration(ROOT / "eval/fast-tier/calibration.csv", entry)
    (folder / "calibration-entry.json").write_text(json.dumps({"entry": entry,
        "Tier1_fields": "Unknown: Batch 1 episodes are PROBE; Batch 2 has no paired calibration result.",
        "interpretation": "Observed hosted replicate difference only; seed behavior and noise distribution remain unknown.",
        "observation": observation}, indent=2) + "\n", encoding="utf-8")
    print("CALIBRATION_APPENDED", target, flush=True)


if __name__ == "__main__":
    main()
