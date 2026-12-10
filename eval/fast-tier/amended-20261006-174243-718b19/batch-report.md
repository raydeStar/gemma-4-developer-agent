# TIER1-PROXY first B00 baseline batch

Status: STOPPED.

Completed: TIER0, PARALLELISM_WITH_FALLBACKS.

Exact blocker: `{"label": "TIER1-PROXY", "instance_id": "marshmallow-code__marshmallow-1252", "seed": 29, "status": "ERROR", "error": "Agent exceeded tool call budget (10 calls)", "returned_patch_sha256": "0ba1ce3fc7af1d8ec7aabefe7c8263137a7b64f6ab49199fab67a4eea1bb3741", "patch_bytes": 3025, "patch_kind": "RECOVERED", "tool_calls": 11, "invalid_calls": 0, "turns": 13, "budget_exhaustion": true, "model_runtime": {"agent_runner": "/mnt/c/Users/Ayric/Documents/Codex/2026-10-05/task-2/gemma-eval-contract-2026-10-05/pinned/wheels/swegemma-0.2.7-py3-none-any.whl/swegemma/harness/agent_runner.py", "verifier": "/mnt/c/Users/Ayric/Documents/Codex/2026-10-05/task-2/gemma-eval-contract-2026-10-05/pinned/wheels/swegemma-0.2.7-py3-none-any.whl/swegemma/harness/verification.py", "compiler": "/mnt/c/Users/Ayric/Documents/Codex/2026-10-05/task-2/gemma-eval-contract-2026-10-05/pinned/runtime-assets/adk_submission-0.2.12-py3-none-any.whl/adk_submission/compiler.py", "versions": {"google-adk": "1.36.1", "swegemma": "0.2.7", "adk-submission": "0.2.12"}}, "cleanup_verified": true, "wall_seconds": 49.83260895800049}`

| Variant | Episodes | Resolved | Rate | Paired delta | Discordants | Exact McNemar p |
|---|---:|---:|---:|---:|---:|---:|
| B00 | 0 | 0 | NOT_RUN | — | — | — |

Elapsed: 632.69 seconds. Episodes/hour: NOT_MEASURED.

Cleanup: {"owned_ids_remaining": [], "cleanup_verified": true, "retained_files": true}. Frozen files unchanged: True.

These local dev outcomes do not establish hosted lift. No Kaggle submission occurred.
