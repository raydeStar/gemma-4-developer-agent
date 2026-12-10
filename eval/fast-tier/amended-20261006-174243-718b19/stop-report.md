# TIER1-PROXY — amended batch stopped

The batch stopped on an episode plumbing bug after 632.687 seconds. The wrapper incorrectly classified the official harness's normal `Agent exceeded tool call budget (10 calls)` termination as ERROR. This occurred on Marshmallow1252, seed 29, during the MTP-on calibration arm. The harness retained a 3,025-byte recovered patch; grading was never dispatched. This is a runner classification failure, not a GPU failure or a solver loss.

The first crash batch remains separate: `b00-20261006-171422-63495b`, 46.843 seconds, two-slot MTP draft-load `invalid vector subscript`. The amendment preserved the original 12-hour window: October 6 23:14:22.268994 UTC through October 7 11:14:22.268994 UTC. It did not reset the clock or erase that crash.

## Completed

- Tier 0 passed before this batch: real dispatch, recovery, patch extraction and submit paths; all 143 recorded C01/C02 responses and 31 missing-old-string edits covered; no inference.
- CPU ADK/LiteLLM transport passed with the six tools, seed, sampling, prefix caching and thinking budget asserted. Windows and WSL listeners used loopback only.
- Every requested parallelism configuration reached readiness and simultaneous short-generation operation at 32,768 tokens per slot.

| Configuration | Probe seconds | Observed physical GPU peak MiB | Result |
|---|---:|---:|---|
| 1 slot, MTP on | 11.453 | 21,813 | READY |
| 2 slots, MTP off | 12.094 | 23,875 | READY |
| 3 slots, MTP off | 15.812 | 23,916 | READY |
| 4 slots, MTP off | 19.563 | 23,884 | READY |

Four is the maximum ready count within the requested 2/3/4 probe range. No hardware memory ceiling or full-context generation capacity was established. Peak readings include other desktop GPU users and are physical device readings, not tensor-allocation measurements.

## Partial qualification

24/450 gold/empty controls completed. 14/225 tasks were classified; the remaining 211 are NOT_RUN.

| Repository | Tasks | Qualified | Control errors | Preparation errors | Not run | Validation eligible |
|---|---:|---:|---:|---:|---:|---:|
| marshmallow-code/marshmallow | 9 | 4 | 5 | 0 | 0 | 3 |
| pvlib/pvlib-python | 63 | 0 | 3 | 2 | 58 | 0 |
| pydicom/pydicom | 56 | 0 | 0 | 0 | 56 | 0 |
| pylint-dev/astroid | 31 | 0 | 0 | 0 | 31 | 0 |
| pyvista/pyvista | 16 | 0 | 0 | 0 | 16 | 0 |
| sqlfluff/sqlfluff | 50 | 0 | 0 | 0 | 50 | 0 |
| Total | 225 | 4 | 8 | 2 | 211 | 3 |

All four burned tasks remain excluded from solver validation. One of the four qualified tasks is burned. Missing required test identities remain control errors even when the test command succeeds. Infrastructure outcomes are excluded from solver resolved-rate denominators.

## Calibration, separate from baselines

| Task | Seed | MTP-on grading | Patch source | Invalid calls | Turns | Solver + grader seconds |
|---|---:|---|---|---:|---:|---:|
| Marshmallow1164 | 17 | PASS | Submitted | 0 | 14 | 65.078 |
| Marshmallow1164 | 29 | FAIL | Recovered | 8 | 16 | 87.031 |
| Marshmallow1229 | 17 | FAIL | Submitted | 0 | 13 | 88.188 |
| Marshmallow1229 | 29 | FAIL | Recovered | 0 | 11 | 78.219 |
| Marshmallow1252 | 17 | FAIL | Recovered | 0 | 12 | 78.515 |
| Marshmallow1252 | 29 | NOT_GRADED: wrapper error | Recovered | 0 | 13 | Unknown; solver 49.833 |

Five graded calibration episodes produced one pass and four fails. Their guardrails are eight invalid calls out of 64 calls (12.5%), 66 turns, two submitted patches and three recovered patches. The sixth episode is ungraded and must not be imputed as a loss. The MTP-off arm never ran. No throughput winner or completed episodes/hour comparison is available.

The full B00 baseline batch has **0 episodes**, not five. ALWAYS/NEVER/SOMETIMES tags, the discriminative panel, paired variant deltas/CI and McNemar results remain NOT_RUN. These are local dev observations and establish no hosted score or hosted failure frequency.

## Repair and cleanup

The stopped v2 code and its frozen receipts remain unchanged. A separate `tools/fast_tier_v3` copy repairs normal terminal-result classification: tool, turn and time exhaustion retain gradeable returned patches; unexpected transport/kernel errors remain ERROR. The repair passed ten CPU tests and Tier 0 again (1.624 seconds, all 31 invalid edits rejected). `repair.diff` and `repair-receipt.json` record the change. No v3 inference, retry or control run occurred.

All owned model servers, CPU relays, Linux workers and task containers stopped. No unrelated process was killed. Reusable archives, images, datasets and evidence remain. The batch's final fingerprint check confirmed every frozen file unchanged. Post-cleanup physical GPU use was 475 MiB, with 23,664 MiB free.

The 15-minute report-only release check found [llama.cpp v0.6.0](https://github.com/ggml-org/llama.cpp/releases/tag/v0.6.0), published October 5. A fix for this exact crash was not verified; related reports [27454](https://github.com/ggml-org/llama.cpp/issues/27454) and [28964](https://github.com/ggml-org/llama.cpp/issues/28964) were inspected. No runtime was upgraded. No Kaggle submission occurred; the single calibration CSV remains header-only.

Recommendation: **stop this batch**. The CPU-tested repair is ready for a separately frozen continuation, preserving prior attempts and the applicable budget window. Full qualification, both throughput arms and the B00 baselines still need execution. The butler has kept the receipts; the verdict remains unfinished.
