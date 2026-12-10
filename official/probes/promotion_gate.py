"""Offline qualification gate. No inference, task discovery, mutation, or network.

Schema 1: plan pins policy_sha256, created_at_utc, hypothesis, mechanism_count,
confidence, baseline_files/candidate_files (ZIP member -> hash), runtime/evaluator/
eligibility refs, design_task_ids, and stages. Each stage declares task_ids and an
order of {task_id, arm, trial}, two paired passes. Evidence pins plan_sha256 and
contains runs with those labels plus binding/verdict/verifier/trace refs, status,
measured metrics, anomaly flags, and reviews. Binding JSON pins identities/times.
Review JSON is attributed, hash-bound human/capture evidence, never a substitute
for raw verdicts. See the wholly synthetic test fixture for a complete example.
"""

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import statistics
import zipfile

ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = Path("experiments/process-v1/policy.json")
STATUS_PATH = Path("experiments/process-v1/candidate-status.json")
ARMS = ("baseline", "candidate")
STAGES = ("screen", "validation")
METRICS = ("wall_seconds", "physical_model_calls", "completion_tokens")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def timestamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(result.tzinfo is not None, "Naive timestamps are not admissible")
    return result


def sha(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value), "Invalid SHA-256")
    return value


def number(value):
    require(type(value) in (int, float) and math.isfinite(value) and value > 0,
            "Missing, estimated, non-finite or non-positive resource measurement")
    return value


def safe_path(root, relative):
    relative = Path(relative)
    require(not relative.is_absolute() and ".." not in relative.parts, "Artifact path must be workspace-relative")
    lowered = relative.as_posix().lower()
    require(not any(part in lowered for part in ("quarantine", "fastapi_14482", "test_patch", "reference_patch")),
            "Protected material is not gate input")
    require(not lowered.startswith("official/competition/"), "Raw competition/holdout data is not gate input")
    result = (root / relative).resolve()
    require(result.is_relative_to(root.resolve()), "Artifact escapes workspace")
    return result


def read_json(path):
    require(path.suffix == ".json", "Gate metadata must be JSON")
    require(path.stat().st_size <= 4_000_000, "Metadata exceeds gate size bound")
    return json.loads(path.read_text(encoding="utf-8"))


def artifact(root, ref, parse=False):
    path = safe_path(root, ref["path"])
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    require(actual == sha(ref["sha256"]), f"Artifact hash mismatch: {ref['path']}")
    return read_json(path) if parse else actual


def archive_members(path):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and "agent.yaml" in names, "Duplicate or missing archive members")
        require(sum(item.file_size for item in archive.infolist()) <= 16_000_000,
                "This prompt-package gate has a 16 MB uncompressed bound")
        for item in archive.infolist():
            name = PurePosixPath(item.filename)
            require(not name.is_absolute() and ".." not in name.parts and "\\" not in item.filename
                    and ":" not in item.filename and not item.is_dir(), "Unsafe archive path")
            require((item.external_attr >> 16) & 0o170000 != 0o120000, "Archive symlink forbidden")
        require(archive.testzip() is None, "Archive CRC failure")
        return {name: digest(archive.read(name)) for name in names}


def bundle(value):
    require(isinstance(value, dict) and "agent.yaml" in value and "eval_config.yaml" in value,
            "Complete candidate/control member identities required")
    for name, value_hash in value.items():
        require(isinstance(name, str) and name, "Invalid bundle member")
        sha(value_hash)
    return value


def check_review(root, ref, candidate, latest, name):
    review = artifact(root, ref, True)
    require(review.get("accepted") is True and bool(review.get("reviewer")), f"{name} review is missing/rejected")
    require(review.get("candidate_fingerprint") == fingerprint(candidate), f"{name} review is for another candidate")
    require(timestamp(review["reviewed_at_utc"]) >= latest, f"{name} review predates complete evidence")
    require(bool(review.get("findings")), f"{name} review has no findings")
    return review


def evaluate(plan_path, evidence_path, archive_path, root=ROOT):
    """Fail closed on missing evidence; eligibility is not upload authorization."""
    result = {"schema_version": 1, "decision": "BLOCKED", "blockers": [],
              "stages": {}, "promotion_review_ready": False, "automatic_promotion": False}
    try:
        policy = read_json(root / POLICY_PATH)
        registry = read_json(root / STATUS_PATH)
        members = archive_members(archive_path)
        archive_hash = digest(archive_path.read_bytes())
        result["archive_sha256"] = archive_hash
        for rejected in registry["rejected_candidates"]:
            require(archive_hash != rejected["archive_sha256"] and
                    members["agent.yaml"] != rejected["agent_sha256"],
                    f"Known rejected candidate: {rejected['name']}")
        plan = read_json(plan_path)
        evidence = read_json(evidence_path)
        require(plan["schema_version"] == 1 and evidence["schema_version"] == 1, "Unsupported evidence schema")
        result["observed_outcome_counts"] = dict(Counter(r.get("status", "UNVERIFIED") for r in evidence.get("runs", [])))
        require(plan["policy_sha256"] == digest((root / POLICY_PATH).read_bytes()), "Policy changed after plan freeze")
        plan_hash = digest(plan_path.read_bytes())
        result["plan_sha256"] = plan_hash
        result["evidence_sha256"] = digest(evidence_path.read_bytes())
        require(evidence["plan_sha256"] == plan_hash, "Evidence belongs to another plan")
        require(plan["mechanism_count"] == 1 and bool(plan["hypothesis"]), "One declared mechanism required")
        confidence = plan["confidence"]
        require(confidence["rubric_sha256"] == policy["confidence_rubric_sha256"] ==
                digest((root / "CONFIDENCE_RUBRIC.md").read_bytes()), "Frozen confidence rubric mismatch")
        scores = confidence["scores"]
        require(len(scores) == 5 and all(type(s) is int and policy["confidence_dimension_min"] <= s <= 5 for s in scores)
                and sum(scores) >= policy["confidence_total_min"], "Confidence admission failed")
        require(confidence.get("hard_disqualifiers") == [], "Unresolved confidence hard disqualifier")
        candidate, baseline = bundle(plan["candidate_files"]), bundle(plan["baseline_files"])
        require(candidate == members and candidate != baseline, "Archive is not the exact candidate or has no change")
        require(baseline["agent.yaml"] == registry["retained_baseline"]["agent_sha256"], "Control is not retained B00")
        for name, expected in baseline.items():
            require(digest(safe_path(root, "submissions/e0-neutral/" + name).read_bytes()) == expected,
                    "Current B00 files differ from the pinned control")
        require(candidate["eval_config.yaml"] == baseline["eval_config.yaml"], "Evaluator limits changed")
        for key in ("runtime", "evaluator"):
            artifact(root, plan[key])
        eligibility = artifact(root, plan["eligibility"], True)
        require(eligibility.get("reviewed") is True and bool(eligibility.get("reviewer")) and
                eligibility.get("holdout_excluded") is True, "Eligibility/holdout review missing")
        require(eligibility.get("all_current_ledgers_reconciled") is True, "Consumption ledgers not reconciled")
        source_paths = set()
        for ref in eligibility["sources"]:
            artifact(root, ref)
            source_paths.add(ref["path"])
        require(policy["mandatory_exclusion_source"] in source_paths, "Mandatory exclusion source missing")
        exclusions = set(policy["excluded_task_ids"])
        exclusions.update(read_json(root / policy["mandatory_exclusion_source"])["excluded_task_ids"])
        exclusions.update(eligibility["excluded_task_ids"])
        task_rows = eligibility["tasks"]
        tasks = {item["task_id"]: item for item in task_rows}
        require(len(tasks) == len(task_rows), "Duplicate eligibility task")
        created = timestamp(plan["created_at_utc"])
        require(timestamp(eligibility["reviewed_at_utc"]) <= created, "Eligibility review was not pre-run")
        stage_tasks, schedules = {}, {}
        for stage in STAGES:
            task_ids = plan["stages"][stage]["task_ids"]
            require(len(task_ids) == len(set(task_ids)), "Duplicate task inflated panel size")
            stage_tasks[stage] = set(task_ids)
            require(len(task_ids) >= policy[f"{stage}_min_tasks"], f"{stage}: insufficient distinct tasks")
            require(not set(task_ids) & exclusions, f"{stage}: excluded/quarantined task")
            for task_id in task_ids:
                row = tasks[task_id]
                require(row.get("allowed") is True and row.get("holdout") is False, "Task is not admissible")
                require(row["task_type"] in {"existing", "new", "mixed", "unknown"}, "Unknown task-type encoding")
                if stage == "validation":
                    require(row.get("used_for_design") is False and row.get("fresh_for_validation") is True,
                            "Validation task already influenced candidate design/selection")
            require(len({tasks[t]["repository"] for t in task_ids}) >= policy[f"{stage}_min_repositories"],
                    f"{stage}: insufficient repository coverage")
            order = plan["stages"][stage]["order"]
            keys = [(x["task_id"], x["arm"], x["trial"]) for x in order]
            expected = {(t, a, trial) for t in task_ids for a in ARMS
                        for trial in range(1, policy["trials_per_task"] + 1)}
            require(len(keys) == len(expected) and set(keys) == expected, "Schedule missing, duplicated or extra arms")
            require([x[2] for x in keys] == sorted(x[2] for x in keys), "Repeat starts before first panel finishes")
            first_arms = set()
            for offset in range(0, len(keys), 2):
                first, second = keys[offset:offset+2]
                require(first[0] == second[0] and first[2] == second[2] and {first[1], second[1]} == set(ARMS),
                        "Controls must be adjacent matched pairs")
                first_arms.add(first[1])
            require(first_arms == set(ARMS), "Arm order must be counterbalanced")
            schedules[stage] = keys
        require(not stage_tasks["screen"] & stage_tasks["validation"], "Screen/validation overlap")
        require(not set(plan["design_task_ids"]) & stage_tasks["validation"], "Validation overlaps design history")
        indexed, run_ids, verdict_paths, trace_paths = {}, set(), set(), set()
        for run in evidence["runs"]:
            key = (run["stage"], run["task_id"], run["arm"], run["trial"])
            require(key not in indexed and run["run_id"] not in run_ids, "Duplicate run/arm")
            require(run["verdict"]["path"] not in verdict_paths and run["trace"]["path"] not in trace_paths,
                    "A repeated run reused an earlier verdict or trace")
            run_ids.add(run["run_id"])
            verdict_paths.add(run["verdict"]["path"])
            trace_paths.add(run["trace"]["path"])
            binding = artifact(root, run["binding"], True)
            require(binding["plan_sha256"] == plan_hash and
                    (binding["stage"], binding["task_id"], binding["arm"], binding["trial"]) == key,
                    "Run identity/plan mismatch")
            require(binding["artifact_files"] == (candidate if run["arm"] == "candidate" else baseline),
                    "Candidate/control drift across runs")
            require(binding["runtime_sha256"] == plan["runtime"]["sha256"] and
                    binding["evaluator_sha256"] == plan["evaluator"]["sha256"], "Runtime/evaluator drift")
            start, end = timestamp(binding["started_at_utc"]), timestamp(binding["finished_at_utc"])
            require(created < start <= end, "Plan was not frozen before inference or timestamps are invalid")
            artifact(root, run["trace"])
            verifier = artifact(root, run["verifier"], True)
            require(verifier.get("qualified") is True and verifier["task_id"] == run["task_id"] and
                    verifier["evaluator_sha256"] == plan["evaluator"]["sha256"], "Unqualified/wrong verifier")
            verdict = artifact(root, run["verdict"], True)
            require(run["status"] in {"PASS", "FAIL"}, f"Unqualified outcome: {run['status']}")
            require(verdict["outcome"] == "one-task-completed" and verdict.get("modelDeliveryQualified") is True,
                    "Infrastructure/model-delivery failure is not a solver result")
            native = verdict["result"]
            require(native["instance_id"] == run["task_id"] and type(native["resolved"]) is bool,
                    "Wrong or unknown native outcome")
            require(type(native["test_exit_code"]) is int, "Verifier exit code is not an integer")
            error = native.get("error")
            require(error in (None, "") or (not native["resolved"] and isinstance(error, str) and
                    error.startswith(("Agent exceeded turns budget", "Agent exceeded session timeout"))),
                    "Source error needs explicit adjudication; do not count it as a solver failure")
            passed = native["resolved"] is True and native["test_exit_code"] == 0
            require(native["resolved"] == (native["test_exit_code"] == 0), "Native resolution and verifier exit code disagree")
            require((run["status"] == "PASS") == passed, "PASS/FAIL contradicts source verdict")
            require(passed or native["test_exit_code"] in (1, 124), "FAIL lacks a valid verifier outcome")
            require(run.get("metrics_measured") is True and verdict.get("physicalUsageComplete") is True,
                    "Incomplete/estimated resource evidence")
            for metric in METRICS:
                number(run["metrics"][metric])
            usage = artifact(root, run["usage"], True)
            require(usage.get("measurement") == "observed" and usage["run_id"] == run["run_id"] and
                    usage["trace_sha256"] == run["trace"]["sha256"] and
                    all(usage[metric] == run["metrics"][metric] for metric in METRICS),
                    "Resource metrics are not bound to this run's observed usage receipt")
            require(run["metrics"]["physical_model_calls"] == verdict["physicalRequests"], "Physical call count mismatch")
            require(run["metrics"]["wall_seconds"] == verdict["elapsed_seconds"], "Wall-time measurement mismatch")
            require(run.get("anomalies_reviewed") is True, "Unreviewed diagnostic/termination/budget anomalies")
            if run["arm"] == "candidate":
                require(verdict.get("modelProtocolFailure") is False and verdict.get("contextLimitFailure") is False
                        and verdict.get("outputLimitHits") == 0, "Candidate protocol/context/output-limit failure")
            indexed[key] = {**run, "start": start, "end": end}
        expected_keys = {(stage, *key) for stage in STAGES for key in schedules[stage]}
        require(set(indexed) == expected_keys, "Incomplete or unscheduled cohort; do not drop failed attempts")
        previous_end = created
        stable_validation_wins = set()
        for stage in STAGES:
            outcomes, win_trials, baseline_passes, costs = Counter(), Counter(), set(), []
            for key in schedules[stage]:
                row = indexed[(stage, *key)]
                require(row["start"] >= previous_end, "Run ordering/phase sequencing differs from frozen schedule")
                previous_end = row["end"]
            for task_id in stage_tasks[stage]:
                for trial in range(1, policy["trials_per_task"] + 1):
                    b, c = (indexed[(stage, task_id, arm, trial)] for arm in ARMS)
                    if b["status"] == "PASS":
                        baseline_passes.add(task_id)
                    category = ("win" if b["status"] == "FAIL" and c["status"] == "PASS" else
                                "loss" if b["status"] == "PASS" and c["status"] == "FAIL" else "tie")
                    outcomes[category] += 1
                    if category == "win":
                        win_trials[task_id] += 1
                    if b["status"] == c["status"] == "PASS":
                        ratios = {m: c["metrics"][m] / b["metrics"][m] for m in METRICS}
                        costs.append(ratios)
                        if any(v > policy["max_joint_success_cost_ratio"] for v in ratios.values()):
                            result["blockers"].append(f"{stage}/{task_id}/{trial}: joint-success cost regression")
            stable = {t for t, count in win_trials.items() if count == policy["trials_per_task"]}
            result["stages"][stage] = {
                "distinct_tasks": len(stage_tasks[stage]), "paired_trials": sum(outcomes.values()),
                "outcomes": dict(outcomes), "stable_win_tasks": sorted(stable),
                "repositories": sorted({tasks[t]["repository"] for t in stage_tasks[stage]}),
                "task_types": dict(Counter(tasks[t]["task_type"] for t in stage_tasks[stage])),
                "joint_success_median_cost_ratios": {m: statistics.median(x[m] for x in costs) if costs else None for m in METRICS},
            }
            if outcomes["loss"] > policy["maximum_paired_losses"]:
                result["blockers"].append(f"{stage}: paired regression(s), even if aggregate score improved")
            if not stable:
                result["blockers"].append(f"{stage}: no repeated task-level win")
            if stage == "validation":
                stable_validation_wins = stable
                if len(stable) < policy["validation_min_repeated_win_tasks"] or len({tasks[t]["repository"] for t in stable}) < policy["validation_min_winning_repositories"]:
                    result["blockers"].append("Validation gain is too small or concentrated in one repository")
                if len(baseline_passes) < policy["validation_min_baseline_pass_tasks"]:
                    result["blockers"].append("Insufficient baseline-solved validation regression controls")
        mechanism = check_review(root, evidence["reviews"]["mechanism"], candidate, previous_end, "Mechanism")
        require(mechanism.get("counterexamples_reviewed") is True and mechanism.get("claims_match_observed_behavior") is True,
                "Mechanism/counterexample evidence is incomplete")
        require(stable_validation_wins <= set(mechanism["covered_task_ids"]), "Winning behavior not reviewed")
        require(len(mechanism["trace_refs"]) >= 2, "Mechanism review lacks trace event references")
        reviewed_pairs = set()
        traces_to_runs = {row["trace"]["path"]: row for row in indexed.values()}
        for event_ref in mechanism["trace_refs"]:
            require(event_ref["trace"]["path"] in trace_paths and bool(event_ref["events"]), "Review is not tied to these target-model traces")
            reviewed_run = traces_to_runs[event_ref["trace"]["path"]]
            require(event_ref["trace"] == reviewed_run["trace"], "Review trace identity differs from run evidence")
            if reviewed_run["stage"] == "validation":
                reviewed_pairs.add((reviewed_run["task_id"], reviewed_run["arm"]))
            artifact(root, event_ref["trace"])
        require({(task, arm) for task in stable_validation_wins for arm in ARMS} <= reviewed_pairs,
                "Each claimed validation win needs baseline and candidate trace event references")
        fidelity = check_review(root, evidence["reviews"]["fidelity"], candidate, previous_end, "Fidelity")
        require(bool(fidelity.get("limitations")), "Local/hosted limitations must be explicit")
        compile_receipt = artifact(root, evidence["compile_receipt"], True)
        require(compile_receipt.get("compiled") is True and compile_receipt["archive_sha256"] == archive_hash
                and compile_receipt["member_sha256"] == candidate, "Compilation is not bound to this exact archive")
        if not result["blockers"]:
            result["decision"] = "READY_FOR_HOSTED_EXPERIMENT"
        if evidence.get("hosted"):
            hosted = artifact(root, evidence["hosted"], True)
            require(hosted["archive_sha256"] == archive_hash, "Hosted result belongs to another archive")
            baseline_score = registry["retained_baseline"]["public_score"]
            if hosted["status"] != "SubmissionStatus.COMPLETE" or hosted.get("error_description") or hosted.get("public_score") is None:
                result["blockers"].append("Hosted outcome pending, errored or unscored")
            elif type(hosted["public_score"]) not in (int, float) or not math.isfinite(hosted["public_score"]) or hosted["public_score"] <= baseline_score:
                result["blockers"].append("Hosted score does not improve retained baseline")
            elif not result["blockers"]:
                result["promotion_review_ready"] = True
                result["decision"] = "READY_FOR_PROMOTION_REVIEW"
        if result["blockers"]:
            result["decision"] = "BLOCKED"
    except (KeyError, TypeError, ValueError, OSError, zipfile.BadZipFile) as error:
        result["blockers"].append(str(error))
        result["decision"] = "BLOCKED"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.plan, args.evidence, args.archive)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["decision"] != "BLOCKED" else 2)


if __name__ == "__main__":
    main()
