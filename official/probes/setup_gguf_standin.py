"""Fetch a pinned Google QAT stand-in and upstream CUDA runtime, verifying every byte."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
import urllib.request
import zipfile


ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "official" / "gguf-standin"
REVISION = "59dde24573e7e61570dba08b18a2e1fe246955ed"
REPO = "google/gemma-4-31B-it-qat-q4_0-gguf"
ASSETS = [
    (f"https://huggingface.co/{REPO}/resolve/{REVISION}/gemma-4-31B_q4_0-it.gguf",
     "gemma-4-31B_q4_0-it.gguf", 17651001568,
     "179cfb99212709597eae5929112cfca677e1bbf566178b479ae1da0c4772874b"),
    ("https://github.com/ggml-org/llama.cpp/releases/download/b11146/llama-b11146-bin-win-cuda-12.4-x64.zip",
     "llama-b11146-bin-win-cuda-12.4-x64.zip", 253869799,
     "3c806a6ceccc3dae1c743ceb1a1fb2cce5b76f40bfbd4c6b7b8afb6ef45a5807"),
    ("https://github.com/ggml-org/llama.cpp/releases/download/b11146/cudart-llama-bin-win-cuda-12.4-x64.zip",
     "cudart-llama-bin-win-cuda-12.4-x64.zip", 391443627,
     "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6"),
]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def acquire(asset, destination=DEST):
    url, name, size, expected = asset
    target = destination / name
    started = time.monotonic()
    if not target.exists():
        partial = target.with_suffix(target.suffix + ".partial")
        if partial.exists():
            raise RuntimeError(f"Partial exists; inspect before retrying: {partial}")
        downloaded = 0
        last_report = started
        with urllib.request.urlopen(url, timeout=60) as response, partial.open("xb") as output:
            while block := response.read(8 * 1024 * 1024):
                output.write(block)
                downloaded += len(block)
                now = time.monotonic()
                if now - started > 1800:
                    raise TimeoutError("Thirty-minute acquisition budget exceeded")
                if now - last_report > 25:
                    print(f"{name}: {downloaded / size:.1%}, {downloaded / (now-started) / 1e6:.1f} MB/s", flush=True)
                    last_report = now
        if partial.stat().st_size != size or digest(partial) != expected:
            raise RuntimeError(f"Size/hash mismatch: {partial}")
        partial.rename(target)
    elif target.stat().st_size != size or digest(target) != expected:
        raise RuntimeError(f"Existing asset does not match pinned identity: {target}")
    print(f"Verified {name}; the butler has counted every byte.", flush=True)
    return {"url": url, "path": str(target), "bytes": size, "sha256": expected,
            "acquire_and_verify_seconds": round(time.monotonic() - started, 3)}


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        receipts = list(pool.map(acquire, ASSETS))
    runtime = DEST / "llama-b11146-cuda12"
    runtime.mkdir(exist_ok=True)
    for asset in receipts[1:]:
        with zipfile.ZipFile(asset["path"]) as archive:
            for member in archive.infolist():
                resolved = (runtime / member.filename).resolve()
                if not resolved.is_relative_to(runtime.resolve()):
                    raise RuntimeError("Archive member escapes project runtime directory")
            archive.extractall(runtime)
    receipt = {"created_at": datetime.now(timezone.utc).isoformat(), "model_repo": REPO,
               "model_revision": REVISION, "runtime_release": "b11146", "cuda": "12.4",
               "assets": receipts, "scope": "Local text-only QAT GGUF stand-in; not official competition-model equivalence."}
    (DEST / "provenance.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(f"Pinned setup complete: {DEST}", flush=True)


if __name__ == "__main__":
    main()
