"""Freeze and compile the repeated-screen candidate; never run inference or upload."""

from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import zipfile


ROOT = Path(__file__).resolve().parents[2]
SCREEN = ROOT.parent / "Marketing-bot/coding-manager/.data/coding-manager/development/evidence/e650b8c43b4745178fad10e3f278caaa/screen"
EXPECTED = {
    "agent.yaml": "310b2bc8dfd34c74e6cb8754885814a5b2cf7656bdfe77330f1f5d36aa415eeb",
    "eval_config.yaml": "65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c",
}
BASELINE = {
    "agent.yaml": "2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765",
    "eval_config.yaml": EXPECTED["eval_config.yaml"],
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def record(path: Path, payload: dict) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2)
        stream.write("\n")


def reject_connections(event: str, args: tuple) -> None:
    if event in {"socket.connect", "socket.getaddrinfo"}:
        raise RuntimeError("Packaging is offline; this butler does not summon a model.")


def main() -> None:
    os.environ["OTEL_SDK_DISABLED"] = "true"
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "true"
    os.environ["HF_HUB_OFFLINE"] = "1"
    sys.addaudithook(reject_connections)
    import yaml
    from adk_submission import compile_submission
    from adk_submission.discovery import validate_directory
    from swegemma.config import build_submission_limits
    from swegemma.models.registry import setup_gemma_model_registry
    from swegemma.tools import create_tools

    source = SCREEN / "candidate"
    entries = list(source.iterdir())
    if {p.name for p in entries} != set(EXPECTED) or any(
        p.is_symlink() or not p.is_file() for p in entries
    ):
        raise ValueError("Candidate must contain exactly two regular pinned YAML files.")
    candidate_bytes = {name: (source / name).read_bytes() for name in EXPECTED}
    if {name: sha256(data) for name, data in candidate_bytes.items()} != EXPECTED:
        raise ValueError("Candidate differs from the repeated-screen artifact.")
    baseline_bytes = {name: (ROOT / "submissions/e0-neutral" / name).read_bytes() for name in BASELINE}
    if {name: sha256(data) for name, data in baseline_bytes.items()} != BASELINE:
        raise ValueError("Scored B00 source identity changed.")
    candidate = yaml.safe_load(candidate_bytes["agent.yaml"])
    baseline = yaml.safe_load(baseline_bytes["agent.yaml"])
    candidate_instruction = candidate.pop("instruction")
    baseline_instruction = baseline.pop("instruction")
    if candidate != baseline or candidate_instruction == baseline_instruction:
        raise ValueError("Only the instruction may change, and it must actually change.")
    if candidate_bytes["eval_config.yaml"] != baseline_bytes["eval_config.yaml"]:
        raise ValueError("Evaluation settings must remain byte-identical.")
    with zipfile.ZipFile(ROOT / "runs/kaggle-neutral-package-20260926T115010522469Z/submission.zip") as prior:
        if {n: sha256(prior.read(n)) for n in prior.namelist()} != BASELINE:
            raise ValueError("Archived scored B00 package does not match the control.")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / "runs" / f"kaggle-grounded-repro-package-{stamp}"
    output.mkdir(exist_ok=False)
    payload = output / "package"
    payload.mkdir()
    for name, data in candidate_bytes.items():
        with (payload / name).open("xb") as stream:
            stream.write(data)
    manifest = {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "candidate": "grounded-repro-v1",
        "lane": "harness-capability",
        "hypothesis": "Repository-grounded reproductions reduce diagnosis errors caused by invented mock interfaces.",
        "authorization": "User requested packaging and the next Kaggle submission after recommendation of this exact repeated-win simple prompt.",
        "scope": "One exploratory hosted submission; not promotion or a claim of generalization.",
        "baseline_submission_ref": 56596078,
        "baseline_public_score": "0.12",
        "baseline_sha256": BASELINE,
        "source": str(source),
        "source_sha256": EXPECTED,
        "changed_fields": ["agent.yaml:instruction"],
        "unchanged": ["model", "six tools", "sampling", "generation limits", "evaluation limits"],
        "evidence": {
            "frozen_manifest": str(SCREEN / "frozen.json"),
            "frozen_manifest_sha256": sha256((SCREEN / "frozen.json").read_bytes()),
            "results": str(SCREEN / "results.json"),
            "results_sha256": sha256((SCREEN / "results.json").read_bytes()),
            "baseline_passes": 2,
            "candidate_passes": 4,
            "runs_per_arm": 4,
            "distinct_tasks": 2,
            "limitations": "Previously exposed development tasks, repeated twice, local quantized stand-in; no disjoint validation or promotion.",
        },
        "primary_hosted_measure": "Public score and execution status versus preserved B00; one score does not prove causal or private-set improvement.",
        "guardrails": ["no local inference", "no task or hidden-test inspection", "no final selection change", "no automatic retry", "no B00 changes"],
    }
    record(output / "manifest.json", manifest)
    limits, generation = build_submission_limits()
    validated = validate_directory(payload, limits=limits)
    files = sorted(validated.all_files)
    if {p.relative_to(payload).as_posix() for p in files} != set(EXPECTED):
        raise ValueError("Unexpected validated package members.")
    agent = compile_submission(
        submission_dir=payload,
        tool_registry=create_tools(SimpleNamespace()),
        model_registry=setup_gemma_model_registry(
            api_base="http://127.0.0.1:8000/v1", api_key="local-unused",
            served_model="gemma-4-31b-it-qat-w4a16-ct",
        ),
        limits=limits, generation_constraints=generation,
    )
    if type(agent).__name__ != "LlmAgent" or agent.name != "baseline" or len(agent.tools) != 6:
        raise ValueError("Compiled agent contract mismatch.")
    if agent.instruction != candidate_instruction:
        raise ValueError("Compiled instruction differs from the frozen candidate.")
    archive_path = output / "submission.zip"
    with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in candidate_bytes.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    with zipfile.ZipFile(archive_path) as archive:
        if len(archive.namelist()) != 2 or archive.testzip() is not None:
            raise ValueError("Archive count or CRC check failed.")
        if {n: sha256(archive.read(n)) for n in archive.namelist()} != EXPECTED:
            raise ValueError("Archive member byte identity failed.")
    if any((source / name).read_bytes() != data for name, data in candidate_bytes.items()):
        raise ValueError("Source changed during packaging; refuse delivery.")
    if any((ROOT / "submissions/e0-neutral" / name).read_bytes() != data for name, data in baseline_bytes.items()):
        raise ValueError("B00 changed during packaging; refuse delivery.")
    receipt = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "packaged-and-compiled; not uploaded",
        "archive_relative": archive_path.relative_to(ROOT).as_posix(),
        "archive_sha256": sha256(archive_path.read_bytes()),
        "archive_bytes": archive_path.stat().st_size,
        "member_sha256": EXPECTED,
        "compile": {"class": type(agent).__name__, "name": agent.name, "tool_count": len(agent.tools), "instruction_exact": True},
        "versions": {name: version(name) for name in ("swegemma", "adk-submission", "google-adk", "pyyaml")},
        "package_script_sha256": sha256(Path(__file__).read_bytes()),
        "checks": {"instruction_only_delta": True, "baseline_unchanged": True, "crc_passed": True, "member_bytes_exact": True},
        "network_connections_blocked": True,
        "inference_performed": False,
    }
    record(output / "package-receipt.json", receipt)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
