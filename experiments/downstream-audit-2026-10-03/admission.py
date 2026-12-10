"""Record an evidence-grade decision, not an invented candidate or accuracy claim."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    audit = json.loads((HERE / "audit-r2.json").read_text(encoding="utf-8"))
    frozen = json.loads((HERE / "frozen-inputs.json").read_text(encoding="utf-8"))
    policy = json.loads((ROOT / "experiments/process-v1/policy.json").read_text(encoding="utf-8"))
    rows = [row for row in audit["runs"] if row["stratum"].startswith("comparison_")]
    failed = [row for row in rows if row["qualified_outcome"] == "FAIL"]
    dimensions = ["direct_evidence", "independent_corroboration", "shippability_and_parity", "risk_adjusted_value", "generalization"]

    def links(group, stages):
        return [event["trace_reference"] for row in group for event in row["timeline"] if event.get("stage") in stages]

    budget_rows = [row for row in failed if row["budget_terminal"]]
    integrity_rows = [row for row in rows if row["scratch_only"] or row["tool_text_filenames"]]
    mechanisms = [
        {
            "id": "diagnostic_evidence_checkpoint", "failure_class_rank": 1,
            "mechanism": "Require an observable issue-specific baseline-fail/repaired-pass diagnostic before treating a repair as verified.",
            "hypothesis": "A diagnostic-evidence checkpoint improves unresolved downstream repairs by rejecting weak or irrelevant local success evidence.",
            "affected_failed_runs": len(failed), "affected_failed_tasks": sorted({row["task_id"] for row in failed}),
            "scores": [2, 2, 3, 2, 2],
            "score_reasons": [
                "Five failed runs have diagnostic attempts but remain unresolved; this is a descriptive gap, not proof of which predicate is deficient.",
                "Historical taxonomy reuses these trajectories. One passing-suite failure and one passing-suite success do not causally isolate this checkpoint.",
                "The official LlmAgent can express instructions with registered read/run/edit/status/submit tools; toy compilation passes. Target-model adherence and runtime parity are unqualified.",
                "Extra diagnostic calls could crowd out a correct repair inside four minutes; six passing runs have no visible formal test-suite pass.",
                "All failed tasks are Rich and no disjoint candidate benefit exists; ad-hoc zero-exit scripts may contain meaningful checks not established by counts alone.",
            ],
            "evidence_refs": links(failed, {"diagnostic", "edit", "submission"}),
            "counterexamples": [
                {"task_id": row["task_id"], "run_id": row["run_id"], "finding": "Verifier PASS without a recorded formal test-suite pass", "refs": links([row], {"diagnostic", "submission"})}
                for row in rows if row["qualified_outcome"] == "PASS" and row["observed_test_passes"] == 0
            ] + [{"task_id": "rich_4006", "finding": "First pass: 56 local cells tests passed, preserved verifier still failed.",
                   "refs": [event["trace_reference"] for row in failed if row["task_id"] == "rich_4006" for event in row["timeline"]
                            if event.get("result_category") == "OBSERVED_TEST_PASS"]}],
            "alternatives": ["The patch has a semantic defect outside the chosen local test coverage.", "Existing ad-hoc diagnostics are adequate but the implementation is incomplete."],
            "refutation": "On a permitted paired study, the checkpoint increases diagnostic evidence but yields no strict repeatable gain, or loses a baseline-solved task.",
            "cost_risk": "Additional root calls and diagnostic execution consume the fixed time/turn budget.",
            "missing_evidence": "A faithful issue-specific predicate and controlled evidence that the checkpoint changes behavior beneficially, beyond this single-repository failure cohort.",
        },
        {
            "id": "budget_aware_verification_checkpoint", "failure_class_rank": 2,
            "mechanism": "Use existing status/budget information to reserve a final verification and submission phase rather than continue diagnostic churn to exhaustion.",
            "hypothesis": "A budget-aware checkpoint moves a useful source edit early enough for a final correction and improves strict outcomes within unchanged limits.",
            "affected_failed_runs": len(budget_rows), "affected_failed_tasks": sorted({row["task_id"] for row in budget_rows}),
            "scores": [3, 2, 3, 3, 2],
            "score_reasons": [
                "Four failed runs across three tasks have explicit budget terminal errors; Rich 3934 ends at 40 calls with no diagnostic after its last source edit.",
                "Native results and timelines corroborate the occurrence, but they are two views of the same runs. No independent intervention/control proves budget allocation caused the loss.",
                "Existing organizer tools and LlmAgent instructions support a checkpoint; structural primitives compile but behavioral resource contracts are unqualified.",
                "A bounded checkpoint has plausible value under unchanged caps, with paired no-loss/cost guardrails. This is a risk grade, not measured savings.",
                "Three successful runs also reach 40 root calls; all affected failures are Rich and repeated Rich 4006 is one task.",
            ],
            "evidence_refs": links(budget_rows, {"diagnostic", "edit", "submission"}),
            "counterexamples": [
                {"task_id": row["task_id"], "run_id": row["run_id"], "finding": "Verifier PASS at the 40-call limit", "refs": links([row], {"edit", "diagnostic", "submission"})}
                for row in rows if row["qualified_outcome"] == "PASS" and row["root_call_limit_reached"]
            ],
            "alternatives": ["Wrong diagnosis or patch quality caused both churn and exhaustion.", "Earlier stopping preserves an incomplete patch rather than enabling a correction."],
            "refutation": "A paired checkpoint study stops earlier without improving strict resolution, or sacrifices a late baseline win.",
            "cost_risk": "Status calls and phase changes have overhead; a hard early cutoff can lose correct late repairs.",
            "missing_evidence": "Independent support for a useful intervention point and target-model adherence; evidence separating exhaustion as a cause from exhaustion as a consequence of a wrong repair.",
        },
        {
            "id": "pre_submit_diff_integrity_checkpoint", "failure_class_rank": 3,
            "mechanism": "Inspect the agent-generated final diff for implementation coverage and unexpected tool-text/scratch paths before submitting.",
            "hypothesis": "A final diff-integrity checkpoint removes observed patch-integrity defects without losing correct task repairs.",
            "affected_failed_runs": sum(row["qualified_outcome"] == "FAIL" for row in integrity_rows),
            "affected_failed_tasks": sorted({row["task_id"] for row in integrity_rows if row["qualified_outcome"] == "FAIL"}),
            "scores": [2, 2, 3, 3, 2],
            "score_reasons": [
                "One scratch-only failure and one contaminated-filename failure exist. This does not prove cleanup supplies the absent semantic repair.",
                "The historical E09 primitive proves /tmp can avoid Git pollution, not that a diff checkpoint changes model behavior or task outcomes.",
                "Existing run_command/get_status and instructions can inspect agent-authored diffs. No custom registry or evaluator weakening is required.",
                "A bounded review is plausible, but cleanup can accidentally remove required files; source-free patches can reflect legitimate creation tasks outside this cohort.",
                "The defect appears in two failed tasks and one passing task, all Rich; no disjoint benefit has been demonstrated.",
            ],
            "evidence_refs": links(integrity_rows, {"edit", "patch_inspection", "submission"}),
            "counterexamples": [{"task_id": row["task_id"], "run_id": row["run_id"],
                                   "finding": "Verifier PASS despite tool-text filename metadata", "refs": links([row], {"edit", "submission"})}
                                  for row in integrity_rows if row["qualified_outcome"] == "PASS"],
            "alternatives": ["Path contamination is incidental to the failing semantic repair.", "The scratch-only run never developed a correct implementation; hygiene alone cannot fix it."],
            "refutation": "Cleaned patches remain unresolved or a valid baseline change is removed.",
            "cost_risk": "Diff review consumes calls; model-directed cleanup can damage a correct patch.",
            "missing_evidence": "Controlled evidence that a legal checkpoint repairs these defects and improves strict outcomes without removing legitimate changes.",
        },
    ]
    for mechanism in mechanisms:
        mechanism["dimension_names"] = dimensions
        mechanism["total"] = sum(mechanism["scores"])
        mechanism["hard_disqualifiers"] = []
        mechanism["admitted"] = (mechanism["total"] >= policy["confidence_total_min"]
                                 and min(mechanism["scores"]) >= policy["confidence_dimension_min"])
        mechanism["permitted_next_action"] = "Record missing evidence; no candidate implementation or hot run"
    ranked = sorted(mechanisms, key=lambda item: (-item["total"], item["failure_class_rank"]))
    assert not any(item["admitted"] for item in mechanisms)
    refs = ["audit-r2.json", "frozen-inputs.json", "compiler-controls.json", "callback-controls.json"]
    decision = {
        "schema_version": 1, "decided_at_utc": datetime.now(timezone.utc).isoformat(),
        "decision": "NO_GO_INSUFFICIENT_EVIDENCE", "selected_candidate": None,
        "rubric_sha256": digest(ROOT / "CONFIDENCE_RUBRIC.md"), "policy_sha256": digest(ROOT / "experiments/process-v1/policy.json"),
        "admission_minimum": {"total": 18, "dimension": 3}, "mechanisms": mechanisms,
        "score_ranking": [item["id"] for item in ranked], "highest_total": ranked[0]["total"],
        "ineligible_avenues": [
            {"id": "unknown_tool_or_patch_capture_remedy", "reason": "Public harness defects reproduce synthetically, but neither occurs in the 12 comparison runs. Private runner patches are not shippable agent interventions."},
            {"id": "custom_recovery_callback", "reason": "on_tool_error_callbacks is rejected; before_tool_callbacks names are ignored without a registry on the actual public general-harness path. No active organizer recovery callable is established."},
            {"id": "AgentTool_delegation", "reason": "Existing six budget/lifecycle/output safety failures remain disqualifying; unchanged ADK wheel is not evidence of repair."},
            {"id": "already_fixed_v28_arguments", "reason": "Numeric-string handling and nullable schema/reasoning serialization improved upstream. Do not rebrand them as a new candidate mechanism or claim task lift."},
        ],
        "eligibility": {"known_sources_reconciled": True, "holdout_exclusion_attestation": None,
                        "fresh_validation_cohort": None, "status": "NOT_READY_NO_QUALIFIED_METADATA_EXPORT_IDENTIFIED",
                        "design_task_ids": frozen["design_exposed_task_ids"]},
        "blockers": [
            "No mechanism reaches 18/25 with every dimension >=3; strongest is 13/25 with independent corroboration and generalization at 2.",
            "No candidate-level controlled target-model BEFORE/AFTER benefit or exact current-runtime behavioral evidence exists.",
            "No qualified metadata-only fresh-validation/holdout-exclusion attestation was identified in reconciled process sources.",
        ],
        "package": {"archive": None, "candidate_bundle": None, "candidate_compile_receipt": None, "status": "NOT_CREATED_ADMISSION_FAILED"},
        "screen": {"task_ids": [], "schedule": [], "status": "NOT_FROZEN_ADMISSION_FAILED"},
        "validation": {"task_ids": [], "status": "NOT_RESERVED_ADMISSION_AND_ELIGIBILITY_FAILED"},
        "next_research_question": "On the already-consumed Rich 4006 first/repeat and Rich 3934 traces, what faithful observable predicate and correction opportunity were available before budget exhaustion, and does exhaustion explain the failure or merely follow an incorrect repair? A permitted targeted evidence export/review is needed; this decision authorizes no new task run.",
        "evidence_refs": [{"path": (HERE / name).relative_to(ROOT).as_posix(), "sha256": digest(HERE / name)} for name in refs]
                         + [{"path": name, "sha256": digest(ROOT / name)} for name in ["E09_PREFLIGHT_REPORT_2026-09-26.md", "AGENTTOOL_CPU_REPORT_2026-09-26.md"]],
        "inference_calls": 0, "fresh_tasks_selected": 0, "uploads": 0,
    }
    assert decision["rubric_sha256"] == policy["confidence_rubric_sha256"]
    with (HERE / "admission.json").open("x", encoding="utf-8") as stream:
        json.dump(decision, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"decision": decision["decision"], "scores": [(item["id"], item["scores"], item["total"]) for item in ranked],
                      "blockers": decision["blockers"]}, indent=2))


if __name__ == "__main__":
    main()
