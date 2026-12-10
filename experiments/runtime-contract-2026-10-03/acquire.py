"""Retrieve only pinned official Python wheels; no installation or inference."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

ROOT = Path(__file__).resolve().parent
DATASET = "metric/gemma-4-developer-agent-wheelhouse/28"


def main():
    api = KaggleApi()
    api.authenticate()
    response = api.dataset_list_files(DATASET, page_size=100)
    rows = getattr(response, "files", getattr(response, "dataset_files", None))
    if rows is None:
        raise RuntimeError("Unexpected public file-list schema; inspect before downloading")
    metadata = [{"name": row.name, "bytes": getattr(row, "total_bytes", None)} for row in rows]
    names = {row["name"] for row in metadata}
    wanted = ["adk_submission-0.2.12-py3-none-any.whl", "swegemma-0.2.7-py3-none-any.whl",
              "google_adk-1.36.1-py3-none-any.whl"]
    assert set(wanted) <= names
    output = ROOT / "wheels-v28"
    output.mkdir(exist_ok=True)
    acquired = []
    for name in wanted:
        if (output / name).exists():
            raise FileExistsError("Already acquired; the butler does not overwrite receipts")
        api.dataset_download_file(DATASET, name, path=str(output), quiet=True)
        path = output / name
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        acquired.append({"path": path.relative_to(ROOT).as_posix(), "bytes": path.stat().st_size,
                         "sha256": digest})
    receipt = {"acquired_at_utc": datetime.now(timezone.utc).isoformat(), "dataset": DATASET,
               "source_url": "https://www.kaggle.com/datasets/metric/gemma-4-developer-agent-wheelhouse/data",
               "files": metadata, "acquired": acquired, "installed": False}
    with (ROOT / "acquisition.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"dataset": DATASET, "file_count": len(rows), "acquired": acquired}, indent=2))


if __name__ == "__main__":
    main()
