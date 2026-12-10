"""Finite metadata-only overnight collector. Never launches inference or uploads."""
from __future__ import annotations
import collections
import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BATCH = ROOT / "eval/fast-tier/batch2-20261006-183131-c2d152"
UPLOAD = ROOT / "runs/b00-variance-20261007T003113829478Z"
DEADLINE = dt.datetime.fromisoformat("2026-10-07T12:09:53.198873+00:00")
PYTHON = ROOT / ".venv-kaggle/Scripts/python.exe"
SUMMARY = ROOT / "eval/overnight-summary-2026-10-07.md"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def exclusive(path, data):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, default=str)
        handle.write("\n")


def event(data):
    with (HERE / "operator-events.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at_utc": dt.datetime.now(dt.timezone.utc).isoformat(), **data}) + "\n")


def observe_hosted():
    result = subprocess.run([str(PYTHON), "-B", str(ROOT / "tools/b00_variance_result.py"),
        str(UPLOAD.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=45)
    if result.returncode:
        error = (result.stderr.strip().splitlines() or ["No stderr"])[-1]
        raise RuntimeError("HOSTED_READ_ONLY_RECONCILIATION_FAILED: " + error)
    observations = sorted(UPLOAD.glob("observation-*.json"))
    assert observations, "MISSING_HOSTED_OBSERVATION"
    return read(observations[-1])


def cleanup_verification(report):
    """Check exact recorded owners; do not terminate or inspect unrelated work."""
    cfg = read(ROOT / "tools/fast_tier_v4/config.json")
    code = """import json,pathlib,sys,docker
root=pathlib.Path(sys.argv[1]);alive=[];containers=[]
for p in root.rglob('worker-owner.json'):
 d=json.loads(p.read_text());stat=pathlib.Path('/proc')/str(d['pid'])/'stat'
 try:
  parts=stat.read_text().split(')',1)[1].split()
  if parts[19]==str(d['start_ticks']) and parts[0]!='Z':alive.append({'pid':d['pid'],'owner':str(p)})
 except FileNotFoundError:pass
cl=docker.from_env()
for p in root.rglob('owned-container.json'):
 cid=json.loads(p.read_text())['container_id']
 if cl.containers.list(all=True,filters={'id':cid}):containers.append(cid)
cl.close();print(json.dumps({'owned_linux_processes_remaining':alive,'owned_containers_remaining':containers}))
"""
    linux_path = "/mnt/c/" + str(BATCH)[3:].replace("\\", "/")
    result = subprocess.run(["wsl.exe", "-d", "Ubuntu-22.04", "--exec", cfg["linux_python"],
                             "-c", code, linux_path], capture_output=True, text=True, encoding="utf-8", timeout=45)
    if result.returncode:
        return {"cleanup_verified": False, "exact_reason": "OWNED_CLEANUP_QUERY_FAILED",
                "error": (result.stderr.strip().splitlines() or ["No stderr"])[-1]}
    verification = json.loads(result.stdout)
    owners = [read(p) for p in BATCH.rglob("owner.json")]
    pids = sorted({int(row["pid"]) for row in owners if row.get("pid") and row.get("command")})
    ps = "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'llama-server.exe' } | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
    queried = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True,
                             text=True, encoding="utf-8", timeout=30)
    if queried.returncode:
        return {**verification, "cleanup_verified": False, "exact_reason": "OWNED_WINDOWS_PROCESS_QUERY_FAILED"}
    live = json.loads(queried.stdout) if queried.stdout.strip() else []
    live = live if isinstance(live, list) else [live]
    verification["owned_windows_servers_remaining"] = [r["ProcessId"] for r in live
        if r["ProcessId"] in pids and "18341" in (r.get("CommandLine") or "")]
    verification["runner_cleanup_receipt"] = report.get("cleanup", {})
    verification["cleanup_verified"] = (report.get("cleanup", {}).get("cleanup_verified") is True
        and not verification["owned_linux_processes_remaining"]
        and not verification["owned_containers_remaining"]
        and not verification["owned_windows_servers_remaining"])
    verification["retained_reusable_files"] = True
    return verification


def link(path, label):
    return f"[{label}](<{str(path).replace(chr(92), '/')}>)"


def summary(report, panel, hosted, cleanup):
    rows = report.get("episodes", [])
    baseline = [r for r in rows if r.get("episode_role") == "BASELINE"
                and r.get("configured_budgets", {}).get("max_turns") == 40]
    rejected = len(rows) - len(baseline)
    by_task = collections.defaultdict(dict)
    for row in baseline:
        by_task[row["instance_id"]][int(row["seed"])] = row
    appendix = HERE / "B00-per-task-outcomes.csv"
    with appendix.open("x", newline="", encoding="utf-8") as handle:
        fields = ["instance_id", "seed_17", "seed_29", "tag", "patch_17", "patch_29",
                  "turns_17", "turns_29", "wall_seconds_17", "wall_seconds_29"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for task in panel.get("tasks", []):
            if not task.get("validation_eligible"):
                continue
            tid = task["instance_id"]
            values = by_task[tid]
            valid = all(values.get(s, {}).get("status") in {"PASS", "FAIL"} for s in [17, 29])
            solved = sum(bool(values.get(s, {}).get("resolved")) for s in [17, 29])
            record = {"instance_id": tid, "tag": ["NEVER", "SOMETIMES", "ALWAYS"][solved] if valid else "UNKNOWN"}
            for seed in [17, 29]:
                row = values.get(seed, {})
                for field, key in [("seed", "status"), ("patch", "patch_kind"), ("turns", "turns"), ("wall_seconds", "wall_seconds")]:
                    record[f"{field}_{seed}"] = row.get(key, "NOT_RUN" if key == "status" else "")
            writer.writerow(record)
    errors = report.get("qualification_errors", {})
    ranked = sorted(errors.get("by_root_cause", {}).items(), key=lambda item: (-item[1], item[0]))
    proposals = errors.get("dominant_cause_proposed_fixes", [])
    text = ["# Gemma overnight summary — 2026-10-07", "",
            "All local model results are **TIER1-PROXY**. Single existing upload; no duplicate launch, final selection or upgrade.", "",
            "**1. Kaggle.** Original B00 **56596078: 0.12**; exact-byte replicate **56895341: "
            + str(hosted.get("status", "UNKNOWN")) + "**, score **" + (hosted.get("public_score") or "not posted") + "**.",
            "Archive SHA-256 matched before/after upload. Terminal result is recorded as B00_REPLICATE when available; unavailable proxy calibration values remain blank.", "",
            "**2. Throughput** — same three tasks × two seeds, 40 turns; solver + grader time, concurrent qualification.", "",
            "| Configuration | Episodes/hour | Peak MiB |", "|---|---:|---:|"]
    for name, label in [("A_MTP_ON_1", "1 slot, MTP on"), ("B_MTP_OFF_2", "2 slots, MTP off"),
                        ("B_MTP_OFF_3", "3 slots, MTP off"), ("B_MTP_OFF_4", "4 slots, MTP off")]:
        path = BATCH / "throughput" / name / "summary.json"
        arm = read(path) if path.exists() else {}
        rate = f"{arm['episodes_per_hour']:.2f}" if arm else "INCOMPLETE/FALLBACK"
        text.append(f"| {label} | {rate} | {arm.get('observed_peak_MiB', 'unknown')} |")
    winner = report.get("selected_runtime", {})
    text += ["", "Winner: **" + (f"{winner['slots']} slot(s), MTP {'on' if winner['MTP'] else 'off'}" if winner else "not established") + "**.",
             "", "**3. Qualification.** " + "; ".join(f"{k}: {v}" for k, v in panel.get("classifications", {}).items()) + ". Four burned tasks remain excluded.",
             "", "| Repository | Classifications | Eligible | Control/prep errors |", "|---|---|---:|---:|"]
    for repo, data in panel.get("per_repo", {}).items():
        er = errors.get("by_repo", {}).get(repo, {})
        classes = ", ".join(f"{k} {v}" for k, v in data.get("classifications", {}).items())
        text.append(f"| {repo} | {classes} | {data.get('validation_eligible', 0)} | {er.get('control_events', 0)}/{er.get('preparation_events', 0)} |")
    text += ["", "Ranked error events: " + "; ".join(f"{k} {v}" for k, v in ranked) + ". "
             + f"{errors.get('error_events_total', 0)} events on {errors.get('error_tasks_total', 0)} tasks; gold/empty errors count separately."]
    for proposal in proposals:
        text.append(f"Dominant cause **{proposal['cause']} ({proposal['share_of_error_events']:.1%})**; proposed, not applied: {proposal['fix']}")
    if not proposals:
        text.append("No single recorded cause reaches 50% of error events.")
    text += ["", "**4. B00 baselines at 40 turns.**", "", "| Seed | Resolved | Valid episodes | Errors |", "|---|---:|---:|---:|"]
    for seed in [17, 29]:
        group = [r for r in baseline if int(r["seed"]) == seed]
        text.append(f"| {seed} | {sum(bool(r.get('resolved')) for r in group)} | {sum(r.get('status') in {'PASS', 'FAIL'} for r in group)} | {sum(r.get('status') == 'ERROR' for r in group)} |")
    invalid = sum(r.get("invalid_calls", 0) for r in baseline)
    calls = sum(r.get("tool_calls", 0) for r in baseline)
    text += ["", f"Invalid calls {invalid}/{calls} ({invalid / calls:.1%})" if calls else "Invalid-call rate unknown (no baseline calls)."]
    text.append(f"Turns {sum(r.get('turns', 0) for r in baseline)}; submitted/recovered patches "
        f"{sum(r.get('patch_kind') == 'SUBMITTED' for r in baseline)}/{sum(r.get('patch_kind') == 'RECOVERED' for r in baseline)}; "
        f"summed episode wall {sum(r.get('wall_seconds', 0) for r in baseline):.1f}s; batch wall {report.get('wall_seconds', 0):.1f}s.")
    text.append("Per-task paired outcomes and incomplete tasks: " + link(appendix, "CSV") + ". Throughput and Batch 1 PROBE episodes are excluded.")
    text += ["", "**5. Package A.** VERIFIED in retained wheel code: automatic recovery for normal/turn/caught-timeout exits; nonempty recovered patches use the same grader. Generic uncaught exceptions can bypass recovery. Exact hosted wheel/termination behavior remains UNKNOWN. "
             + link(HERE / "findings.md", "File:line evidence and draft") + ". The minimal exception harness diff and Tier 0 specification are **draft only, neither applied nor run**; deployable B00 candidate prep is blocked on hosted contract/allowed surface.",
             "", "**6. Stops/anomalies.** Batch status **" + report.get("status", "UNKNOWN") + "**; stages: " + ", ".join(report.get("completed_stages", [])) + "."]
    if report.get("exact_blocker"):
        exclusive(HERE / "exact-stop-reason.json", {"exact_blocker": report["exact_blocker"]})
        text.append("Exact stop reason: " + link(HERE / "exact-stop-reason.json", "unaltered receipt") + ".")
    if hosted.get("error_description"):
        text.append("Hosted error: " + hosted["error_description"] + ".")
    text.append("Pre-upload prediction was logged in upload intent, not calibration.csv; this later instruction was reconciled without backdating or re-upload. Prepared limits remain 40 turns, 1 minute, 10 counted tools; the latter bounds are retained local-contract limits, not newly verified hosted parity.")
    if rejected:
        text.append(f"{rejected} report rows excluded from 40-turn baseline aggregation due to role/budget mismatch.")
    text.append(f"Frozen files unchanged: {report.get('frozen_files_unchanged', 'UNKNOWN')}; owned cleanup verified: {cleanup.get('cleanup_verified', False)}; reusable files and all prior records retained.")
    if not cleanup.get("cleanup_verified"):
        text.append("Cleanup blocker: " + link(HERE / "cleanup-verification.json", "exact owner verification") + ". No unrelated process was terminated.")
    action = ("First, diagnose " + ranked[0][0] + " with synthetic plumbing evidence before proposing the next frozen batch."
              if ranked else "First, review the completed paired B00 panel before proposing a new candidate.")
    text += ["", "**Tomorrow:** " + action, ""]
    with SUMMARY.open("x", encoding="utf-8") as handle:
        handle.write("\n".join(text))
    return {"summary": str(SUMMARY), "baseline_episodes": len(baseline), "cleanup_verified": cleanup.get("cleanup_verified", False)}


def main():
    exclusive(HERE / "operator-owner.json", {"pid": os.getpid(), "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "deadline_utc": DEADLINE.isoformat(), "purpose": "Read-only finite collection and exclusive morning summary; no model/service/container starts or uploads"})
    hosted, last_poll, hosted_stopped = {}, 0.0, False
    while not (BATCH / "batch-report.json").exists():
        now = dt.datetime.now(dt.timezone.utc)
        if now > DEADLINE + dt.timedelta(seconds=180):
            event({"status": "STOPPED", "exact_reason": "BATCH_TERMINAL_REPORT_MISSING_AFTER_BUDGET_CLEANUP_GRACE"})
            report = {"status": "STOPPED", "exact_blocker": "BATCH_TERMINAL_REPORT_MISSING_AFTER_BUDGET_CLEANUP_GRACE"}
            break
        if not hosted_stopped and time.monotonic() - last_poll >= 300:
            try:
                hosted = observe_hosted()
                event({"hosted_status": hosted["status"], "hosted_score": hosted["public_score"]})
                hosted_stopped = hosted["status"].split(".")[-1] in {"COMPLETE", "ERROR", "CANCELLED"}
            except Exception as exc:
                hosted = {"status": "UNKNOWN", "error_description": str(exc)}
                hosted_stopped = True
                event({"step": "HOSTED_OBSERVATION", "status": "STOPPED", "exact_reason": str(exc)})
            last_poll = time.monotonic()
        time.sleep(30)
    else:
        time.sleep(2)
        report = read(BATCH / "batch-report.json")
    if not hosted_stopped:
        try:
            hosted = observe_hosted()
        except Exception as exc:
            hosted = {"status": "UNKNOWN", "error_description": str(exc)}
            event({"step": "HOSTED_OBSERVATION", "status": "STOPPED", "exact_reason": str(exc)})
    time.sleep(5)
    panel = read(BATCH / "qualified-panel-manifest.json") if (BATCH / "qualified-panel-manifest.json").exists() else {}
    try:
        cleanup = cleanup_verification(report)
    except Exception as exc:
        cleanup = {"cleanup_verified": False, "exact_reason": "OWNED_CLEANUP_VERIFICATION_EXCEPTION: " + str(exc)}
    exclusive(HERE / "cleanup-verification.json", cleanup)
    outcome = summary(report, panel, hosted, cleanup)
    exclusive(HERE / "operator-completion.json", {"at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "COMPLETE" if cleanup.get("cleanup_verified") else "STOPPED_CLEANUP_UNVERIFIED",
        "batch_status": report.get("status"), "hosted": hosted, **outcome})
    print(json.dumps(outcome), flush=True)
    print("The butler has closed the ledger; no extra round was ordered.", flush=True)


if __name__ == "__main__":
    main()
