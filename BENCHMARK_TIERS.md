# Local benchmark tiers — frozen quick screen v1

The full `dev-v2` neutral first pass remains the local baseline: **5/10** strict clean-verifier solves, ten qualified tasks, and **2,079.531 seconds** summed end-to-end run time. It is a GGUF/MTP proxy, not a hosted Kaggle score. This document defines a cheaper *sentinel* screen without changing the agent, task budgets, model, sandbox, or grader.

## Decision and fidelity boundary

Primary lane: **harness capability**. The fast screen asks whether the same agent/tool/verifier pipeline still behaves on a few known public tasks after a change; it does **not** estimate the ten-task solve rate or hidden-task accuracy. The screen was selected **after** the full outcomes were known, explicitly to include a PASS and FAIL in each of the two available repositories. That makes it useful for detecting regressions but invalid as an unbiased new accuracy sample. Do not cite its PASS fraction as a competition-quality score.

| Tier | Frozen tasks | Historical summed full-run time | Use |
| --- | --- | ---: | --- |
| Static checks | No model calls | Under a minute expected | Validate manifests, agent hash, controls, Docker and model file identities. |
| Smoke | `fastapi_14786` only | 125.297 s | Check the actual endpoint, tool path, patch and clean verifier; no solve-rate claim. |
| Quick sentinel | `fastapi_14786`, `rich_4077`, `fastapi_14482`, `rich_3934` in that order | 743.6 s (about 12m 24s) | Two repos, one original PASS and FAIL per repo. Budget **20 minutes of admission time**, sequential, no retries. |
| Full confirmation | All ten frozen `dev-v2` tasks | 2,079.531 s (about 34m 40s) | Required before treating an agent change as a general local dev-v2 gain. |

The four historical full-run times, in quick-screen order, were 125.297, 184.97, 220.97 and 212.33 seconds. These are **planning estimates, not speed guarantees**. Each task keeps four agent minutes, 60 tool calls, 40 turns and a 60-second shell-command timeout. Stop admitting another task if its historical full-run time plus a 60-second margin does not fit the remaining quick-screen wall allowance. A task already admitted is allowed to finish under the existing runner's own watchdog; report a partial screen if the allowance expires. Stop immediately after an infrastructure error. Never selectively rerun an unfavorable task.

For this frozen neutral calibration, the agent hash is `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`, the dev-v2 manifest hash is `887a10c04eddadaa59bb8b0945013ebef82c59c06a6e03c7cfde97a9de2f0cca`, and the pinned main/draft/server SHA-256 identities are `179cfb99212709597eae5929112cfca677e1bbf566178b479ae1da0c4772874b`, `53c6d04fd0d2add103ec63c4122a98e0be57fbf1995038689236481805b4a970`, and `7b886298b688509ced3e92b420edd57dd3d665da72c1fc207d7a537be5870352`. The existing `swebench-sandbox:compat-v1` image and all four frozen verifier-control receipts remain required. The quick runner orchestrates the **existing** `gguf_harness_smoke.py` and writes its own ledger under `experiments/quick-v1/`; it must not append to or reinterpret the completed full-campaign ledger.

## How to use a quick result

For a future candidate, freeze its configuration and a compatible versioned runner **before** inference. Compare candidate and unchanged neutral on the same four tasks, alternate order when possible, retain per-task outcomes and wall time, and investigate any formerly solved task that fails. A four-task apparent gain is only a screen: repeat the exact candidate, then run the full ten-task dev-v2 panel as confirmation. The disjoint holdout remains sealed until a separately justified promotion. No candidate, E01, holdout, training, or Kaggle submission is authorized by this screen.

## Hosted-parity limits that speed does not fix

The local profile is Google QAT Q4_0 GGUF on llama.cpp b11146 with MTP3, not Kaggle's required CT checkpoint and hosted service. Its MTP output was not token-equivalent to the no-MTP local control; inherited `min_p=0.05` adds another sampling difference. The local official CLI uses fresh task containers and does not enable the README's hosted compaction/cache configuration. The derived local verifier image is qualified on these public tasks but is not proven identical to the private grader. Merely choosing fewer tasks leaves all these differences in place; changing any of them needs a separately versioned, paired qualification, not a silent edit to this baseline.

## Neutral calibration completed 2026-09-26 UTC

The [quick plan](experiments/quick-v1/plan.json) was frozen before GPU work. The [quick runner](official/probes/bench_quick.py) reused the unchanged single-task runner and wrote only to [its separate ledger](experiments/quick-v1/ledger.jsonl). Five non-GPU scheduler tests passed before plan creation. All four launchers exited 0; each task had one valid official CLI evaluation and a terminal receipt; there were no infrastructure errors. The original ten-task campaign ledger was not modified.

| Task | First-pass neutral | New neutral | New full-run time | Evidence |
| --- | --- | --- | ---: | --- |
| `fastapi_14786` | PASS | PASS | 140.047 s | [receipt](runs/gguf-bench-quick-neutral-fastapi_14786-r3-20260926t00200601/receipt.json) |
| `rich_4077` | PASS | FAIL | 204.219 s | [receipt](runs/gguf-bench-quick-neutral-rich_4077-r3-20260926t00200602/receipt.json) |
| `fastapi_14482` | FAIL | FAIL | 188.484 s | [receipt](runs/gguf-bench-quick-neutral-fastapi_14482-r3-20260926t00200603/receipt.json) |
| `rich_3934` | FAIL | FAIL | 146.015 s | [receipt](runs/gguf-bench-quick-neutral-rich_3934-r3-20260926t00200604/receipt.json) |

Measured summed full-run time was **678.765 seconds (11m 18.765s)**, versus **2,079.531 seconds (34m 39.531s)** for the original ten-task first pass: about **67.4% less run time**. The actual serialized quick-screen launcher interval, including orchestration gaps, was **741.578 seconds (12m 21.578s)**, from 00:20:11.484 to 00:32:33.062 UTC; no equivalent contiguous wall interval exists for the interleaved original ten-task campaign. This is not a like-for-like score comparison: the task counts and selection differ. The new sentinel had **1 PASS / 4 valid evaluations**, which is *not* an estimate of either the ten-task result or Kaggle performance. `rich_4077` passed in both earlier neutral trials but failed this trial with one clean-verifier failure after hitting the 40-turn budget. That disagreement shows why a single short panel needs a contemporaneous neutral control and a full-ten confirmation before claiming improvement. `fastapi_14482` again failed, this time with malformed tool JSON and no patch; `rich_3934` produced a patch but failed its clean verifier. None was silently retried.

For a future screen, make a **new versioned plan** before inference; this completed plan is deliberately not reusable or overwriteable. The quick runner's `status` command is read-only, and `run --max-runs 1` is a bounded smoke option *only for an unrun plan*. An agent or runtime change requires a separately pinned runner/plan and a paired neutral comparison. The ten-task first-pass receipts remain immutable and are never recomputed from quick-screen runs.
