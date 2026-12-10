"""Render the static decision from hash-bound metadata; never read patch bodies."""
import json
from pathlib import Path

from no_go_preflight import HERE, ROOT, digest


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, text):
    if (HERE / name).exists():
        assert (HERE / name).read_text(encoding="utf-8") == text, "Existing evidence must not be rewritten"
        return
    with (HERE / name).open("x", encoding="utf-8") as stream:
        stream.write(text)


def safe(value):
    return str(value).replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def source_edit_markers(timeline):
    edits = [event for event in timeline if event.get("stage") == "edit" and event.get("source_path_argument")]
    successful = [event for event in edits if event.get("status") == "ok"]
    return {"last_attempt": edits[-1]["step_id"] if edits else None,
            "last_success": successful[-1]["step_id"] if successful else None}


def main():
    audit = load(HERE / "audit-r2.json")
    frozen = load(HERE / "frozen-inputs.json")
    decision = load(HERE / "admission.json")
    inventory = load(ROOT / "experiments/b00-localization-audit/inventory.json")
    entries = {row["run_id"]: row for row in inventory["entries"]}
    assert decision["decision"] == "NO_GO_INSUFFICIENT_EVIDENCE"
    assert len(audit["runs"]) == 14 and audit["summary"]["comparison_runs"] == 12
    identities, rows, timelines = [], [], ["# Event-linked run timelines\n\n"
        "Derived from the frozen curated traces and metadata. Historical commands are never executed. "
        "No issue text, source excerpts, patch bodies or verifier assertions are reproduced. "
        "Every tool event remains ordered, including errors. The terminal row comes from the receipt; "
        "a blank/UNKNOWN diagnostic result is not an inferred success.\n"]
    for n, row in enumerate(audit["runs"], 1):
        entry = entries[row["run_id"]]
        metadata_path = ROOT / entry["metadata_path"]
        assert digest(metadata_path) == entry["metadata_sha256"]
        metadata = load(metadata_path)
        patch_name = metadata.get("copied_artifacts", {}).get("patch_path")
        patch_sha = metadata.get("artifact_sha256", {}).get(patch_name)
        verifier_name = metadata.get("copied_artifacts", {}).get("verifier_log_path")
        identity = {"index": f"T{n:02d}", "run_id": row["run_id"], "task_id": row["task_id"],
                    "stratum": row["stratum"], "qualified_outcome": row["qualified_outcome"],
                    "returned_patch_bytes": row["returned_patch_bytes"],
                    "recorded_patch_sha256": patch_sha,
                    "recorded_verifier_sha256": metadata.get("artifact_sha256", {}).get(verifier_name),
                    "metadata": {"path": entry["metadata_path"], "sha256": entry["metadata_sha256"]},
                    "identity_evidence": "Recorded historical metadata hash; patch and verifier bodies not reopened or rehashed",
                    "submitted_patch_sha256": None,
                    "submission_identity_limit": "Submission trace supplies patch size, not a patch hash; equal sizes cannot prove byte identity"}
        identities.append(identity)
        markers = source_edit_markers(row["timeline"])
        assert markers["last_attempt"] == row["last_source_argument_edit_step"]
        inspection = next((e["step_id"] for e in row["timeline"] if e.get("stage") == "inspection"), "—")
        last_edit = markers["last_success"] if markers["last_success"] is not None else "—"
        submit_steps = ", ".join(str(e["step_id"]) for e in row["timeline"] if e.get("stage") == "submission") or "fallback"
        if row["stratum"].startswith("comparison"):
            trial = "repeat" if "repeat" in row["stratum"] else "first"
            native = row["native_result"]
            budget = "time" if "timeout" in str(native.get("error", "")).lower() else "turns" if row["budget_terminal"] else "—"
            rows.append(f"| [T{n:02d}](RUN_TIMELINES.md#t{n:02d}) {row['task_id']} {trial} | {row['qualified_outcome']} | "
                        f"{inspection} → {last_edit} | {row['diagnostic_attempts']} / {row['observed_test_passes']} / "
                        f"{row['post_last_source_edit_diagnostics']} | {submit_steps}; {row['returned_patch_bytes']} B; "
                        f"{row['source_files_in_patch']} source | {budget}; {row['native_llm_calls']}/{row['trace_llm_calls']} | "
                        f"{native.get('test_exit_code')} |")
        timelines.append(f"\n<a id=\"t{n:02d}\"></a>\n\n## T{n:02d}: {row['task_id']} — {row['stratum']}\n\n"
                         f"Run ID: `{row['run_id']}`. Qualified outcome: **{row['qualified_outcome']}**.\n\n"
                         f"Trace: `{entry['trace_path']}` (SHA-256 `{entry['trace_sha256']}`). "
                         f"Metadata: `{entry['metadata_path']}`.\n\n"
                         f"Returned patch: {row['returned_patch_bytes']} bytes; historical metadata SHA-256 `{patch_sha}`. "
                         "This hash identifies the recorded returned artifact, not every intermediate submission.\n\n"
                         "| Step / call | Tool / stage | Observed result | Flags / path | Frozen event line |\n"
                         "|---|---|---|---|---|\n")
        for event in row["timeline"]:
            if event["stage"] == "terminal_outcome":
                timelines.append(f"| terminal | receipt / verifier | {safe(event['qualified_outcome'])}; "
                                 f"exit {event['verifier_exit_code']}; {safe(event['error'])} | "
                                 f"returned {event['returned_patch_bytes']} bytes | receipt.wsl.result |\n")
                continue
            flags = [key for key in ["truncated", "budget_error", "unknown_tool_error", "observation_shared"] if event.get(key)]
            flags.extend(key + "=" + event[key] for key in ["argument_integrity", "observation_integrity"] if event[key] != "PARSED")
            if event.get("target_path"):
                flags.append(event["target_path"])
            elif event.get("target_path_hash"):
                flags.append("path redacted; hash " + event["target_path_hash"][:12])
            timelines.append(f"| {event['step_id']} / {event['call_index']} | {event['tool_name']} / {event['stage']} | "
                             f"{safe(event['result_category'])}; status={safe(event['status'])}; exit={event['exit_code']}; "
                             f"error={safe(event['error_type'])} | {safe('; '.join(flags))} | {event['legacy_event_line']} |\n")
    write("artifact-identities.json", json.dumps({"schema_version": 1, "source": "Hash-verified frozen metadata only",
          "runs": identities, "patch_bodies_opened": False, "verifier_bodies_opened": False}, indent=2) + "\n")
    write("RUN_TIMELINES.md", "".join(timelines))
    report = """# Downstream audit: no qualified candidate

**Decision: NO_GO_INSUFFICIENT_EVIDENCE.** The strongest supported research hypothesis scores **13/25**, below the unchanged **18/25 with every dimension ≥3** admission rule. Independent corroboration and generalization each score 2. No mechanism is admitted. This completes the requested evidence-backed no-go branch; no candidate archive, task schedule or validation reservation has been fabricated.

The principal unresolved problem is repair correctness under the fixed budget. Four failed runs returned source changes that did not resolve their tasks; one returned only scratch material. Budget exhaustion accompanies four failures, but the preserved evidence does not establish that a budget checkpoint would have corrected those repairs. No amount of polish turns a small denominator into a large one.

## Scope and preservation

The frozen inventory has **12 comparison runs: 7 PASS and 5 FAIL across 9 distinct tasks**. Repeats of Rich 4006, Rich 4077 and FastAPI 12942 remain separate runs on their original tasks. An earlier infrastructure error on FastAPI 14356 and the Rich 3894 calibration remain separate strata. All four failed comparison tasks are Rich. This audit establishes no cross-repository improvement.

Before inspection, `freeze.py` reconciled the two discovered experiment ledgers (29 and 4 rows), the adjudication metadata, policy exclusions and frozen-audit exclusions. The union contains 13 excluded task IDs. All selected runs were already consumed; none is excluded. The historical task loader was not used because it opens task/holdout data. No gold patches, hidden tests, holdout content or quarantined trajectories were reopened.

`frozen-inputs.json` binds 56 inventory source references, 18 additional process/source references, **91 restart-protected files**, and **69 completed runtime-audit artifacts**. The closeout receipt rechecks these hashes. Historical reports, receipts, ledgers, B00, policy, rubric and runtime-audit results remain unchanged. Git remains an unborn checkout; provenance is file hashes, not an invented commit SHA.

The ten inspected task identities are now explicitly design-exposed in the new study: FastAPI 12942, 14356, 14786, 14794; Rich 3772, 3894, 3934, 3935, 4006, 4077. This includes calibration and the infrastructure stratum. They cannot supply fresh disjoint validation for a mechanism designed from this audit. No old ledger was rewritten.

## Failure-stage matrix and passing counterexamples

The stage matrix below uses **first inspection step → last successful source-path edit step**. Diagnostics are **attempts / visible formal test-suite passes / attempts after the last source-path edit attempt**. A command exiting zero can contain a useful ad-hoc assertion; it is not automatically classified as a formal test-suite pass. `fallback` means no explicit submit call, while the harness still returned a patch. Calls are **native root counter / summed trace markers**, not certified physical request counts.

| Run and timeline | Outcome | Inspection → edit | Diagnostics | Submission; returned patch | Budget terminal; calls | Verifier exit |
|---|---|---|---|---|---|---|
""" + "\n".join(rows) + """

Every tool event, diagnostic category, error, uncertainty flag, intermediate submission and receipt terminal outcome is in `timeline-r2.jsonl` and `RUN_TIMELINES.md`. `audit-r2.json` contains per-run derived records; `failure-stage-matrix-r2.csv` is the machine-readable comparison. Original r1 files are retained alongside `CORRECTION_R2.md`, which explains the nested-error parser repair. The r2 audit is authoritative for this decision. `REPORT.md` retains the first document draft; this `REPORT-r2.md` is authoritative. `DOCUMENT_CORRECTION_R2.md` records the display-only marker correction, which does not change the audit or admission decision.

The five failed runs have these supported boundaries:

- **Rich 4006 first (T05):** source edit at step 10; two later diagnostics including step 12's 56-test local pytest pass; nonempty submissions at steps 13 and 16; session timeout; verifier metadata records 6 failed and 61 passed. Local suite success did not establish task resolution. The returned patch has the same recorded size as the last submission.
- **Rich 3935 (T06):** no source-path edit; 12 diagnostic attempts, ten with zero exit; no submit; timeout; returned 3,749 bytes consisting of five scratch candidates and no repository source files, according to preserved patch metadata. A useful implementation never appears in the returned patch.
- **Rich 3772 (T07):** source edit at step 37; one later diagnostic; one nonempty submission; returned source change plus two tool-text filename paths; verifier exit 124. There is no agent-budget terminal error. The adjudicated result remains a valid FAIL; verifier timeout and semantic incorrectness are distinct uncertainties.
- **Rich 3934 (T09):** successful source edit at step 41; no later completed classified diagnostic. Step 42 is an unqualified Python execution attempt rejected with BudgetExceeded. Native result records 40 root calls and a turns-budget error. The fallback patch contains two source files. This leaves the final edit unverified without proving that an earlier checkpoint would repair it.
- **Rich 4006 repeat (T11):** source edit at step 16; five later diagnostics, without a formal recorded test-suite pass; no submit; fallback source patch; session timeout and verifier exit 124. This is a second failure on one task, not another independent task.

Passing counterexamples matter. Rich 4077 first and repeat and FastAPI 12942 repeat pass at the 40-call native limit. Rich 4077 first passes despite four tool-text filename paths and no classified diagnostic after its last source-edit attempt (step 42, rejected with BudgetExceeded). Its last successful source edit is step 31; these are different markers. Six of seven passes have no visible formal suite-pass record. FastAPI 14786 supplies the contrasting formal test-suite pass at step 17 (five tests) followed by verifier PASS. These observations refute blanket claims that saturation, filename contamination, absent explicit submission or absent formal pytest success necessarily causes failure.

The infrastructure stratum **T13** remains ERROR: FastAPI 14356, verifier exit 2, native/trace counters 34/35, recorded returned patch 1,803 bytes. It is excluded from the 12-run denominator. Calibration **T14** remains separately PASS: Rich 3894, verifier exit 0, counters 11/12, returned patch 1,125 bytes. Neither is reclassified as a comparison result. Source-file patch counts for these two strata are UNKNOWN because the permitted patch-audit metadata does not cover them.

## Explicit defect checks and uncertainty

| Check | Historical comparison result | Interpretation |
|---|---|---|
| Unknown tool / fatal unregistered-tool termination | 0/12 observed | Real synthetic runtime defect, but no historical occurrence in this cohort |
| Submitted patch lost into an empty final return | 0/12 observed | All returned patches nonempty; size agreement does not establish byte identity |
| Scratch-only returned patch | 1/12: Rich 3935 | Concrete missing implementation coverage, not proof of a corrective intervention |
| Budget terminal | 4/5 failures, 3 distinct tasks | Three passing runs also saturate the root-call limit |
| Diagnostics | 87 classified attempts; two visible formal suite-pass events | One such pass precedes FAIL; zero-exit ad-hoc checks remain semantically unqualified |
| Compaction / complete physical usage | 0 visible compaction events; physical usage UNKNOWN in all 12 | Trace omission cannot prove that summaries did not occur |

Five comparison runs have trace-marker sums one greater than their native root counter: FastAPI 14356, 14786, 12942 first, 14794 and Rich 3772. The two separate strata also disagree. No counter was silently normalized. Thirty comparison events retain truncation flags; seven retain ambiguous arguments. Missing observations and shared-observation flags are separately supported by synthetic tests even though neither occurs in these curated comparison records. Gold/reference location labels remain unavailable.

`artifact-identities.json` records returned-patch and verifier-log hashes already present in the hash-verified historical metadata. Neither body was reopened or rehashed. Submission observations identify patch size rather than hash, so exact intermediate-submission identity remains UNKNOWN. There is no inferred content equality from matching sizes.

The completed runtime audit independently demonstrates that six root requests plus five summary requests can leave zero compaction trace events. That is an accounting warning, not evidence that those five summaries occurred in any historical comparison run. Request counts, tokens and cost cannot be reconstructed as complete measurements from these traces.

## Ranked failure classes and mechanism admission

Rank observed classes by distinct failed tasks, with uncertainty preserved: (1) unresolved repair despite diagnostic attempts, four tasks/five runs, descriptive rather than causal; (2) explicit budget terminal, three tasks/four runs, strong occurrence evidence; (3) patch-integrity gaps (scratch-only or tool-text paths), two tasks/two failed runs, concrete metadata but a passing contaminated-path counterexample. Classes overlap; their denominators cannot be added.

Scores use the frozen rubric in this order: direct evidence, independent corroboration, shippability/parity, risk-adjusted value, generalization. They are evidence grades, not probabilities. `admission.json` contains each score's rationale, exact event references, alternatives, falsifiable hypothesis, refutation and missing evidence.

| Mechanism | Five scores | Total | Main missing evidence |
|---|---|---|---|
| Reserve verification/submission using existing status and budget information | 3 / 2 / 3 / 3 / 2 | **13/25** | Useful intervention point; independent support; evidence distinguishing exhaustion as cause from consequence of wrong repair |
| Inspect final agent-authored diff for scratch/tool-text pollution and implementation coverage | 2 / 2 / 3 / 3 / 2 | **12/25** | Controlled legal correction without deleting valid changes; strict outcome benefit |
| Require issue-specific baseline-fail/repaired-pass diagnostic evidence | 2 / 2 / 3 / 2 / 2 | **11/25** | Faithful observable predicate; adherence; benefit beyond one repository without consuming repair budget |

There is no score tie. No mechanism clears the total or per-dimension requirements. Under `CONFIDENCE_RUBRIC.md`, **0–13/25 is stop**, and its stop rule says: “Do not manufacture another prompt or spend a task run to avoid stopping.” `PROMOTION_POLICY.md` independently requires 18/25 and every dimension ≥3. The user plan expressly accepts a no-go when evidence or eligibility is insufficient. These rules determine the endpoint, without a request for extra approval.

The strongest hypothesis would reserve a final correction phase using existing tools. The competing explanation is that wrong diagnosis caused both churn and exhaustion. A refuting paired result would stop earlier without strict repeated improvement, or lose a late baseline success. Status calls and a cutoff can themselves waste budget or preserve an incomplete repair. These are research propositions; no checkpoint prompt or candidate has been implemented after the low-confidence decision.

## Actual compiler and registered-capability checks

The v28 compiler controls use the actual bridge/tool wheels, existing read-only WSL dependencies, a never-infer fake model, the six real organizer tools and guards against network/process starts. Unchanged B00 compiles. Synthetic SequentialAgent, bounded LoopAgent and ParallelAgent configurations compile, but **behavioral resource/state/termination/cleanup/output contracts are NOT_TESTED**. No structural candidate is thereby qualified.

The original six compiler controls preserve **five PASS and one FAIL**. The failed negative control expected an unknown `before_tool_callbacks` name to be rejected, but compilation silently admitted it. Two focused controls then confirm why: without a callback registry (as in the tested public general-harness compile path), names are ignored and the compiled callback is None; an explicitly empty registry rejects the name. This is not an active recovery callback. `on_tool_error_callbacks` is rejected as an extra schema field. The original FAIL is retained, not relabeled or discarded.

AgentTool remains disqualified by the six preserved resource/lifecycle/output failures in `AGENTTOOL_CPU_REPORT_2026-09-26.md`; byte-identical ADK does not prove repair. No officially supported configuration has resolved them. Structural primitives are available to future admitted mechanisms, but availability alone does not justify their cost or behavioral safety.

Separate upstream v28 improvements already cover numeric thinking-budget serialization, nullable/seed schemas, thought-plus-text/tool roundtrip and numeric-string tool arguments. They are upstream runtime changes, not a new agent intervention or demonstrated task lift. Unknown-tool termination, submitted-patch loss and delayed inner model termination under a tool budget remain runtime concerns, with no unknown-tool or patch-loss occurrence in the historical comparison cohort. Private runner edits are not shippable candidate mechanisms.

## Runtime identities, conditional stages and readiness

B00 stays exact: agent SHA-256 `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`; evaluator `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`; retained archive `85cde36a9e8f5f7d11f71e91c1bec09f43860621895893682754608c6710145d`. Its six tools, model alias, sampling, four agent minutes, 60 tool calls, 40 turns and 60-second command limit remain fixed.

The actual compiler controls pin these v28 wheel hashes:

| Wheel | SHA-256 |
|---|---|
| adk_submission 0.2.12 | `077c438c426e625b9f722081694e1d32856e6f7e932ef625002fc4a11aabdc10` |
| swegemma 0.2.7, v28 bytes | `27a2f60f8db46c8fef5defc16df722dac0402446c9a6252e7e6b4c280e843c81` |
| google_adk 1.36.1 | `1a2f6868c509e3151fb0de3575a7d18b45c338be86f420924dad74e7193631a0` |

Any later admitted comparison must bind both prospective arms to these same bridge/tool identities as a **new runtime comparison**; archived B00 results are not contemporary controls. The existing qualified GGUF/MTP local proxy remains the intended basis if that later study is admitted. Its checkpoint/quantization, server, sampling, context and compaction receipts would need pinning before launch. It does not establish hosted CT parity or equivalence of hidden-repository dependencies. This no-go supplies no candidate runtime/compile receipt or local-to-hosted claim.

Known consumption and exclusion sources are reconciled, but no qualified metadata-only fresh-validation/opaque holdout-exclusion attestation was identified in those process sources. This does not assert that none exists elsewhere. Readiness requires a reviewer-bound export for at least six eligible tasks across two repositories, disjoint from design history and screen, without opening holdout content.

Consequently candidate bundle/archive/compile receipt are null, screen task IDs and order are empty, and validation is unreserved. A prospective schedule remains conditional: two development tasks in two repositories, adjacent counterbalanced arm pairs, four first-pass runs, then four unchanged repeat runs only if the first panel passes. At most 32 agent minutes, excluding bounded setup/verifier time. No substitutions, automatic retries or post-outcome edits. No specific fresh task was selected to bypass the failed admission.

## Verification and precise next research question

`synthetic-test-receipt.json` records **26 passing CPU tests**: malformed/truncated/missing records, ambiguous arguments, post-submit exceptions with/without patch loss, budget termination, repeat/stratum accounting, nested command errors, timeout recognition and counter disagreement; plus unchanged schema-1 gate and refusal-preflight controls. Entirely invented fixtures reside only in temporary directories. The gate accepts its complete synthetic positive control, but rejects zero runs, a first panel without repeat/validation, and incomplete physical usage. No real candidate is declared gate-ready. Thresholds and interfaces are unchanged.

`document-test-receipt.json` records two additional synthetic display-marker controls for the report correction. These distinguish reads from edits and failed attempts from successful edits; the 26 earlier controls were not rerun for this presentation-only change.

`no-go-preflight.json` verifies frozen identities and returns **BLOCKED_NO_GO** for admission, archive, schedule and eligibility blockers. `no_go_preflight.py` is a read-only refusal tool with no execution mode. `launch-runbook.md` documents its command and the conditions for a later separately authorized study. The compiler negative-control FAIL and the two explaining controls remain visible alongside the 26 passing parser/process tests.

**Next research question:** on the already-consumed Rich 4006 first/repeat and Rich 3934 trajectories, what faithful observable predicate and correction opportunity were available before exhaustion, and did exhaustion cause the failure or follow an incorrect repair? Missing evidence is a contamination-safe, permitted targeted review/export that establishes a useful intervention point, plus independent support for the checkpoint and qualified fresh-task eligibility. A narrative correlation or an extra repeat on one exposed task would not close those gaps. The low-confidence stop remains in force; this report does not authorize another experiment.

No model inference, service start, Docker task, fresh-task consumption, evaluator invocation, upload, final-submission selection, dependency upgrade, unrelated project edit or threshold relaxation occurred in this study. Acceptance is the evidence-backed no-go, not an experiment-ready package.
"""
    write("REPORT-r2.md", report)
    write("launch-runbook.md", """# No-go launch runbook

Status: **BLOCKED_NO_GO**. There is no candidate archive or runnable screen in this study.

From the workspace root, this read-only identity and refusal preflight starts no model, service, Docker task or verifier:

```powershell
& '.venv-kaggle/Scripts/python.exe' -B -X utf8 'experiments/downstream-audit-2026-10-03/no_go_preflight.py'
```

Expected exit code: **2**. JSON is written to stdout only. `launch_ready` is false; admission, exact candidate, schedule and eligibility blockers remain explicit. The saved current observation is `no-go-preflight.json`. The script has no execute flag, fallback launcher or retry logic. It is intentionally a refusal preflight, not a candidate launcher.

To reopen research, obtain the missing permitted evidence identified in `admission.json`, then assess a separately identified mechanism against the unchanged rubric. This study's low score authorizes no candidate iteration. An admitted future package must freeze B00 and one exact candidate, compiler/archive/runtime/usage capture identities and schema-1 stage metadata before separate GPU authorization. Every physical request (including summaries and any children), tool declarations, completion tokens, wall time, termination, returned patch identity and verifier result must be captured; estimates are insufficient. Structural contracts need CPU fake-provider/sandbox proof before a structural candidate can be called shippable.

Reconcile complete metadata eligibility and opaque holdout exclusion before choosing fresh tasks. The ten design-exposed IDs in `frozen-inputs.json` cannot be fresh validation. Freeze two tasks/two repositories and adjacent counterbalanced arms for four first-pass runs. Repeat all four unchanged only after first-pass gates; reserve six disjoint validation tasks/two repositories. Keep 4 minutes, 60 tools, 40 turns, 60-second commands; the eight screen/repeat runs permit up to 32 agent minutes. Preserve every failed/error/incomplete outcome. No automatic retries or substitutions.

Validation, hosted upload and promotion are later gated decisions. Normal upload requires complete exact-candidate screen/repeat/validation evidence passed through the existing `official/probes/promotion_gate.py`, then separate authorization to invoke `submit_qualified_candidate.py`. Neither historical upload scripts nor frozen benchmark launchers are current paths. No hot-run or upload command is supplied for this failed-admission study.
""")
    print("Documented 14 timelines and the no-go decision. The archive cupboard stays empty.")


if __name__ == "__main__":
    main()
