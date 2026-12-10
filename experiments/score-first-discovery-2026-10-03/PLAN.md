# Score-first discovery, frozen before candidate preparation

Authorized by the user's implementation request on 2026-10-03. This is a narrow
development exception to pre-run rubric admission and the 1.25x cost restriction,
not a change to the rubric, promotion policy, schema-1 gate or uploader.

Goal: cheaply reject two budget hypotheses or observe one exact, repeated local
development gain. B00 remains the exact retained control. The comparison uses
the v28 bridge/tool wheels in both arms and is a new runtime comparison.

1. TIME: change only max_time_minutes from 4 to 6. Target rich_4006; regression
   control fastapi_14786. Maximum 40 agent minutes including a conditional repeat.
2. TURNS: only if TIME is rejected, change only max_turns from 40 to 80. Target
   rich_3934; regression control fastapi_14786. Maximum 32 agent minutes.

All tools, agent instructions, model, generation parameters, 60 tool calls and
60-second commands remain fixed. TURNS retains four minutes; TIME retains 40
turns. No candidate combination or edits after outcomes. No automatic retries.

CPU contracts precede any inference: exact archive compilation, changed limits,
deadline cancellation, fallback patch identity, termination/cleanup, shared tool
budget and all physical request accounting including compaction. A contract
introduced or newly exposed by the candidate rejects it. Existing shared defects
are recorded separately rather than falsely attributed to the changed limit.

Each panel starts with target B00 then candidate. A valid strict win is required
before control candidate then B00. Control must be solved by both arms. Repeat
the entire four-run panel in the identical order only after both pairs pass.
Target must win again and control must remain solved. Stop at the first repeated
survivor. Infrastructure/missing evidence blocks the panel and later experiments;
it is not a model-quality rejection. Unrun schedule rows are retained.

Per-run setup cap 120 seconds, verifier cap 120 seconds, cleanup cap 30 seconds;
one-time model startup cap 120 seconds. Agent limits are the exact frozen bundle
limits. Physical requests, tokens, agent/setup/verifier wall time, returned patch
identity, termination, tool declarations and cleanup must be accounted for.
Interrupted requests have UNKNOWN completion tokens and cannot qualify a win.

Metadata-only eligibility is restricted to the three already-consumed development
identities. Reconcile current exclusions/consumption, source and snapshot hashes,
task-specific verifier metadata and image/wheel profiles. Do not open holdout or
quarantined content. These tasks are design-exposed, never fresh validation.

Use the existing qualified GGUF/MTP transport/context profile without speed
tuning. It is not the hosted CT checkpoint or timing parity. Do not stop unrelated
jobs. Reuse qualified components, never execute frozen historical campaigns.

Record actual rejection wall time and compute. Historical verdict replay is only
a decision-consistency check; it cannot establish a false-rejection rate or task
lift. A survivor requires a separate budget-comparison qualification protocol,
disjoint validation and full-run timing forecast before hosted evaluation.

No upload, promotion, final selection, fresh task selection or broad campaign is
authorized by this exception. Six minutes is a diagnostic setting, not a blanket
hosted allocation. The promotion gate must stay blocked on discovery evidence.
