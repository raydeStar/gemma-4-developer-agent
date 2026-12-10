"""Compile and package the pinned neutral agent; never contact Kaggle."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
import zipfile


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "submissions/e0-neutral"
EXPECTED = {
    "agent.yaml": "2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765",
    "eval_config.yaml": "65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c",
}


def digest(path: Path) -> str:
    """Hash exact bytes without exposing their contents in a receipt."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main() -> None:
    """Refuse drift, compile against the installed contract, and create one ZIP."""
    os.environ["OTEL_SDK_DISABLED"] = "true"
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "true"
    from adk_submission import compile_submission
    from adk_submission.discovery import validate_directory
    from swegemma.config import build_submission_limits
    from swegemma.models.registry import setup_gemma_model_registry
    from swegemma.tools import create_tools

    actual_files = {item.name for item in SOURCE.iterdir() if item.is_file()}
    if actual_files != set(EXPECTED) or any(item.is_symlink() for item in SOURCE.rglob("*")):
        raise ValueError("Neutral package must contain exactly the two pinned YAML files and no symlinks.")
    source_hashes = {name: digest(SOURCE / name) for name in EXPECTED}
    if source_hashes != EXPECTED:
        raise ValueError("Neutral source drifted from the audited local baseline.")
    limits, generation = build_submission_limits()
    validated = validate_directory(SOURCE, limits=limits)
    files = sorted(validated.all_files)
    if {path.relative_to(SOURCE).as_posix() for path in files} != set(EXPECTED):
        raise ValueError("Validator selected unexpected package members.")
    agent = compile_submission(
        submission_dir=SOURCE,
        tool_registry=create_tools(SimpleNamespace()),
        model_registry=setup_gemma_model_registry(
            api_base="http://127.0.0.1:8000/v1", api_key="local-unused",
            served_model="gemma-4-31b-it-qat-w4a16-ct"),
        limits=limits, generation_constraints=generation,
    )
    if agent.name != "baseline" or len(agent.tools) != 6:
        raise ValueError("Compiled agent does not match the expected neutral baseline.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output_dir = ROOT / "runs" / f"kaggle-neutral-package-{stamp}"
    output_dir.mkdir(parents=True, exist_ok=False)
    archive_path = output_dir / "submission.zip"
    with zipfile.ZipFile(archive_path, mode="x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            relative = path.relative_to(SOURCE).as_posix()
            info = zipfile.ZipInfo(relative, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes())
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        if set(names) != set(EXPECTED) or len(names) != 2 or archive.testzip() is not None:
            raise ValueError("ZIP member list or CRC check failed.")
        for name, expected in EXPECTED.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError(f"ZIP member changed after packaging: {name}")
    receipt = {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "competition": "gemma-4-developer-agent",
        "source": str(SOURCE),
        "source_sha256": source_hashes,
        "package_script_sha256": digest(Path(__file__)),
        "validated_members": names,
        "compiled_agent": {"name": agent.name, "class": type(agent).__name__,
                           "tool_count": len(agent.tools)},
        "archive": str(archive_path),
        "archive_sha256": digest(archive_path),
        "archive_bytes": archive_path.stat().st_size,
        "state": "packaged-locally; not yet uploaded",
    }
    receipt_path = output_dir / "package-receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
