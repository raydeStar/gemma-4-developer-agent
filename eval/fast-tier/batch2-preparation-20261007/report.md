# Batch 2 prepared — upload target unresolved

No Kaggle upload or Batch 2 GPU/task execution has occurred. The user requested upload first, then Batch 2. The exact submission agent/archive remains unidentified; the repaired runner is local infrastructure rather than a Kaggle agent. The read-only Kaggle check showed one allowed submission and retained B00 submission 56596078 at 0.12. The current normal uploader requires the exact archive and a passing evidence gate. Existing known score-first candidates have BLOCKED gate records; Batch 1 produced no new qualified candidate.

`tools/fast_tier_v4` is prepared for a new, separately frozen Batch 2:

- 40-turn throughput, B00 baseline and variant episodes; six B00 tools and sampling retained. The inherited one-minute session, ten counted tools and sixty-second command bounds are explicitly recorded.
- Same three tasks and two seeds for MTP-on/one slot versus MTP-off/two, three and four slots. Fastest complete measured arm selected for the remainder.
- Resume the 14 classified qualification tasks without retry and continue 211 tasks. All 225 remain in the panel; burned exclusions persist.
- Control/preparation error counts by repo and root evidence/cause, with event/task denominators kept separate. Unknown underlying causes stay unresolved. A dominant cause receives a proposed fix only in the end-of-batch report; no mid-batch repair.
- Independent classification guard for normal budget exhaustion versus genuine episode plumbing errors. Frozen-file and finite budget guards remain active.

Twelve CPU tests passed. Tier 0 passed in 1.790 seconds, covering all 143 recorded responses and rejecting 31 invalid edits, with no inference. CPU compilation confirmed 40 turns, 4,096 thinking tokens and exact six-tool/sampling settings. The loopback ADK/LiteLLM transport check passed. Owned CPU helpers were cleaned up; no task containers remain. Code is ready but has not yet been frozen for execution; the runtime entry point freezes after all preflight checks.

Batch 1's five graded episodes used a **configured 50-turn cap**, not 40. Their append-only adjudication labels them **PROBE** and excludes them from baselines and calibration. Original receipts remain unchanged. They used a one-minute session and ten counted tools; actual used turns were 14, 16, 13, 11 and 12.

The inherited metadata contains 18 error events across ten error tasks: ten missing-required-identity events (underlying cause unresolved), six invalid-JUnit events, one missing image and one image-pull timeout. These are diagnostic evidence, not solver losses. The counts are saved in `inherited-error-evidence.json`.

Exact blocker: **the agent archive to upload has not been identified**. No archive was chosen arbitrarily, and no evidence or approval gate was bypassed. Batch 2 launch remains pending that answer to preserve the requested upload-first ordering.
