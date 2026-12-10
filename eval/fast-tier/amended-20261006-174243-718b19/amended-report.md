# TIER1-PROXY amended B00 batch

Status: STOPPED.

Completed stages: TIER0, PARALLELISM_WITH_FALLBACKS.

Exact blocker: {"label": "TIER1-PROXY", "instance_id": "marshmallow-code__marshmallow-1252", "seed": 29, "status": "ERROR", "error": "Agent exceeded tool call budget (10 calls)", "returned_patch_sha256": "0ba1ce3fc7af1d8ec7aabefe7c8263137a7b64f6ab49199fab67a4eea1bb3741", "patch_bytes": 3025, "patch_kind": "RECOVERED", "tool_calls": 11, "invalid_calls": 0, "turns": 13, "budget_exhaustion": true, "model_runtime": {"agent_runner": "/mnt/c/Users/Ayric/Documents/Codex/2026-10-05/task-2/gemma-eval-contract-2026-10-05/pinned/wheels/swegemma-0.2.7-py3-none-any.whl/swegemma/harness/agent_runner.py", "verifier": "/mnt/c/Users/Ayric/Documents/Codex/2026-10-05/task-2/gemma-eval-contract-2026-10-05/pinned/wheels/swegemma-0.2.7-py3-none-any.whl/swegemma/harness/verification.py", "compiler": "/mnt/c/Users/Ayric/Documents/Codex/2026-10-05/task-2/gemma-eval-contract-2026-10-05/pinned/runtime-assets/adk_submission-0.2.12-py3-none-any.whl/adk_submission/compiler.py", "versions": {"google-adk": "1.36.1", "swegemma": "0.2.7", "adk-submission": "0.2.12"}}, "cleanup_verified": true, "wall_seconds": 49.83260895800049}.

| Repository | Tasks | Qualified | Errors | Rejected/mismatch | Not run | Validation eligible |
|---|---:|---:|---:|---:|---:|---:|
| marshmallow-code/marshmallow | 9 | 4 | 5 | 0 | 0 | 3 |
| pvlib/pvlib-python | 63 | 0 | 5 | 0 | 58 | 0 |
| pydicom/pydicom | 56 | 0 | 0 | 0 | 56 | 0 |
| pylint-dev/astroid | 31 | 0 | 0 | 0 | 31 | 0 |
| pyvista/pyvista | 16 | 0 | 0 | 0 | 16 | 0 |
| sqlfluff/sqlfluff | 50 | 0 | 0 | 0 | 50 | 0 |

Classification totals: {"QUALIFIED": 4, "CONTROL_ERROR": 8, "PREPARATION_ERROR": 2, "NOT_RUN": 211}.

Controls attempted: 24/450. B00 episodes: 0.

Runtime selection: {}.

Baseline guardrails: {"episodes": 0, "invalid_calls": 0, "tool_calls": 0, "invalid_call_rate": null, "turns_used": 0, "submitted_patches": 0, "recovered_patches": 0, "episode_wall_seconds": 0, "infrastructure_errors": 0}.

Cleanup: {"owned_ids_remaining": [], "cleanup_verified": true, "retained_files": true}. Frozen files unchanged: True.

Multi-slot MTP invalid-vector-subscript remains a recorded limitation. No runtime upgrade or Kaggle submission occurred.
