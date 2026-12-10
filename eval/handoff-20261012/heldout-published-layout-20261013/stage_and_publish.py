"""Stage or publish the existing private held-out package with its layout fix.

No task records, snapshots or reference/test bodies are opened. The existing
archive is streamed only for its hash, then hard-linked without modifying it.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ORIGINAL = ROOT/"eval/heldout-colab-20261011/dataset"
STAGE = HERE/"staged-private-version"


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def write(path, value):
    with path.open("x", encoding="utf-8") as target:
        json.dump(value, target, indent=2, sort_keys=True)
        target.write("\n")


def stage():
    remote = json.loads((HERE/"remote-metadata/dataset-metadata.json").read_text())["info"]
    if remote["isPrivate"] is not True or remote["datasetSlug"] != "gemma-heldout":
        raise ValueError("Expected the existing private held-out dataset")
    original_identity = json.loads((ORIGINAL/"runtime-code-receipt.json").read_text())
    if sha(HERE/"remote-metadata/bench_heldout.py") != original_identity["bench_heldout.py"]:
        raise ValueError("Remote helper changed since the archived package")
    reviewed = json.loads((ROOT/"eval/handoff-20261012/heldout-package-review.json").read_text())
    archive = ORIGINAL/"heldout.tar"
    if sha(archive) != reviewed["archive_sha256"]:
        raise ValueError("Frozen archive changed")
    STAGE.mkdir(exist_ok=False)
    for name in ("bench_main_gemma.py", "package-receipt.json", "dataset-metadata.json"):
        with (STAGE/name).open("xb") as target:
            target.write((ORIGINAL/name).read_bytes())
    with (STAGE/"bench_heldout.py").open("xb") as target:
        target.write((ROOT/"dev/kaggle-bench/dataset/bench_heldout.py").read_bytes())
    os.link(archive, STAGE/"heldout.tar")
    write(STAGE/"runtime-code-receipt.json",
          {name: sha(STAGE/name) for name in ("bench_main_gemma.py", "bench_heldout.py")})
    receipt = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "PRIVATE_HELDOUT_LAYOUT_FIX_STAGED",
        "files": {path.name: {"bytes": path.stat().st_size, "sha256": sha(path)}
                  for path in STAGE.iterdir()},
        "private": True, "original_archive_unchanged": True, "task_bodies_opened": 0,
        "reference_or_test_bodies_opened": 0, "inference_calls": 0, "gpu_calls": 0,
        "competition_submissions": 0, "old_versions_deleted": False,
    }
    write(HERE/"staging.json", receipt)
    print(json.dumps({"state": receipt["state"], "files": len(receipt["files"])}))


def publish():
    receipt = json.loads((HERE/"staging.json").read_text())
    for name, expected in receipt["files"].items():
        path = STAGE/name
        if path.stat().st_size != expected["bytes"] or sha(path) != expected["sha256"]:
            raise ValueError("Staged file changed: " + name)
    write(HERE/"publish-attempt.json", {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "PRIVATE_DATASET_VERSION_ATTEMPT_STARTED_NO_RETRY",
        "dataset": "raydestar/gemma-heldout",
        "authorization": "Original owner-provided handoff: publish staged private held-out dataset; version if it exists. Private data updates are routine.",
        "staging_sha256": sha(HERE/"staging.json"),
        "old_versions_deleted": False, "competition_submission": False,
    })
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    api.with_retry = lambda operation: operation
    response = api.dataset_create_version(str(STAGE),
        "Fix held-out loader for Kaggle-expanded heldout/heldout layout; preserve frozen tasks and snapshots.",
        quiet=True, convert_to_csv=False, delete_old_versions=False, dir_mode="skip")
    summary = {key: getattr(response, key, None)
               for key in ("status", "error", "message", "url", "version_number")}
    write(HERE/"publish-response.json", {"at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "PRIVATE_VERSION_RESPONSE_RECEIVED_NOT_YET_VERIFIED", "response": summary})
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("stage", "publish"))
    args = parser.parse_args()
    stage() if args.action == "stage" else publish()
