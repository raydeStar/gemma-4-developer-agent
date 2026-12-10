# Grounded repro regression evidence and next audit

Reviewed October 7, 2026. Research stream 2.

QUESTION: Why did grounded-repro-v1 score .05 while B00 scored .12, and which repair-quality change should be tested next?

DECISION: Keep B00. The historical regression is supported; its cause remains unknown. The next justified step is a bounded Tier 1 artifact-identity audit.

Status: **BLOCKED_INPUT**. The audit proposal design is **READY-TO-TEST**, but the original grounded archive bytes and attributable agent-side traces are missing. No repair variant is admitted. Proposal research stops here until the audit supplies results. This report does not authorize an audit, model inference, GPU requests, graders, production edits or submissions.

## What is established

The saved hosted-status snapshot records:

- B00: submission 56596078, score .12
- grounded-repro-v1: submission 56627672, score .05, COMPLETE, empty remote_error
- Observation: September 28, 2026, 16:07:52.150797 UTC
- Grounded-repro was rejected for promotion
- Its local evidence involved two exposed tasks repeated twice, without disjoint qualification

This is a historical saved observation, not a fresh leaderboard check. COMPLETE with an empty error argues against a recorded submission-level failure; it does not exclude individual task failures, timeouts or runtime problems. [S1, evidence/local-facts.json lines 562–588; PHASE0_FACTS_AND_CHECKLIST.txt lines 38–43]

## Source-located configuration and budget comparison

Actual saved B00 member bytes were inspected. Grounded-repro's hashes are recorded, but its original member bytes were not located.

| Field | B00 | grounded-repro-v1 | Evidence |
|---|---|---|---|
| Retained archive SHA-256 | 85cde36a9e8f5f7d11f71e91c1bec09f43860621895893682754608c6710145d | aa52794b7cdf76ef7296b0f5b7a2b5c106953ea3e4add296e2aa219b14e321cb | S1, local-facts.json lines 569–580; saved status, original archive bytes not independently rehashed |
| agent.yaml SHA-256 | 2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765 | 310b2bc8dfd34c74e6cb8754885814a5b2cf7656bdfe77330f1f5d36aa415eeb | S2 B00 member bytes independently matched S1 retained status; grounded hash is metadata only |
| Instruction | Resolve the supplied repository issue. Make the necessary code changes, then call submit_patch. | UNKNOWN | S2, inspected B00 agent.yaml line 4 |
| Tools | run_command, read_file, edit_file, write_file, get_status, submit_patch | UNKNOWN | S2, inspected B00 agent.yaml lines 5–11 |
| Sampling | temperature .2, top_p .95, top_k 64 | UNKNOWN | S2, inspected B00 agent.yaml lines 12–15 |
| Output/thinking | max_output_tokens 16,384; include_thoughts true | UNKNOWN | S2, inspected B00 agent.yaml lines 16–18 |
| Command timeout | 60 seconds | UNKNOWN | S2, inspected B00 eval_config.yaml line 2 |
| Task limits | 4 minutes, 40 turns, 60 tool calls | UNKNOWN | S2, inspected B00 eval_config.yaml lines 3–5 |
| Actual hosted consumption and wire requests | Not recovered | Not recovered | No matched hosted telemetry recovered |

B00 source member paths in S2 are tests-first-candidate-2026-10-05/bundles/b00/{agent.yaml,eval_config.yaml}. The eval member hashes to 65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c.

The saved B00 copy's ZIP hash is db334307c910eb9633093db38ad95e09c6531980fc7a8685a6be5c5c4695604d, so it must not be substituted for the retained 85cde36a… archive identity. Its agent member matches retained B00 exactly. Grounded's differing agent hash establishes different bytes, without identifying which fields changed. No exact grounded instruction diff or budget-parity claim is established.

## Available traces and their limits

- Grounded-repro: historical local-study summary only. No original instruction, per-task trace, returned patch, command timeline or usage receipt was recovered. [S1]
- Older neutral B00: saved audits cover 12 comparison runs on nine tasks. These are local GGUF/MTP evidence, not paired grounded-repro traces. [S4, REVIEW_AND_STOP.txt lines 10–21; S6, read-window-audit.json per_run]
- Later tests-first: a saved diagnosis describes one B00 FAIL/candidate FAIL pair. This is a separate intervention. [S3, DIAGNOSIS_AND_ADMISSION.txt lines 3–7]
- R3 replay-adherence: synthetic first-action captures and scorer audits. These are separate from grounded-repro. [S5, What R3 actually established and Forensic and scorer checks completed here]

S5's exact one-line instruction delta and six matched wire pairs concern the later replay/R3 candidate. They cannot supply grounded-repro's missing diff. R3's B00 inspection credit is not demonstrated fixture repair or terminal repair quality. The R3 scorer has known negative fixture-metric examples; no original R3 output is reclassified here.

## Explanations and conditional repair-quality variants

These are falsifiable branches, not diagnosed causes or newly approved trials. A successor must preserve its relationship to grounded-repro and state a material mechanism change after the original diff is known. Existing failed variants retain their original IDs and dispositions.

### 1 Reproduction overhead displaced useful repair work

Prediction: grounded traces spend more of an equal task budget generating or repairing diagnostics, with fewer successful production edits or less useful final verification.

Conditional variant: optional, budget-neutral diagnosis. Prefer an existing issue-relevant check; preserve ordinary repair progress and an ungated fallback when no valid repro is available. Avoid extra mandatory generation rounds.

Minimal test: first audit original traces and actual consumption. If displacement is observed, compare this single change against unchanged B00 under identical total limits. If grounded already used this behavior, this is not a new variant.

### 2 Invalid setup or fixture use was treated as evidence of the bug

Prediction: reported reproductions stop before the target operation because of imports, constructor misuse, missing packages or other setup failures.

Conditional variant: focused repository-native setup/context, adjacent to existing KRC-003. Require evidence that the target operation ran before calling the reported bug reproduced. A fixture correction must preserve the intended operation, input and issue-supported predicate.

Minimal test: one attributable archived setup failure, followed by a synthetic original/no-op/correct-source diagnostic contract. No inference or grading is justified until that contract works. Early existing-test reading alone has already failed in a separate study, so renaming that cue is insufficient. [S3, lines 3–7]

### 3 The diagnostic encoded the wrong behavior or silently changed inputs

Prediction: a diagnostic's assertion is unsupported by the issue, or its actual runtime input differs from the intended input.

Conditional variant: issue-aligned diagnostic fidelity. Preserve the concrete operation/input/check, distinguish observations from hypotheses, and permit ordinary repair when an expectation cannot be justified.

Minimal test: static input/predicate inspection and authored CPU counterexamples. Later repair testing must measure terminal correctness, not command selection or assertion presence. Prior escaping/diagnostic-cue failures prevent treating a wording change as a fresh candidate without a material delta. [S4, lines 48–55 and 73–76; S5, scorer characterizations]

### 4 Localization or hypothesis selection failed before repair

Prediction: grounded traces never reach relevant implementation, or reach it but continue investigating an unsupported hypothesis without producing a functional edit.

Conditional variant: preserve B00's existing repository-grounded search and hypothesis revision. Add a new mechanism only if the original grounded traces reveal a specific missing decision. Do not add an early-edit deadline or assume static file retrieval is the dominant failure.

Minimal test: classify the original trace's first relevant-source contact, diagnostic evidence and first functional edit. A trigger also common in successful controls is insufficient. The prior hypothesis-management cue remains below its recorded admission gate; it is not reopened here. [S3, lines 15–19]

### 5 Bundle budget or runtime mismatch invalidated the comparison

Prediction: the original archives differ in additional tools, evaluation limits, sampling, model declaration or effective runtime settings.

Conditional variant: restore exact parity first. This is a measurement/configuration repair, without a supported quality gain. Then isolate the genuinely intended agent change.

Minimal test: archive/member hashes, full semantic configuration diff and existing wire/receipt comparison. Keep local Q4_0/llama.cpp/MTP and hosted CT W4A16/vLLM identities separate. Local tool errors do not establish hosted failure causes. [S1, PHASE0_FACTS_AND_CHECKLIST.txt lines 72–97]

### 6 Score variance or task composition produced the apparent gap

Prediction: contemporaneous matched repeats do not consistently favor B00, or the compared evaluations differ in task composition or scoring conditions.

Conditional variant: none warranted from variance alone. Preserve the original grounded identity and B00; establish repeatability before inventing a remedy.

Minimal test: recover denominator, task-level outcomes, pairing and seeds if available. Without these, .12 versus .05 supports neither a significance calculation nor a numerical expected improvement.

## Disconfirming evidence

- Grounded is recorded COMPLETE with no remote error. A submission-error explanation lacks support. [S1, local-facts.json lines 584–587]
- The later tests-first pair localized and read the implementation early, yet neither arm produced a functional repair. Generic read-tests-first or find-the-file explanations are insufficient. This is separate-study evidence, not a grounded cause. [S3, lines 3–7]
- Five of seven older historical PASS traces first changed production at step 27 or later. An early-edit deadline could damage successful behavior. [S4, lines 35–39]
- Historical diagnostic escaping errors sometimes self-corrected while repairs still failed. Escaping alone is not an established quality bottleneck. [S4, lines 48–55 and 105–108]
- R3's frozen first-action proxy has known false-positive and false-negative constructions. Its losses remain losses; its metric is unqualified for terminal repair promotion. [S5, Forensic and scorer checks completed here]
- Local apparent grounded gains came from exposed repeated tasks. They cannot outweigh the hosted regression or establish generalization. [S1, local-facts.json line 588]

Searches that found no usable original grounded artifact:

- Library content searches for grounded-repro-v1, submission 56627672 and the exact B00 hash
- Exact-title searches for grounded-repro-v1.zip and local-evidence-annex.md
- Library inventory of non-image artifacts created after September 20
- Inventories and selected relevant-text searches in five historical Gemma research/candidate ZIP packages: S1, S2, S3, S4 and S6

These searches recovered identities and summaries, but no original grounded instruction, budget, wire capture or trace. That is a retrieval gap, not proof those artifacts do not exist elsewhere. No current HOPE run was inspected.

## Bounded Tier 1 audit proposal

**Proposal design READY-TO-TEST. Execution BLOCKED_INPUT.** Ready describes the bounded protocol, not available inputs, test authorization, solver admission or a repaired agent.

Inputs:

1. Original B00 archive matching 85cde36a9e8f5f7d11f71e91c1bec09f43860621895893682754608c6710145d
2. Original grounded archive matching aa52794b7cdf76ef7296b0f5b7a2b5c106953ea3e4add296e2aa219b14e321cb
3. Existing, authorized, already-consumed agent-side receipts/traces for the historical comparison

Scope and proposed ceiling:

- One read-only CPU pass, at most 15 minutes after inputs are available
- Verify archive/member identities
- Diff every agent and evaluation field
- Reconcile physical requests, summary calls, tokens, tool calls, turns, wall time and termination
- Classify diagnostic reachability, issue alignment and production-edit progress
- No model/GPU requests, graders, production edits, generated-command execution or new task exposure

Stopping condition:

- Identity mismatch or missing binding: stop and report the exact gap
- Otherwise: report observed deltas and select at most one supported explanation-to-variant branch
- Do not continue proposal research or launch a solver comparison until the audit result is available

Exact blockers: original grounded member bytes and agent-side traces are missing; its budget parity is unknown; hosted denominators and task-level outcomes are unavailable. Repair-quality attribution remains **UNKNOWN**.

## Source register and integrity bindings

All sources below were inspected through Library read access or current Library materialization. Archive SHA-256 values below were computed from the downloaded bytes. Original submission/archive identities inside a saved status record remain historical metadata unless explicitly identified as independently matched.

**S1** GEMMA_PHASE0_LOCAL_FACTS_2026-10-05.zip  
Library ID: libfile_29b64dd8edf481919e51dbc02140342b  
Archive SHA-256: ae24c1eaebee1f258f0717c4cec0e9ffb968f6105626d07211ef2afab401cbcb  
Relevant members: evidence/local-facts.json; PHASE0_FACTS_AND_CHECKLIST.txt  
local-facts.json SHA-256: 2df5df7479727a1e80ed3b79d04dc65ace1e2ab377b770eb6e01c82b81e9879a  
PHASE0_FACTS_AND_CHECKLIST.txt SHA-256: 5af2103b72b4c7433e0484c0521c08e5ef38dc1d8c211f5520126050f0a9c739  
Preserved underlying status-record SHA-256: d2b2a2736b27c1656e0d855932ef9207a06d414ea107be1f828a1536e7c401b7

**S2** GEMMA_TESTS_FIRST_CANDIDATE_2026-10-05.zip  
Library ID: libfile_39bc2f7b42008191947d3a8249211f0e  
Archive SHA-256: fa9578f51ea7367065ebf9283895924e83280b9ec85b3eac92aaa89997e8ab27  
Relevant members: tests-first-candidate-2026-10-05/bundles/b00/agent.yaml and eval_config.yaml  
Inspected agent member SHA-256: 2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765  
Inspected eval member SHA-256: 65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c

**S3** GEMMA_PAIRED_ACTION_DIAGNOSIS_2026-10-05.zip  
Library ID: libfile_6ca44fee22608191b7c952ea9b6fc0e8  
Archive SHA-256: 715288f58a488871879e7e7387679bae39f3428a0aed5dc76922fe8153308363  
Relevant member: paired-action-diagnosis-2026-10-05/DIAGNOSIS_AND_ADMISSION.txt

**S4** GEMMA_DISTINCT_MECHANISM_REVIEW_2026-10-05.zip  
Library ID: libfile_dab7e23beadc819192180aed4d972ce8  
Archive SHA-256: 18994597f74ae5ed179bd37b1993822150de3aebe1fe54834c5da72ec43a6cba  
Relevant member: REVIEW_AND_STOP.txt

**S5** NEXT_EXPERIMENTS_2026-10-05.md  
Library ID: libfile_231210b0eb548191ac9dd77b52ea6cac  
File Service ID: file_00000000c18881f5a35443e6c39aec03  
Its relevant source sections are named in the body. The historical grounded summary appears at line 92; the detailed configuration and wire comparison concerns R3. The same report is also packaged in S6 with recorded SHA-256 50051b713822d4d483094325f6a3ca130e0c7641d2ccf1a6980964a6568417b4.

**S6** GEMMA_RESEARCH_PACKAGE_2026-10-05.zip  
Library ID: libfile_7ac1cb440ab08191a3f60e3bff6a5263  
Archive SHA-256: 726e10a6437926f8385728f4fe78a693f30ffea4d413690a175b1db2e64e29ef  
Relevant member: read-window-audit.json, per_run and scope. This is the older neutral B00 read audit, not a grounded-repro trace audit.

