"""Acquire the matching official QAT assistant and pinned CPU conversion source."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import urllib.request
import zipfile

from setup_gguf_standin import DEST, acquire, digest


REPO = "google/gemma-4-31B-it-qat-q4_0-unquantized-assistant"
REVISION = "96d4c8ca3cb38c107a8478587878124895d1e844"
SOURCE_REVISION = "7fe450e19305b828c199d602c23a8337aaa1f03b"
FILES = [
    ("model.safetensors", 939042560, "50008e854554a1a9c26317216cd99ae5a3567d4942c9e061398b995cc48c34b9"),
    ("tokenizer.json", 32169440, "75a6583c1a418e2bbd79c60d95d28e0f5bf549ad3f2990b5bdb5238c6c2bf70c"),
]
SMALL_FILES = {
    "README.md": "428424b2e6735ce42d9c375d1c1f3e17114c021f",
    "chat_template.jinja": "4741bf6e4132ba23a5537f9d6e74e9a6d613d7cd",
    "config.json": "d4532c84681dcfa7ad9208e148b10bafa18cf5a5",
    "generation_config.json": "76d3a00538aca6a1b85db3328e1b0f4e93316420",
    "tokenizer_config.json": "0672fbe45a4922b10e6ccd13947ecdb166bead28",
}


def main():
    target = DEST / "qat-assistant-hf"
    target.mkdir(exist_ok=True)
    assets = [(f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}", name, size, sha)
              for name, size, sha in FILES]
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(pool.map(lambda asset: acquire(asset, target), assets))
    for name, expected in SMALL_FILES.items():
        url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}"
        data = urllib.request.urlopen(url, timeout=60).read()
        actual = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if actual != expected:
            raise RuntimeError(f"Git blob hash mismatch: {name}")
        path = target / name
        if path.exists() and path.read_bytes() != data:
            raise RuntimeError(f"Refusing to overwrite different local file: {path}")
        path.write_bytes(data)
        receipts.append({"url": url, "path": str(path), "git_blob_sha1": actual,
                         "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    archive_path = DEST / f"llama-source-{SOURCE_REVISION}.zip"
    url = f"https://codeload.github.com/ggml-org/llama.cpp/zip/{SOURCE_REVISION}"
    if not archive_path.exists():
        with urllib.request.urlopen(url, timeout=60) as response, archive_path.open("xb") as stream:
            while block := response.read(4 * 1024 * 1024):
                stream.write(block)
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            if not (DEST / member.filename).resolve().is_relative_to(DEST.resolve()):
                raise RuntimeError("Archive member escapes local assets")
        archive.extractall(DEST)
    receipt = {"model_repo": REPO, "model_revision": REVISION, "assets": receipts,
        "conversion_source_commit": SOURCE_REVISION, "source_archive_url": url,
        "source_archive_sha256": digest(archive_path),
        "scope": "Matching QAT draft only; main 31B model is unchanged. Conversion is CPU-only."}
    (DEST / "assistant-provenance.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print("QAT assistant and converter acquired. No GPU has been summoned.", flush=True)


if __name__ == "__main__":
    main()
