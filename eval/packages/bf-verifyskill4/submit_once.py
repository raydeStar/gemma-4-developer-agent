"""Upload the exact archive once. No retries. Records a receipt next to this file.

Usage: .venv-kaggle\\Scripts\\python.exe eval\\packages\\bf-verifyskill4\\submit_once.py
"""

import datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "submission.zip"
EXPECTED = "82e878993095ae66de976812df3a4b0d6db8867bc88c228ed6af8be6de7b62b0"
COMPETITION = "gemma-4-developer-agent"
MESSAGE = ("exploratory: bf-verifyskill4 = Budget-Fit V5 (W. E. Henao, Apache 2.0) + 36 tools + verify-fix skill | "
           f"archive {EXPECTED[:12]}")
RECEIPT = HERE / "upload-receipt.json"


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def main():
    if RECEIPT.exists():
        raise SystemExit("Receipt exists: this archive was already submitted once. No retry.")
    digest = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    if digest != EXPECTED:
        raise SystemExit(f"Archive hash {digest} != approved {EXPECTED}")
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    record = {"started_utc": now(), "archive_sha256": digest, "competition": COMPETITION,
              "message": MESSAGE, "calls": 1, "automatic_retries": 0}
    RECEIPT.write_text(json.dumps(record, indent=2), encoding="utf-8")  # written before the call: one attempt only
    try:
        response = api.competition_submit(str(ARCHIVE), MESSAGE, COMPETITION, quiet=True)
        record["response"] = str(response)
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
    record["finished_utc"] = now()
    RECEIPT.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
