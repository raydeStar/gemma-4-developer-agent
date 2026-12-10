"""Record the public contract addendum and close the read-only research boundary."""
import json
from datetime import datetime, timezone
from pathlib import Path

from recover import HERE, ROOT, OLD, RECENT, digest, load


def write(name, value):
    with (HERE / name).open("x", encoding="utf-8") as output:
        if isinstance(value, str):
            output.write(value)
        else:
            json.dump(value, output, indent=2)
            output.write("\n")


def main():
    frozen = load(HERE / "frozen-inputs.json")
    issues = load(HERE / "public-issues.json")
    mapping = load(HERE / "contract-probe-map.json")
    eligibility = load(HERE / "eligibility-reconciliation.json")
    safety = load(HERE / "synthetic-test-receipt.json")
    contract_tests = load(HERE / "contract-map-test-receipt.json")
    assert safety["successful"] and safety["tests_run"] == 10
    assert safety["recovery_source_sha256"] == digest(HERE / "recover.py")
    assert safety["test_source_sha256"] == digest(HERE / "test_recover.py")
    assert issues["fetcher_sha256"] == digest(HERE / "recover.py")
    assert contract_tests["successful"] and contract_tests["tests_run"] == 3
    assert contract_tests["map_source_sha256"] == digest(HERE / "map_contracts.py")
    assert contract_tests["test_source_sha256"] == digest(HERE / "test_contract_map.py")
    assert mapping["script_sha256"] == digest(HERE / "map_contracts.py")
    assert mapping["public_source_receipt_sha256"] == digest(HERE / "public-issues.json")
    assert all(issue["status"] == "RECOVERED" and issue["http_status"] == 200 and issue["attempts"] == 1 for issue in issues["issues"])
    assert len(mapping["runs"]) == 3
    assert not next(row for row in mapping["runs"] if row["task_id"] == "rich_3934")["possible_group_constructor_observed"]
    assert all(not row["ansi_escape_literal_observed"] for row in mapping["runs"] if row["task_id"] == "rich_4006")
    assert eligibility["distinct_metadata_task_ids"] == 14 and eligibility["consumed_or_excluded_tasks"] == 10
    assert eligibility["eligible_validation_tasks"] == 0
    for source in eligibility["sources"]:
        assert digest(ROOT / source["path"]) == source["sha256"]
    old_admission = load(OLD / "admission.json")
    diagnostic = next(row for row in old_admission["mechanisms"] if row["id"] == "diagnostic_evidence_checkpoint")
    addendum = {"schema_version": 1, "decision": "NO_GO_ADMISSION_AND_ELIGIBILITY_UNMET",
                "prior_admission_sha256": digest(OLD / "admission.json"), "prior_research_sha256": digest(RECENT / "research-decision.json"),
                "mechanism": diagnostic["id"], "mechanism_implementation_changed": False,
                "dimension_order": diagnostic["dimension_names"], "previous_scores": diagnostic["scores"],
                "current_scores": [3, 3, 3, 2, 2], "previous_total": diagnostic["total"], "current_total": 13,
                "score_reasons": [
                    "Observed probe/contract mismatch occurs across both distinct Rich failure tasks; descriptive correlation, not causal isolation.",
                    "Original public issue reports independently establish the user-facing failure targets and expose limitations of the preserved probes.",
                    "Generic instructions and six registered tools remain legal but exact model behavior and current local/hosted fidelity are unqualified.",
                    "More reproduction and verification can consume a budget already exhausted on failures and risk correct late baseline wins; benefit is unmeasured.",
                    "Both failed tasks remain Rich, all reviewed model trajectories are design-exposed, and no disjoint intervention benefit is demonstrated."],
                "hard_disqualifiers": [], "admitted": False, "current_highest_total": 13,
                "admission_minimum": old_admission["admission_minimum"],
                "public_contract_scope": "Behavioral targets clarified; exact mode and full semantic acceptance oracle remain incomplete",
                "independent_candidate_benefit": None, "fresh_validation_attestation": None,
                "eligible_validation_tasks_from_reconciled_metadata": 0,
                "additional_noneliminated_metadata_ids": eligibility["distinct_metadata_task_ids"] - eligibility["consumed_or_excluded_tasks"],
                "candidate_created": False, "task_ids_reserved": [], "inference_calls": 0, "uploads": 0,
                "boundary": "No further repetition of these static reviews can by itself establish beneficial target-model intervention or trustworthy fresh-task eligibility"}
    write("admission-addendum.json", addendum)
    contracts = {
        "schema_version": 1, "complete_evaluator_oracle": False,
        "contracts": [
            {"task_id": "rich_4006", "source_url": "https://github.com/Textualize/rich/issues/3958",
             "target": "Printing strings containing ANSI escape sequences must not hang.",
             "scope_limit": "The original report does not require automatic ANSI formatting; redacted configuration and full grapheme semantics are not reconstructed.",
             "observed_probe_gap": "No actual ANSI escape literal in the recovered agent-authored probe forms; formal suite coverage unknown.",
             "safe_future_predicate_requirement": "A bounded baseline reproduction should cover the reported public operation and preserve the same actual input through recheck; no test body or candidate is supplied."},
            {"task_id": "rich_3934", "source_url": "https://github.com/Textualize/rich/issues/3796",
             "target": "An empty live display should not leave a spurious newline after its contents disappear under the reporter's intended configuration.",
             "scope_limit": "Exact mode/configuration and terminal rendering oracle are not recovered from removed code or screenshots.",
             "observed_probe_gap": "No Group constructor observed in recovered generated probes; unsupported-list runtime errors are not the reported newline regression.",
             "safe_future_predicate_requirement": "A relevant visible check must observe final terminal/output behavior of an empty grouped render, not merely whether an arbitrary object raises; no test body or candidate is supplied."}],
        "public_source_sha256": digest(HERE / "public-issues.json"),
        "probe_mapping_sha256": digest(HERE / "contract-probe-map.json"),
        "comments_prs_patches_tests_images_opened": False, "case_content_added_to_candidate": False}
    write("contracts.json", contracts)
    write("REPORT.md", """# Public contract recovery and eligibility reconciliation

**The public behavior targets are now clear enough to identify a reproduction gap. Candidate admission and validation eligibility remain unmet.** We recovered original-body prose for the two public issue links already supplied to the consumed Rich tasks, with source/code/solution content removed before review. We did not open comments, linked PRs, commits, patches, tests, attachments or screenshots. This closes the vague-task-title gap at the behavior-class level, not the full evaluator contract.

## What the original reporters required

**Rich 4006:** the reported regression is a hang when printing a string that contains ANSI escape sequences. Prior behavior printed without hanging; correct automatic ANSI styling was not the required behavior. This supports a bounded public-operation termination check, while leaving full Unicode/grapheme semantics and exact configuration unqualified. [Original Rich issue 3958](https://github.com/Textualize/rich/issues/3958)

**Rich 3934:** the reported regression is an unwanted newline after a live display becomes empty. The use case removes completed progress renderables until the group is empty. The public prose distinguishes this from an arbitrary object being rejected as unrenderable; exact mode/configuration and terminal-screen details remain unqualified because code and screenshots were removed. [Original Rich issue 3796](https://github.com/Textualize/rich/issues/3796)

`contracts.json` records these bounded targets, their limitations and source identities. `public-issues.json` is a research source capture, not promotion-gate evidence or an instruction bundle. It binds one successful HTTP request per issue, response/body hashes, timestamps, ETags and redaction hashes. Raw bodies and removed content were not saved. No expected patch, test predicate or task-specific case was inserted into a candidate.

## What the preserved agent probes covered

The static map covers Rich 4006 first/repeat and Rich 3934: three existing runs on two distinct Rich tasks. It analyzes recorded agent-generated Python files, heredocs and inline Python only; it neither executes them nor reconstructs the formal suite or repository source.

- Neither recovered Rich 4006 probe set contains an actual ANSI escape literal. The probes exercise related zero-width/Unicode cases, including the already-recorded disabled case, temporary literal-escape drift and late timeout. Related inner-function failures can be useful evidence, but do not prove coverage of the public Console-level regression. ANSI input constructed dynamically or covered inside the formal suite remains UNKNOWN.
- Rich 3934's recorded generated probe forms contain no Group constructor, including alias-aware detection. Its unsupported-list exceptions do not establish the empty-group final-newline regression. A completed visible exception therefore cannot be treated as the faithful issue predicate simply because it happened before the turn limit.
- Rich 4006 first still passed 56 local tests before task FAIL. Rich 3934 still has a final source edit followed by a budget-rejected recheck. These historical outcomes and the prior counterexamples remain unchanged; the new issue prose does not retroactively diagnose the exact verifier failure.

`contract-probe-map.json` binds all event references and derived call/literal flags. A missing syntactic feature is not proof that every possible runtime path lacks that feature. It is a concrete limit of the inspected probe forms.

## Metadata eligibility result

The known workspace ledgers and current exclusion sources are reconciled. Filename discovery in experiments, benchmarks and official/probes identifies no preexisting eligibility/attestation-shaped export in the searched scope. This is not a claim that none exists elsewhere.

Only identity/repository fields from three historical manifests were used: candidates-v2, dev-v1 and dev-v2. Their union contains **14 distinct task IDs across four repositories**. **Ten are already consumed or currently excluded.** Four are not eliminated by those particular records, but absence from those records is not a freshness or holdout attestation. No task content was opened or task ID reserved.

**Zero tasks are qualified for fresh validation from these metadata sources.** All lack reviewer-bound complete source reconciliation and opaque holdout exclusion. The four noneliminated metadata identities are also fewer than the minimum six-task cohort. Their historical selection/source fields do not establish current eligibility. The old manifests remain historical; an excluded ID appearing there is not restored to eligibility. Holdout-v1 was not opened.

`eligibility-reconciliation.json` preserves every source hash, identity-level blocker and search-scope limit. `all_possible_sources_reconciled` remains false; no unknown was replaced with a true attestation. Existing metadata is useful for exclusion, not sufficient for validation admission.

## Admission addendum and the remaining evidence boundary

The unchanged diagnostic-evidence checkpoint is reassessed with the frozen rubric:

| Dimension | Previous | Current | Why |
|---|---|---|---|
| Direct evidence | 2 | 3 | Probe/contract mismatch is observed in both distinct failed Rich tasks |
| Independent corroboration | 2 | 3 | Original public bug reports establish behavioral targets independently of model output |
| Shippability and parity | 3 | 3 | Generic instructions and existing tools are legal; exact behavior and current runtime fidelity are unqualified |
| Risk-adjusted value | 2 | 2 | Additional checks consume scarce time/turns; target-model gain is unmeasured |
| Generalization | 2 | 2 | All failed tasks remain Rich; no disjoint intervention benefit exists |
| **Total** | **11/25** | **13/25** | Still below admission, with dimensions below 3 |

These are evidence grades, not probabilities. The strongest prior budget hypothesis also remains 13/25. `admission-addendum.json` binds the old 11-point assessment and the new independent sources; earlier decisions are preserved rather than rewritten. No candidate has been selected or implemented after this assessment.

Under the unchanged rubric, 0–13 is stop. The remaining gaps are now specific: **independent evidence of a beneficial target-model intervention**, and **a trustworthy metadata-only fresh-validation export with complete consumption/exclusion review and opaque holdout exclusion**. Further reclassification of these same runs cannot manufacture either. A future research proposal must name genuinely new evidence and pass admission before any separately authorized GPU screen; no exploratory exception is assumed.

## Verification and preservation

Thirteen new synthetic CPU tests pass: ten sanitizer/PR-rejection/metadata-attestation controls, then three probe-map controls for constructor aliases, comments versus calls, and actual ANSI versus literal escape labels. Actual recovery was two read-only public API requests with no automatic retry. Historical commands were not run.

Final preservation verifies the 91 original protected files, 69 runtime-audit artifacts, 35 downstream-study artifacts, 13 targeted-review artifacts and both prior manifests, plus the 56 frozen inventory source references. Policy, rubric, B00, ledgers and prior conclusions remain unchanged. No inference, service, Docker task, fresh task, evaluator, dependency upgrade, upload or separate-project edit occurred. The manifest binds every new artifact and the source receipts.
""")
    prior = load(OLD / "frozen-inputs.json")
    preservation = {}
    for group in ["inventory_source_checks", "source_refs", "protected_files", "runtime_artifacts"]:
        for ref in prior[group]:
            assert digest(ROOT / ref["path"]) == ref["sha256"]
        preservation[group] = {"checked": len(prior[group]), "mismatches": 0}
    for directory in [OLD, RECENT]:
        saved = next(group for group in frozen["preservation"] if group["group"] == directory.name)
        assert saved["manifest_sha256"] == digest(directory / "manifest.json")
        manifest = load(directory / "manifest.json")
        for ref in manifest["artifacts"]:
            assert digest(ROOT / ref["path"]) == ref["sha256"]
        preservation[directory.name] = {"checked": len(manifest["artifacts"]), "mismatches": 0}
    for ref in frozen["ledger_refs"]:
        assert digest(ROOT / ref["path"]) == ref["sha256"]
    assert digest(HERE / "PLAN.md") == frozen["plan_sha256"]
    artifacts = [{"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path)}
                 for path in sorted(HERE.iterdir()) if path.is_file() and path.name != "manifest.json"]
    write("manifest.json", {"schema_version": 1, "finished_at_utc": datetime.now(timezone.utc).isoformat(),
          "decision": addendum["decision"], "authoritative_report": "experiments/public-contract-2026-10-03/REPORT.md",
          "highest_admission_score": 13, "synthetic_tests_passed": 13, "public_issue_requests": 2,
          "eligible_validation_tasks": 0, "candidate_created": False, "preservation": preservation,
          "artifacts": artifacts, "inference_calls": 0, "fresh_tasks_consumed": 0, "uploads": 0})
    for ref in artifacts:
        assert digest(ROOT / ref["path"]) == ref["sha256"]
    print(json.dumps({"decision": addendum["decision"], "diagnostic_score": 13, "public_contracts_recovered": 2,
                      "historical_metadata_ids": 14, "not_eliminated_but_unqualified": 4,
                      "eligible_validation_tasks": 0, "synthetic_tests": 13, "integrity_mismatches": 0}, indent=2))
    print("The behavior target is clearer. The butler still cannot sign an unwritten attestation.")


if __name__ == "__main__":
    main()
