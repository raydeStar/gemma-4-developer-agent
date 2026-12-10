"""Freeze two tiny budget experiments. The butler does not manufacture a win."""
from __future__ import annotations
import hashlib
import json
import shutil
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SELECTED = {"rich_4006", "rich_3934", "fastapi_14786"}
BASE_ARCHIVE = "runs/kaggle-neutral-package-20260926T115010522469Z/submission.zip"
EXPECTED = {
    "agent.yaml": "2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765",
    "eval_config.yaml": "65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c",
    "archive": "85cde36a9e8f5f7d11f71e91c1bec09f43860621895893682754608c6710145d",
}

def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def save(path, data):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")

def ref(path):
    path = Path(path)
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path)}

def main():
    start = time.perf_counter()
    protected = []
    for row in load(ROOT / "experiments/restart-2026-10-03/preservation.json")["files"]:
        path = ROOT / row["path"]
        assert digest(path) == row["expected_sha256"], row["path"]
        protected.append(ref(path))
    prior_artifacts = []
    for study in ["runtime-contract-2026-10-03", "downstream-audit-2026-10-03",
                  "correction-opportunity-2026-10-03", "public-contract-2026-10-03"]:
        folder = ROOT / "experiments" / study
        manifest = load(folder / "manifest.json")
        for row in manifest["artifacts"]:
            path = ROOT / row["path"] if row["path"].startswith("experiments/") else folder / row["path"]
            assert digest(path) == row["sha256"], str(path)
            prior_artifacts.append(ref(path))
        prior_artifacts.append(ref(folder / "manifest.json"))
    assert digest(ROOT / BASE_ARCHIVE) == EXPECTED["archive"]
    with zipfile.ZipFile(ROOT / BASE_ARCHIVE) as archive:
        assert set(archive.namelist()) == {"agent.yaml", "eval_config.yaml"}
        original = {name: archive.read(name) for name in archive.namelist()}
    for name, content in original.items():
        assert hashlib.sha256(content).hexdigest() == EXPECTED[name]
        assert content == (ROOT / "submissions/e0-neutral" / name).read_bytes()
    bundles = {}
    for arm in ["b00", "time6", "turns80"]:
        directory = HERE / "bundles" / arm
        directory.mkdir(parents=True)
        content = dict(original)
        old, new = (b"max_time_minutes: 4", b"max_time_minutes: 6") if arm == "time6" else (b"max_turns: 40", b"max_turns: 80")
        if arm != "b00":
            assert content["eval_config.yaml"].count(old) == 1
            content["eval_config.yaml"] = content["eval_config.yaml"].replace(old, new)
        for name, raw in content.items():
            (directory / name).write_bytes(raw)
        archive_path = directory / "submission.zip"
        if arm == "b00":
            shutil.copyfile(ROOT / BASE_ARCHIVE, archive_path)
        else:
            with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for name, raw in sorted(content.items()):
                    info = zipfile.ZipInfo(name, date_time=(2026, 10, 3, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = 0o100644 << 16
                    archive.writestr(info, raw)
        bundles[arm] = {"directory": directory.relative_to(ROOT).as_posix(),
                        "archive": ref(archive_path), "members": {name: ref(directory/name) for name in content},
                        "limits": {"timeout_seconds": 60, "max_tool_calls": 60,
                                   "max_time_minutes": 6 if arm == "time6" else 4,
                                   "max_turns": 80 if arm == "turns80" else 40}}
    policy_path = ROOT / "experiments/process-v1/policy.json"
    inventory_path = ROOT / "experiments/b00-localization-audit/inventory.json"
    exclusion_path = ROOT / "experiments/b00-localization-audit/manifest.json"
    excluded = set(load(policy_path)["excluded_task_ids"]) | set(load(exclusion_path)["excluded_task_ids"])
    assert not SELECTED & excluded
    sources = [policy_path, inventory_path, exclusion_path, ROOT / "benchmarks/dev-v2.json",
               ROOT / "benchmarks/sandbox-compat-v1.json", ROOT / "experiments/adjudications.jsonl"]
    consumed = set()
    for path in sorted((ROOT / "experiments").rglob("ledger.jsonl")):
        sources.append(path)
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip(): consumed.add(json.loads(line)["task_id"])
    assert SELECTED <= consumed
    dev = load(ROOT / "benchmarks/dev-v2.json")
    tasks = {}
    for item in dev["tasks"]:
        tid = item["task_id"]
        if tid not in SELECTED: continue
        control_path = ROOT / item["verifier_control_receipt"]
        control = load(control_path)
        meta_path = control_path.parent / "manifest.json"
        meta = load(meta_path)
        assert control["qualified"] and not control["unchanged"]["resolved"] and control["reference"]["resolved"]
        assert meta["task_id"] == tid and meta["image_id"] == dev["local_sandbox_image_id"]
        snapshot = ROOT / "official/competition/snapshots" / f"{tid}.tgz"
        tasks[tid] = {"task_id": tid, "repository": item["repository"], "design_exposed": True,
                      "consumed": True, "excluded": False, "sandbox_profile": item["sandbox_profile"],
                      "verifier_controls": ref(control_path), "verifier_manifest": ref(meta_path),
                      "snapshot": ref(snapshot), "image_id": meta["image_id"],
                      "cache_tmpdir": meta["cache_tmpdir"], "task_source_sha256": meta["tasks_sha256"],
                      "eligibility": "PERMITTED_EXPOSED_DEVELOPMENT_ONLY",
                      "fresh_validation_eligible": False}
        sources.extend([control_path, meta_path])
    assert set(tasks) == SELECTED
    studies = []
    for sid, arm, target, maximum in [("TIME", "time6", "rich_4006", 40), ("TURNS", "turns80", "rich_3934", 32)]:
        schedule = []
        for trial in [1, 2]:
            for task, which in [(target, "b00"), (target, arm), ("fastapi_14786", arm), ("fastapi_14786", "b00")]:
                schedule.append({"id": f"{sid.lower()}-{trial}-{len(schedule)%4+1}", "task_id": task,
                                 "arm": which, "trial": trial, "status": "UNRUN"})
        studies.append({"id": sid, "candidate": arm, "target": target, "control": "fastapi_14786",
                        "maximum_agent_minutes": maximum, "schedule": schedule,
                        "requires": "START" if sid == "TIME" else "TIME_REJECTED"})
    save(HERE / "frozen-inputs.json", {"created_at_utc": datetime.now(timezone.utc).isoformat(),
          "protected_files": protected, "prior_artifacts": prior_artifacts,
          "sources": [ref(p) for p in sources], "tasks": tasks, "excluded_task_ids": sorted(excluded),
          "holdout_content_opened": False, "fresh_validation_attestation": None})
    save(HERE / "discovery-plan.json", {"schema": "score-first-discovery-1", "created_at_utc": datetime.now(timezone.utc).isoformat(),
          "authorization": "User explicitly requested implementation of the score-first plan and bounded discovery exception.",
          "plan": ref(HERE/"PLAN.md"), "inputs": ref(HERE/"frozen-inputs.json"), "bundles": bundles, "studies": studies,
          "combined_agent_minutes": 72, "setup_seconds_per_run": 120, "verifier_seconds_per_run": 120,
          "cleanup_seconds_per_run": 30, "model_startup_seconds": 120,
          "runtime_wheels": [ref(p) for p in sorted((ROOT/"experiments/runtime-contract-2026-10-03/wheels-v28").glob("*.whl"))],
          "promotion_eligible": False, "upload_authorized": False,
          "learning_question": "Do additional usable agent time or turns yield a repeated correct repair instead of extra unsuccessful work?"})
    save(HERE / "preparation-receipt.json", {"elapsed_seconds": time.perf_counter()-start,
          "protected_checks": len(protected), "prior_artifact_checks": len(prior_artifacts),
          "candidate_archives": {a:b["archive"] for a,b in bundles.items()}, "real_model_requests": 0})
    print(json.dumps({"prepared": list(bundles), "protected_checks": len(protected), "prior_checks": len(prior_artifacts),
                      "development_task_count": len(tasks), "elapsed_seconds": time.perf_counter()-start}))

if __name__ == "__main__": main()
