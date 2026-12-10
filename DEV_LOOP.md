# Dev loop — owner-authorized 2026-10-07

Owner decision (Mark, in chat, 2026-10-07): test runs on published training
tasks do not need the promotion process. `PROMOTION_POLICY.md` is unchanged and
still governs uploads, final selection, promotion and the reserved validation
tasks. This file decides what may be *tested*; that one decides what may be
*shipped*.

## Allowed without further approval

- Local inference (the GGUF stand-in under `official/gguf-standin/`, or any
  local server) and local Docker or subprocess task sandboxes.
- Kaggle notebook GPU sessions for test runs, within the notebook quota.
- `swegemma eval` or the existing fast-tier runners, with B00 or any candidate.
- Editing candidate bundles between dev-loop runs. A candidate is a draft until
  it enters the promotion process.

No rubric score, holdout attestation, frozen-binding receipt or per-run
authorization is required.

## Task pool

Use tasks in `official/competition/tasks.jsonl` except:

- `excluded_task_ids` in `experiments/process-v1/policy.json` (includes the
  quarantined `fastapi_14482`);
- the `confirmation` and `singleton_sentinel` splits in
  `official/competition/experiment-split-v1.json`.

Those stay clean for real validation. Everything else (about 90 tasks) is fair
game, including tasks already exposed in earlier experiments.

Harness output (patches, traces, logs, test output) may be read freely. Do not
copy a task's reference patch or test patch into a prompt or candidate.

## Recording

- Each run writes to `eval/dev-loop/<YYYYMMDD-HHMM>-<label>/`.
- Add one row per run to the dev-loop log in `STATUS.md`, failures and
  infrastructure errors included. Report results as `resolved/attempted` with
  the denominator visible.
- Dev-loop results choose what to test next. They are not promotion evidence.

## Scope discipline

`STATUS.md` names the current lane and its next action. Work on that. When a
session finishes or stops, it updates `STATUS.md` and stops. Side questions go
into the idea queue in `STATUS.md`; they do not become new scratch folders.
