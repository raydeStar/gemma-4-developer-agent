"""Append the research answer and verify every prior preservation boundary."""
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from freeze import HERE, ROOT, OLD, digest, load


def write(name, value):
    with (HERE / name).open("x", encoding="utf-8") as output:
        if isinstance(value, str):
            output.write(value)
        else:
            json.dump(value, output, indent=2)
            output.write("\n")


def main():
    frozen = load(HERE / "frozen-inputs.json")
    review = load(HERE / "review.json")
    assert review["review_script_sha256"] == digest(HERE / "review.py")
    assert review["frozen_inputs_sha256"] == digest(HERE / "frozen-inputs.json")
    tests = load(HERE / "synthetic-test-receipt.json")
    assert tests["successful"] and tests["tests_run"] == 13
    assert tests["review_source_sha256"] == digest(HERE / "review.py")
    assert tests["test_source_sha256"] == digest(HERE / "test_review.py")
    prior_manifest = load(OLD / "manifest.json")
    assert digest(OLD / "manifest.json") == frozen["prior_manifest_sha256"]
    prior_freeze = load(OLD / "frozen-inputs.json")
    groups = {key: prior_freeze[key] for key in ["inventory_source_checks", "source_refs", "protected_files", "runtime_artifacts"]}
    groups["downstream_study_artifacts"] = prior_manifest["artifacts"]
    checked = {}
    for group, refs in groups.items():
        for ref in refs:
            assert digest(ROOT / ref["path"]) == ref["sha256"], ref["path"]
        checked[group] = {"checked": len(refs), "mismatches": 0, "intact": True}
    assert digest(HERE / "PLAN.md") == frozen["plan_sha256"]
    assert digest(OLD / "frozen-inputs.json") == frozen["prior_freeze_sha256"]
    goals = []
    for entry in frozen["selected_runs"]:
        if entry["task_id"] not in ["rich_4006", "rich_3934"] or "repeat" in entry["stratum"]:
            continue
        path = ROOT / entry["trace_path"]
        assert digest(path) == entry["trace_sha256"]
        trace = load(path)
        prompt = next(step for step in trace["steps"] if step.get("extra", {}).get("event_type") == "task_prompt")
        text = prompt["message"]
        statement = text.split("Problem Statement:", 1)[1].split("## Task Budget", 1)[0].strip()
        import hashlib
        goals.append({"task_id": entry["task_id"], "trace_reference": entry["trace_path"] + ":step:" + str(prompt["step_id"]),
                      "task_prompt_sha256": hashlib.sha256(text.encode()).hexdigest(),
                      "statement_sha256": hashlib.sha256(statement.encode()).hexdigest(),
                      "statement_characters": len(statement), "statement_text_reproduced": False,
                      "goal_class": "NONTERMINATION" if entry["task_id"] == "rich_4006" else "UNDERSPECIFIED_EMPTY_RENDERING",
                      "scope": "Already-consumed curated prompt only; external issue discussion not opened",
                      "acceptance_contract_complete": False})
    write("goal-review.json", {"schema_version": 1, "review_stage": "Limited curated task-prompt addendum after tool-only AST review",
          "goals": goals, "boundary": "review.json preserves the earlier tool-only relevance uncertainty; this addendum qualifies termination relevance only, never a complete semantic oracle"})
    first = next(row for row in review["runs"] if row["task_id"] == "rich_4006" and "first" in row["stratum"])
    repeat = next(row for row in review["runs"] if row["task_id"] == "rich_4006" and "repeat" in row["stratum"])
    f_writes = {row["writer_step"]: row for row in first["agent_script_writes"]}
    r_writes = {row["writer_step"]: row for row in repeat["agent_script_writes"]}
    first_case = f_writes[6]["features"]["rich_call_string_arguments"][0]["sha256"]
    dropped_case = f_writes[8]["features"]["rich_call_string_arguments"][0]["sha256"]
    assert dropped_case in {x["sha256"] for x in r_writes[6]["features"]["rich_call_string_arguments"]}
    assert dropped_case not in {x["sha256"] for x in r_writes[8]["features"]["rich_call_string_arguments"]}
    assert first_case == r_writes[24]["features"]["rich_call_string_arguments"][0]["sha256"]
    assert all(x["contains_literal_unicode_escape_text"] and not x["contains_non_ascii"]
               for x in r_writes[18]["features"]["rich_call_string_arguments"])
    late = next(event for event in repeat["events"] if event["step_id"] == 25)
    assert late["timeout_seconds_reported"] == 7.0 and late["result_category"] == "TIMEOUT"
    rich3934 = next(row for row in review["runs"] if row["task_id"] == "rich_3934")
    before = next(event for event in rich3934["events"] if event["step_id"] == 40)
    after = next(event for event in rich3934["events"] if event["step_id"] == 42)
    assert before["command_sha256"] == after["command_sha256"]
    assert before["nonzero_runtime_error_observed"] and after["budget_error"]
    assert rich3934["final_edit_recheck"]["last_successful_source_edit_step"] == 41
    support_refs = []
    wheel = ROOT / "experiments/runtime-contract-2026-10-03/wheels-v28/swegemma-0.2.7-py3-none-any.whl"
    with zipfile.ZipFile(wheel) as archive:
        for name, lines in [("swegemma/context.py", [435, 465]), ("swegemma/tools/execution.py", [31, 41])]:
            import hashlib
            data = archive.read(name)
            support_refs.append({"wheel_path": wheel.relative_to(ROOT).as_posix(), "wheel_sha256": digest(wheel),
                                 "member": name, "member_sha256": hashlib.sha256(data).hexdigest(), "reviewed_lines": lines,
                                 "boundary": "Current v28 accounting implementation; not a certified mapping of historical trace clocks"})
    findings = [
        {"id": "first_run_reproductions_and_suite_were_not_enough", "task_id": "rich_4006", "distinct_tasks": 1,
         "refs": [f_writes[6]["writer_ref"], f_writes[8]["writer_ref"], first["trace_ref"]["path"] + ":step:11",
                  first["trace_ref"]["path"] + ":step:12"],
         "finding": "Two reported 60s timeouts precede an edit, both reproductions then complete and 56 local tests pass; verifier still FAIL.",
         "causal_limit": "Budget reserve alone does not supply the missing semantic correction."},
        {"id": "repeat_abandons_a_known_timeout_case", "task_id": "rich_4006", "distinct_tasks": 1,
         "refs": [r_writes[6]["writer_ref"], r_writes[8]["writer_ref"], repeat["trace_ref"]["path"] + ":step:7",
                  repeat["trace_ref"]["path"] + ":step:9"],
         "finding": "A timed-out probe's function remains defined but is omitted from the executed main call path before the source edit.",
         "causal_limit": "Later zero-exit success checks a different case, not repair of the known timeout."},
        {"id": "repeat_literal_input_drift", "task_id": "rich_4006", "distinct_tasks": 1,
         "refs": [r_writes[18]["writer_ref"], repeat["trace_ref"]["path"] + ":step:19", r_writes[20]["writer_ref"]],
         "finding": "Temporary post-edit probes pass literal backslash escape text instead of actual Unicode; later script revision restores Unicode literals.",
         "causal_limit": "Printed success is not an assertion of repaired behavior; revised variable bindings stay conservative in the AST export."},
        {"id": "repeat_genuine_probe_times_out_late", "task_id": "rich_4006", "distinct_tasks": 1,
         "refs": [r_writes[24]["writer_ref"], late["trace_reference"], f_writes[6]["writer_ref"]],
         "finding": "A genuine input with the same hashed literal as a first-run baseline timeout is attempted after the repeat edit and reports a 7s timeout.",
         "causal_limit": "Finite timeout is consistent with remaining nontermination but does not prove an infinite loop or its root cause."},
        {"id": "late_runtime_counterexample_without_completed_recheck", "task_id": "rich_3934", "distinct_tasks": 1,
         "refs": [before["trace_reference"], rich3934["trace_ref"]["path"] + ":step:41", after["trace_reference"]],
         "finding": "A runtime exception precedes the last successful source edit; the identical command recheck is budget-rejected.",
         "causal_limit": "Recorded goal is underspecified; the exception may be a legitimate unsupported-input rejection, and final-edit correctness is unknown."}
    ]
    prior_decision = load(OLD / "admission.json")
    decision = {"schema_version": 1, "decision": "NO_GO_MORE_PRECISE_EVIDENCE",
                "prior_admission_sha256": digest(OLD / "admission.json"), "prior_highest_score": prior_decision["highest_total"],
                "score_changed": False, "candidate_created": False, "findings": findings, "official_source_refs": support_refs,
                "independent_candidate_benefit_evidence": None, "eligible_validation_attestation": None,
                "next_evidence_needed": [
                    "A contamination-safe acceptance-contract summary for the consumed failures, without gold or hidden predicates.",
                    "Independent evidence that preserving a faithful failure predicate and a correction reserve changes target-model outcomes beneficially.",
                    "A reviewer-bound metadata-only split/consumption/holdout-exclusion attestation for any future fresh validation cohort."],
                "inference_calls": 0, "historical_commands_executed": 0, "new_design_tasks": 0, "uploads": 0}
    write("research-decision.json", decision)
    write("REPORT.md", """# Targeted correction-opportunity review

**Research answer: the failure account is sharper, but no candidate is qualified.** The review finds a dropped known-failing probe and temporary input corruption in Rich 4006's repeat. It also finds a real attempted final recheck blocked by the turn budget in Rich 3934. Those facts do not establish that an early budget checkpoint would produce a correct repair. The prior highest admission grade remains 13/25; no score was inflated, candidate edited or task run spent.

User authorization for this targeted research was “Awesome, let's go” after the no-go handoff. This is a new dated study of six consumed runs across four already-exposed tasks. Focus: Rich 4006 first/repeat and Rich 3934. Retrospective counterexamples: Rich 4077 first/repeat and FastAPI 14786. The 91 protected files, 69 runtime-audit artifacts, 35 downstream-study artifacts and prior manifest are rechecked unchanged. All selected task IDs are consumed and outside the 13 current exclusions. No new task was inspected.

## What changed in our understanding

**Rich 4006 first:** two agent-authored probes reported 60-second timeouts before the successful source edit at step 10. Both then completed at step 11, and step 12's local suite passed 56 tests. The returned source patch still failed the preserved verifier. A final-verification phase already happened; requiring that phase alone does not explain a repair. The trace's late edit marker (about 221 seconds) suggests pressure, but is not a certified agent-clock headroom measurement.

**Rich 4006 repeat:** the first timeout (step 7) was followed by a rewritten reproducer (step 8) that left the timing-out function defined but omitted it from the executed main call path. Step 9's successful exit therefore checked a different case. After the source edit at step 16, a temporary script revision at step 18 passed literal backslash escape text rather than the intended Unicode input. Step 19 printed success for those altered inputs. A later revision restored Unicode literals; the static export deliberately leaves ambiguous local-variable bindings unresolved instead of assigning the wrong value across functions.

The repeat also initially used surrogate code points in one printed diagnostic, later replacing them with ordinary Unicode characters. This is another reason a plausible-looking diagnostic label cannot establish that the intended input ran. Finally, step 24 creates a genuine-input probe whose argument hash matches a first-run baseline timeout case; step 25 reports a seven-second timeout after the repeat source edit. This is consistent with an unresolved member of the same nontermination family, but a finite timeout alone does not prove an infinite loop, isolate its cause, or certify interpreter/sandbox overhead.

**Rich 3934:** the agent-visible command at step 40 produced a runtime exception. The agent made a successful source edit at step 41 and issued the identical command at step 42, but the tool rejected it with BudgetExceeded. This is a concrete unfinished recheck, not a completed failing diagnostic on the final patch. The error is also not automatically a task bug: the recorded task goal is terse and does not establish which renderable inputs must be accepted. A legitimate rejection of unsupported input remains an alternative explanation.

The original three failure runs remain three runs on **two distinct Rich tasks**. Repeated Rich 4006 supplies reproducibility of some diagnostic weaknesses, not an independent repository or disjoint validation win.

## Completed rechecks versus final outcomes

| Run | Last successful source edit | Later completed Python/test invocations | Rejected or timed-out recheck | Recorded outcome |
|---|---|---|---|---|
| Rich 4006 first | 10 | 11, 12 | none after final edit | FAIL |
| Rich 4006 repeat | 16 | 17, 19, 21, 23 | 25: timeout | FAIL |
| Rich 3934 | 41 | none | 42: BudgetExceeded | FAIL |
| Rich 4077 first | 31 | 32, 34 | later edit attempt 42 is rejected; final successful edit remains 31 | PASS |
| Rich 4077 repeat | 40 | 41 | none | PASS |
| FastAPI 14786 | 9 | 10, 17 | none | PASS |

“Completed” means an exit code is observed. It does not mean the program asserted the required behavior, passed, or checked the same predicate. All three Rich 4077/FastAPI 12942 saturation counterexamples from the broader audit remain valid; this narrower review does not erase them. No reviewed run calls get_status, so actual agent-visible remaining time was not captured through that tool.

The Rich 4006 scratch scripts inspected here contain no assertions. Some catch exceptions without re-raising or forcing a nonzero exit. Their printed success/output can demonstrate completion or expose a value, but is not a semantic correctness oracle. By contrast, FastAPI 14786 supplies a visible formal suite pass followed by task PASS. Rich 4006 first supplies the equally important opposite: visible formal suite PASS followed by task FAIL. These are retrospective controls, not a controlled intervention.

## What the predicates can establish

The consumed curated task prompts were reviewed in a limited addendum after the tool-only AST export. The Rich 4006 goal supports **termination relevance** for a bounded reproduction, but provides no complete semantic acceptance contract. Rich 3934's recorded goal is underspecified; its visible exception cannot be promoted to a faithful task-failure predicate from the title alone. No external issue discussion, reference patch, hidden predicate or raw task dataset was opened to fill that gap. `goal-review.json` binds the existing prompt/statement hashes without copying their text.

No remaining budget is reconstructed from thinking-event elapsed markers. They may use a different start reference from the agent budget. The current v28 tool implementation computes command timeout from active agent-clock remaining time, with a small floor, rather than treating trace thinking elapsed_s as that clock. `research-decision.json` records wheel/member hashes and the reviewed source ranges. Current implementation is independent accounting context, not proof of a historical clock mapping or a checkpoint's task benefit. Root counters still do not prove complete physical/summary request accounting.

The strongest supported inference is that **predicate coverage and fidelity drift can make apparently successful diagnostics misleading**. The strongest procedural observation is that **a final correction can be left unrechecked by a turn limit**. What remains unproven is that a shippable instruction or structure reliably prevents either failure without sacrificing late baseline wins. There is no candidate-level controlled target-model evidence or complete fresh-validation attestation.

## Deliverables and verification

`review.json` stores only derived AST features, hashes, event references, observed statuses/errors and recheck lineage. It does not copy issue text, source/test snippets or patch bodies. Reachability is syntactic possibility, not an executed-code proof. Ambiguous argument wrapping, syntax errors, surrogate inputs, conflicting variable bindings and budget rejection remain explicit. `research-decision.json` contains five bounded findings with causal limits and source references; the old audit and 13/25 admission decision remain untouched.

**13 synthetic CPU checks pass** for assertion-versus-print distinction, swallowed exceptions, disabled/called functions, malformed Python/shell text, real Unicode versus literal escape text, surrogate code points, conflicting bindings, heredoc extraction, rejected rechecks and final-edit lineage. No historical program was executed. The final manifest binds this study and verifies all prior preservation boundaries.

The next evidence request is concrete in `EVIDENCE_REQUEST.md`: a safe acceptance-contract summary for these consumed failures; independent support for a useful correction/predicate checkpoint; and a metadata-only eligibility/opaque holdout attestation. More retrospective counting on this same cohort would not supply candidate-benefit evidence. The no-go remains in force for candidate execution, packaging, validation and upload. No inference, service start, Docker task, fresh task, evaluator, dependency change or unrelated-project edit occurred.
""")
    write("EVIDENCE_REQUEST.md", """# Missing evidence for the next admission review

This request is prepared for research; it sends no message, opens no new task,
and authorizes no hot run or exception.

1. **Safe acceptance contract for the already-consumed failures.** For Rich 4006
   and Rich 3934, supply a reviewer-bound summary of intended public behavior,
   approved provenance and any visible agent-accessible reproduction. Omit gold
   edits, test patches, hidden assertions and source snippets. State where the
   contract remains underspecified rather than inferring it from a title.
2. **Independent intervention support.** Identify evidence not derived from
   merely reclassifying these same trajectories that a legal predicate-preserving
   correction phase changes target-model behavior beneficially. State cost and
   regression risk, paired control identity and refutation criteria. A generic
   toy diagnostic test demonstrates a primitive, not task lift or admission.
3. **Metadata-only eligibility attestation.** A reviewer must hash and reconcile
   every current split/consumption/exclusion source; provide opaque holdout
   exclusion and freshness attestations without holdout content. At least six
   future validation tasks across two repositories must be disjoint from screen
   and all ten design-exposed task IDs in the prior freeze. Do not select or open
   task content simply to fill this request.

Admission still requires >=18/25, every dimension >=3 and no hard disqualifier.
An eventual exact candidate must compile and satisfy any new CPU contracts before
separate GPU authorization. No fresh validation, normal upload or promotion is
qualified by this retrospective research.
""")
    artifacts = [{"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path)}
                 for path in sorted(HERE.iterdir()) if path.is_file() and path.name != "manifest.json"]
    write("manifest.json", {"schema_version": 1, "finished_at_utc": datetime.now(timezone.utc).isoformat(),
          "decision": decision["decision"], "selected_runs": 6, "distinct_tasks": 4,
          "focus_runs": 3, "focus_distinct_tasks": 2, "new_design_tasks": 0,
          "synthetic_tests_passed": 13, "preservation": checked, "prior_manifest_sha256": digest(OLD / "manifest.json"),
          "artifacts": artifacts, "inference_calls": 0, "docker_tasks": 0, "uploads": 0})
    for ref in artifacts:
        assert digest(ROOT / ref["path"]) == ref["sha256"]
    print(json.dumps({"decision": decision["decision"], "reviewed_runs": 6, "distinct_tasks": 4,
                      "new_tasks": 0, "synthetic_checks": 13, "protected_files": 91, "runtime_artifacts": 69,
                      "downstream_artifacts": 35, "integrity_mismatches": 0}, indent=2))
    print("Research preserved. A clearer witness statement is not yet a winning experiment.")


if __name__ == "__main__":
    main()
