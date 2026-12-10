# Bounded discovery launch runbook

This package is prepared and unrun. No inference is started in the implementation
turn. TURNS is rejected by a newly exposed CPU termination contract. Its archived
candidate and all eight schedule rows remain preserved as UNRUN. TIME is the only
prospective hot probe. See EXECUTION.md for the discovery exception and limits.

Run from the workspace root. This command is read-only apart from an optional
exclusive preflight receipt; it imports no model, service or Docker runtime:

```powershell
& '.\.venv-kaggle\Scripts\python.exe' -B -X utf8 'experiments/score-first-discovery-2026-10-03/launch.py'
```

The initial next slot must be time-1-1, rich_4006, B00. Identity, eligibility or
destination failures stop readiness; do not substitute a task or regenerate a
candidate. Dry-run does not prove current Docker availability, free VRAM, WSL
network ownership or live integration. Check those at execution without stopping
unrelated work. Only the selected, already-exposed task may enter the evaluator.

At the later bounded execution stage, each invocation starts exactly one attempt.
There is no automatic campaign, retry or promotion path. Example first slot:

```powershell
& '.\.venv-kaggle\Scripts\python.exe' -B -X utf8 'experiments/score-first-discovery-2026-10-03/launch.py' --execute --run-id time-1-1
```

Then rerun dry-run and launch only the next admitted slot. The predeclared order:

| Slot | Task | Arm | Admission |
|---|---|---|---|
| time-1-1 | Rich 4006 | B00, 4 minutes | CPU contracts pass |
| time-1-2 | Rich 4006 | TIME, 6 minutes | First slot has complete valid evidence |
| time-1-3 | FastAPI 14786 | TIME | Target FAIL→PASS, with complete evidence |
| time-1-4 | FastAPI 14786 | B00 | Previous slot has complete valid evidence |
| time-2-1 through time-2-4 | Same tasks, same order | Same archives | Both first-panel pairs passed |

Target ties/failures reject at the first pair. Control must be solved by both
arms. The target win must repeat, and the control must be preserved twice. Any
infrastructure problem, missing token evidence, malformed capture, unexpected
patch identity, cleanup anomaly, changed runtime or prior incomplete attempt
blocks continuation. Reserve output before any startup. Never reuse a folder.

Per slot: agent 4 or 6 minutes, 60 charged tools, 40 turns, 60-second commands;
startup 120 seconds, setup 120 seconds, verifier 120 seconds, cleanup 30 seconds.
TIME target pair ≤10 agent minutes; full first panel ≤20; conditional exact repeat
adds ≤20, maximum40. Startup/setup/verifier/cleanup are reported separately.
The user-approved combined agent ceiling remains72; the rejected turn arm spends0.

Receipts and captures go exclusively under this study's runs/<slot> directory:
binding.json before execution; linux-ownership.json and docker-ownership.json;
capture/*-incoming.body, *-request.body, *-response.body, *-meta.json;
private-evaluation traces; returned.patch; verifier.json; owner-phases.json;
usage.json and final receipt.json. Headers/keys are not saved. All physical
requests, summaries, declarations, token totals and interrupted requests are
reconciled. The post-submission exception defect remains shared runtime risk;
submitted/returned patch disagreement cannot qualify a win.

Private evaluator/server/worker logs can contain verification material. Do not
open hidden tests or assertions to design the next candidate. Use metadata and
allowed agent event evidence to ask whether extra time produced another edit,
useful diagnostic or correct repair. Separate a correct patch from long reasoning
that never changes the verifier outcome. An event association is not proof of
causality or hosted transfer.

Report every slot as PASS, valid FAIL, ERROR, UNVERIFIED or UNRUN; distinct tasks,
repositories and repeated runs separately. Measure agent, startup/setup/verifier/
cleanup wall time, physical requests and completion tokens. Report unknown values
as unknown. A stopped experiment has retained unscheduled continuations, never
replacement tasks. If TIME fails its model-quality gate, TURNS remains CPU-rejected
and the budget hypothesis closes. The next research question is issue-specific
verification; do not automatically implement or run it.

A repeated survivor is development evidence only. Keep B00 retained. Do not run
qualification or upload until there is a separately specified budget-comparison
qualification protocol, verified disjoint validation eligibility/holdout exclusion,
a conservative full-run forecast including setup within12 hours, and the separate
hosted/promotion decisions. Existing schema-1 gate/uploader thresholds remain intact.
