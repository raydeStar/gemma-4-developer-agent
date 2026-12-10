# TIER1-PROXY Batch 2 — 40-turn repaired runner

Status: STOPPED.

Completed stages: TIER0, PARALLELISM_WITH_FALLBACKS, THROUGHPUT_FOUR_ARMS_40_TURNS.

Exact blocker: DISK_BUDGET_CAP_10_GiB_HOST_RESERVE.

| Repository | Tasks | Qualified | Errors | Rejected/mismatch | Not run | Validation eligible |
|---|---:|---:|---:|---:|---:|---:|
| marshmallow-code/marshmallow | 9 | 4 | 5 | 0 | 0 | 3 |
| pvlib/pvlib-python | 63 | 0 | 63 | 0 | 0 | 0 |
| pydicom/pydicom | 56 | 2 | 16 | 0 | 38 | 1 |
| pylint-dev/astroid | 31 | 0 | 0 | 0 | 31 | 0 |
| pyvista/pyvista | 16 | 0 | 0 | 0 | 16 | 0 |
| sqlfluff/sqlfluff | 50 | 0 | 0 | 0 | 50 | 0 |

Classification totals: {"QUALIFIED": 6, "CONTROL_ERROR": 76, "PREPARATION_ERROR": 8, "NOT_RUN": 135}.

Controls attempted: 164/450. B00 episodes: 8.

Runtime selection: {"slots": 3, "MTP": false, "episodes_per_hour": 128.6311501768633}.

Baseline guardrails: {"episodes": 8, "invalid_calls": 0, "tool_calls": 0, "invalid_call_rate": null, "turns_used": 0, "submitted_patches": 0, "recovered_patches": 0, "episode_wall_seconds": 682.2029999999941, "infrastructure_errors": 0}.

Cleanup: {"owned_ids_remaining": [], "cleanup_verified": true, "retained_files": true}. Frozen files unchanged: True.

Multi-slot MTP invalid-vector-subscript remains a recorded limitation. No runtime upgrade or Kaggle call was made by this runner; any separately authorized upload has its own receipt.

Error events: 160; distinct error tasks: 84.

| Root evidence/cause | Error events |
|---|---:|
| MISSING_REQUIRED_TEST_IDENTITIES_UNDERLYING_CAUSE_UNRESOLVED | 40 |
| INVALID_JUNIT_XML | 112 |
| IMAGE_NOT_FOUND | 7 |
| IMAGE_PULL_TIMEOUT | 1 |

| Repository | Cause | Error events |
|---|---|---:|
| marshmallow-code/marshmallow | MISSING_REQUIRED_TEST_IDENTITIES_UNDERLYING_CAUSE_UNRESOLVED | 10 |
| pvlib/pvlib-python | INVALID_JUNIT_XML | 112 |
| pvlib/pvlib-python | IMAGE_NOT_FOUND | 6 |
| pvlib/pvlib-python | IMAGE_PULL_TIMEOUT | 1 |
| pydicom/pydicom | MISSING_REQUIRED_TEST_IDENTITIES_UNDERLYING_CAUSE_UNRESOLVED | 30 |
| pydicom/pydicom | IMAGE_NOT_FOUND | 1 |

Proposed next-batch fix (70.0% of errors; not applied): Next batch: reproduce this diagnostic on synthetic plumbing or generic image metadata, propose the minimal repair and requalify. Underlying cause is not yet established.

Batch 1 five graded 50-turn episodes are PROBE, excluded from baselines and calibration. Batch 2 throughput arms and baselines use 40 turns; throughput outcomes remain separate from baseline outcomes.
