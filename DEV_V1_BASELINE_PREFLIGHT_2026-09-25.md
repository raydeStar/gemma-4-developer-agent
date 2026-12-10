# Dev-v1 B00-neutral baseline: preflight stop

**Requested label:** “Local dev-v1 baseline using GGUF/MTP proxy. Not a Kaggle leaderboard score or hosted-runtime parity claim.”

**Result:** A valid dev-v1 baseline was **not established**. Preflight stopped on an unqualified independent verifier and the absence of a supported current dev-v1 resume runner. No model inference or benchmark command was run during this 2026-09-25 22:07–22:15 UTC goal turn. Do not read the counts below as an agent solve-rate estimate.

## Counts and task outcomes

The frozen `benchmarks/dev-v1.json` schedules 10 distinct B00-neutral tasks (SHA-256 `e0fb26e2c674eba2d0f71d6d2e82855b2db2e1e5cfd4b07baf381636d05e1792`). One B00-neutral attempt predates this turn and is preserved in the raw ledger. Its raw `FAIL` field is superseded for baseline accounting by `experiments/adjudications.jsonl`: the evaluation was invalid because the independent verifier could not collect tests.

| Task | Baseline status | Evidence |
| --- | --- | --- |
| `fastapi_14356` | **ERROR** | Historical run; verifier exit 2, two collection errors before assertions. |
| `fastapi_14786` | **NOT_RUN** | No matching dev-v1 B00 receipt. |
| `fastapi_12942` | **NOT_RUN** | No matching dev-v1 B00 receipt. |
| `rich_4006` | **NOT_RUN** | No matching dev-v1 B00 receipt. |
| `rich_3935` | **NOT_RUN** | No matching dev-v1 B00 receipt. |
| `rich_3772` | **NOT_RUN** | No matching dev-v1 B00 receipt. |
| `requests_7309` | **NOT_RUN** | No matching dev-v1 B00 receipt. |
| `requests_7328` | **NOT_RUN** | No matching dev-v1 B00 receipt. |
| `requests_6589` | **NOT_RUN** | No matching dev-v1 B00 receipt. |
| `httpx_3672` | **NOT_RUN** | No matching dev-v1 B00 receipt. |

Scheduled **10**; historical attempted **1**; valid completed **0**; **PASS 0, FAIL 0, ERROR 1, NOT_RUN 9**. Coverage is **0 valid evaluations / 10 scheduled tasks**. Solve rate is **unavailable**: there are no valid evaluations in the denominator. The historical invalid attempt consumed 205.641 seconds end to end, including 177.4 seconds in the task; a valid baseline total and median task time are unavailable. New inference time in this goal turn was zero.

## Historical attempted command and measurements

The one task was launched at 2026-09-25 19:30:36 UTC with this command, recorded in the archived launcher log (the executable path below is the literal logged path):

```powershell
& 'C:\Users\Ayric\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.11_qbz5n2kfra8p0\python.exe' 'C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\probes\gguf_harness_smoke.py' --submission e0-neutral --task-id fastapi_14356 --experiment-id B00-neutral --arm neutral --trial 1 --run-name gguf-bench-neutral-fastapi_14356-r1-20260925t19102900
```

This turn executed **no** benchmark command. For the historical attempt only: 34 model calls, 31 budgeted tool calls, 7,405 completion tokens, 498,027 cumulative prompt tokens (477,946 cached), zero continuation/recovery events, and an 1,803-byte patch affecting `fastapi/dependencies/utils.py` and `reproduce_issue.py`. The agent invoked `pytest tests/test_params.py` and `pytest tests/test_query.py`; these are not the independent verdict. The independent verifier exited 2 during test collection with missing `typing_inspection` and `dirty_equals`, so patch correctness is unknown. These token and time figures describe an **invalid attempted run**, not a completed baseline total.

## Preflight and identity

- Frozen B00-neutral agent config SHA-256: `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`; original v1 runner: `a3e8a506e827e796d0253fc87ae63464bb09179faedd78314042343762ac7411`; supervisor: `c6df0a9f9ddd57c28f6f3911a067437f396e56e1b6833635a0af340f1ddf4221`.
- Pinned GGUF/MTP main model SHA-256: `179cfb99212709597eae5929112cfca677e1bbf566178b479ae1da0c4772874b`; draft model: `53c6d04fd0d2add103ec63c4122a98e0be57fbf1995038689236481805b4a970`; llama-server executable: `7b886298b688509ced3e92b420edd57dd3d665da72c1fc207d7a537be5870352`; qualified speed manifest: `243db5c89b2f26c6076332cabd38d29a9588cf975d688aa41e395f39448f2961`. File hashes were rechecked this turn and match the v1 plan/receipt.
- Docker and Ubuntu WSL Docker CLI responded (server 29.7.2); original and derived sandbox images were present. Unrelated running container was left untouched. The GPU had available memory. An inference endpoint was **not launched or contacted**: verifier/runner readiness failed first.
- Repository branch is `master` with no commit yet (`git_commit: null`); existing project files are untracked or ignored, not a clean committed tree. No user files were reset or discarded.
- The current `official/probes/gguf_harness_smoke.py`, `official/probes/gguf_smoke_wsl.py`, and `official/probes/bench_ledger.py` are pinned to `dev-v2.json`; `official/probes/bench_campaign.py` is pinned to `campaign-v2`. The archived v1 runner snapshot still imports the current v2 ledger validator, so it is not a supported exact v1 resume command. Substituting v2 would change the task set and sandbox profile.
- Additional dev-v1 task qualification receipts show the original slice needs a versioned verifier decision: `requests_7309` has no discriminating negative control; `requests_7328` and `requests_6589` have failing reference controls; `httpx_3672` fails collection. The later derived compatibility profile and dev-v2 B00 result do **not** qualify the exact original dev-v1 baseline.

## Failure mode and next experiment

The observed failure is **verifier infrastructure**, not a proven agent-code failure. The historical FastAPI verifier log records `ModuleNotFoundError` for `typing_inspection` and `dirty_equals` before assertions; the preserved adjudication correctly marks `evaluation_valid: false`. No E01, holdout, training, paid service, Kaggle submission, or candidate promotion was performed in this goal turn.

**Proposed, not executed:** first version and qualify a dev-v1-compatible verifier/runner while retaining the frozen task list, B00 config, model, sampling, and task budgets. On each task, require a reference control that passes and an unchanged negative control that fails for the intended reason, or explicitly mark that task unqualified. Then run one bounded B00 pass only across qualified tasks; do not relabel dev-v2 results as dev-v1. This prerequisite needs a new, explicit campaign/profile decision because the original frozen verifier did not meet the baseline contract.

Evidence: `experiments/campaign-v1/plan.json`, `experiments/campaign-v1/halt.json`, the timestamped launcher log there, `experiments/ledger.jsonl`, `experiments/adjudications.jsonl`, and `runs/gguf-bench-neutral-fastapi_14356-r1-20260925t19102900/` (receipt, trace, patch, verifier log). The earlier, different dev-v2 campaign is documented in `EXPERIMENT_STATUS.md`.
