# E02 proposal: bounded output with an explicit status tail

**Design only; not the highest-value next experiment after the qualified campaign.** Do not add it to B00 or E01. This proposal responds to the observed `rich_3894` command result: the 5,000-character stdout cap cut off the script's final `Success` marker while `exit_code=0` survived in JSON. The agent treated absence of a marker as uncertainty and then spent 16,384 tokens repeating; a continuation nudge eventually recovered it. The causal link remains a hypothesis, not a demonstrated general failure mode. The later ten-task development slice did not repeat this specific clipped-output misunderstanding; tool-format failures and patch contamination were more frequent, so `E03-tool-call-fidelity.md` is the next diagnostic proposal.

## One intervention

For commands expected to produce long output, invoke a deterministic, standard-library wrapper *inside the existing task sandbox*. The wrapper captures full stdout/stderr in a temporary artifact under `/tmp`, then prints a bounded excerpt plus a short final trailer within the harness's 5,000-character response limit:

```text
[first useful lines and last useful lines, at most 4,000 characters combined]

--- TOOL STATUS ---
exit_code: 0
truncated: true
artifact_available: true
artifact_path: /tmp/<unique-task-local-name>
tests_passed: null
tests_failed: null
```

The status values must be computed from the actual child process and captured byte count. Test counts appear only if a strict parser recognizes a test summary; otherwise they are `null`. The wrapper must preserve the child's exit code, stderr separately where practical, and the full log artifact for later inspection. It must neither invent a semantic summary nor classify a task as fixed. A bounded tail makes late success/failure lines visible while keeping enough leading context for diagnosis.

This can be implemented without editing the organizer's `run_command` tool or evaluator. The released package contract permits Python skill scripts and an ADK skill loader, while the task sandbox is offline and has a shared filesystem across command turns (`COMPETITION_RECON.md`, package/tool sections). A later prototype can package a small Python skill or use an explicitly generated inline Python command. Availability of a submitted script through ordinary `run_command` is **not** assumed; the exact execution route must be compiled and tested before any agent comparison. The existing tool already passes `exit_code`; E02's distinct value is a visible, guaranteed status tail and preserved long output.

## Expected benefit and possible harms

Hypothesis: for genuinely long command outputs, the model can verify command completion and locate the final result without a separate exploratory turn or a reasoning loop. This may reduce task time and response exhaustion while preserving solve rate. A too-short excerpt can hide a traceback or relevant middle lines; artifact handling can fail; extra prompt/skill overhead can cost tokens and time; a malformed parser can report wrong test counts. Redirecting every command through a wrapper could also obscure simple results.

## Frozen future test

Compare B00 with exactly one E02 wrapper mechanism on the same frozen development tasks, using paired arm order and the unchanged model/runtime/budgets. Measure clean resolves, task wall time, model/tool calls, completion tokens, recovery nudges, commands with clipped output, correctness of reported status against raw logs, ability to retrieve hidden lines, malformed or incomplete cycles, and patch cleanliness. First perform a CPU contract test with the saved `rich_3894` fixture: ensure the trailer stays within 5,000 characters, reports the actual exit code/truncation flag, preserves the full artifact, and does not claim test counts unless parsed. Only then use GPU inference.

Falsify the mechanism if status metadata is wrong, the trailer is itself clipped, needed output becomes inaccessible, solve rate falls materially, or paired task evidence shows no reduction in the observed failure mode. The current one-task trace is a design stimulus, not promotion evidence. Do not use holdout tasks for tuning.
