"""Read-only acquisition through the authenticated official Kaggle client.

No submissions, credential exports, or model calls. Local receipts contain only
public file metadata and hashes; signed download URLs never enter the ledger.
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import threading

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.competitions.types.competition_api_service import ApiDownloadDataFileRequest


COMPETITION = "gemma-4-developer-agent"
LOCAL = threading.local()


def client():
    if not hasattr(LOCAL, "api"):
        LOCAL.api = KaggleApi()
        LOCAL.api.authenticate()
    return LOCAL.api


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def acquire(item, root, previous):
    name = PurePosixPath(item["name"])
    if name.is_absolute() or ".." in name.parts or "\\" in item["name"]:
        raise ValueError("Unsafe official file path")
    destination = root.joinpath(*name.parts).resolve()
    if not destination.is_relative_to(root):
        raise ValueError("Destination escaped acquisition root")
    prior = previous.get(item["name"], {})
    if destination.is_file() and destination.stat().st_size == item["bytes"]:
        actual_hash = digest(destination)
        if (prior.get("sha256") == actual_hash
                and prior.get("creation_date") == item["creation_date"]):
            return {**item, "sha256": actual_hash, "status": "verified_cached"}
    api = client()
    with api.build_kaggle_client() as kaggle:
        request = ApiDownloadDataFileRequest()
        request.competition_name = COMPETITION
        request.file_name = item["name"]
        response = kaggle.competitions.competition_api_client.download_data_file(request)
        api.download_file(response, str(destination), kaggle.http_client(), quiet=True, resume=True)
    if destination.stat().st_size != item["bytes"]:
        raise ValueError("Downloaded size differs from official listing")
    return {**item, "sha256": digest(destination), "status": "downloaded"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("official/competition"))
    parser.add_argument("--prefix", action="append", default=[])
    parser.add_argument("--list-only", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    files = []
    token = None
    while True:
        page = client().competition_list_files(COMPETITION, page_token=token, page_size=200)
        files.extend({"name": f.name, "bytes": f.total_bytes,
                      "creation_date": f.creation_date.isoformat() if f.creation_date else None}
                     for f in page.files)
        token = page.next_page_token
        if not token:
            break
    if len({item["name"] for item in files}) != len(files):
        raise ValueError("Duplicate paths in paginated listing")
    manifest = {"competition": COMPETITION,
                "listed_at": datetime.now(timezone.utc).isoformat(), "files": files}
    (root / "acquisition-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    categories = Counter(item["name"].split("/")[0] for item in files)
    print(json.dumps({"files": len(files), "bytes": sum(i["bytes"] for i in files),
                      "categories": categories}), flush=True)
    if args.list_only:
        return
    receipt_path = root / "acquisition-receipt.json"
    previous = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.exists() else {}
    selected = [item for item in files if not args.prefix or
                any(item["name"].startswith(prefix) for prefix in args.prefix)]
    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(acquire, item, root, previous): item for item in selected}
        for index, future in enumerate(as_completed(futures), 1):
            item = futures[future]
            try:
                result = future.result()
                previous[item["name"]] = result
                # Persist each completed hash so an interrupted download can resume.
                receipt_path.write_text(json.dumps(previous, indent=2, sort_keys=True), encoding="utf-8")
                print(f"[{index}/{len(selected)}] {result['status']}: {item['name']}", flush=True)
            except Exception as exc:
                # Exception URLs can contain temporary credentials. The butler redacts them.
                status = getattr(getattr(exc, "response", None), "status_code", None)
                failures.append({"name": item["name"], "error_type": type(exc).__name__, "http_status": status})
                print(json.dumps(failures[-1]), flush=True)
    (root / "acquisition-failures.json").write_text(json.dumps(failures, indent=2), encoding="utf-8")
    print(json.dumps({"selected": len(selected), "failed": len(failures)}), flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
