# Gemma 4 developer agent: progress report

Historical setup/smoke-stage report. The later completed foundation-sprint results and E01 disposition are in `EXPERIMENT_STATUS.md`.

25 September 2026. Scope: official competition reconnaissance, local setup, a fast same-architecture prototyping profile, and one bounded reliability experiment. Evidence is local unless stated otherwise; no Kaggle submission or hidden-task score exists.

## Where we stand

The official task and harness inventory, submission contract, tool behavior, budget accounting, model resources, rules, and local setup are documented in `COMPETITION_RECON.md` and `BOOTSTRAP.md`. The official Docker sandbox, separate harness/inference environments, neutral six-tool agent, and unchanged/reference verifier controls are established. The frozen `rich_3894` controls show unchanged code fails and the supplied reference passes. The exact CT checkpoint served through local vLLM with a user-approved process-local prefetch fix, but its four minute neutral smoke timed out before a completed model response; the original checkpoint and wheel are unchanged. `RUNTIME_QUALIFICATION.md` preserves that result.

For practical iteration on the RTX 4090, the user authorized Google's 31B QAT Q4_0 GGUF with a matching QAT assistant. The pinned llama.cpp/MTP profile measured **94.86–111.23 generated tokens/s** on three short coding continuations and passed parsed tool checks. Plain Q4_0 decoding was about 38–41 tokens/s. Exact output-token equality with plain decoding failed on all nine frozen requests, so this profile is a fast local stand-in. `SPEED_QUALIFICATION.md` records hashes, timing, GPU placement, prompts and limits.

The first real official CLI task through the fast profile resolved `rich_3894` in **173.12 seconds**. The agent submitted a patch; the independent clean verifier reported **42 passed, four skipped**. Authenticated Windows-to-WSL routing, real Docker tools, patch capture, verification, and owned-resource cleanup all worked. Its trace exposed a 16,384-token repetitive response after a truncated tool result; the existing harness continuation nudge recovered submission. `GGUF_SMOKE_QUALIFICATION.md` has the full receipt.

## This turn's bounded reliability experiment

Before the run, `OUTPUT_CAP_EXPERIMENT.md` declared one change: lower the agent's per response output cap from 16,384 to **2,048 tokens**. The agent prompt, tools, thinking flag, model, sampling and all time/tool budgets stayed the same. The candidate configuration is `submissions/e1-output-cap/agent.yaml`, SHA-256 `71c52f814f4dd27b878d13b2ff28a244e92719e832357ba84302f1fe0efc0abd`. The official CLI was invoked once, again on `rich_3894`; it completed in **60.89 seconds**, with **42 passed, four skipped**. It ran a focused test, removed its temporary reproduction file after noticing it in the first patch, then submitted the one-file patch cleanly.

| Measure | Prior neutral run | New output-cap run |
|---|---:|---:|
| Task time | 173.12 s | 60.89 s |
| Completion tokens | 18,880 | 3,469 |
| Model calls / budgeted tools | 11 / 8 | 15 / 12 |
| Longest response | 16,384 tokens | 1,708 tokens |
| Final patch | Two files | One file |
| Clean verifier | 42 passed, four skipped | 42 passed, four skipped |

**Verdict: the declared development diagnostic passed, but the proposed mechanism is unproven.** The new run never hit the 2,048-token cap; the two runs took different paths and were not interleaved or repeated. The shorter time and tidier patch cannot be attributed to the cap from this evidence. Keep `e1-output-cap` as an experimental configuration, not a promoted baseline. The known local backend min-p 0.05 and model-format/runtime differences also prevent hosted parity claims.

## Ready for the next load

The next meaningful experiment is a newly frozen paired repeat of the neutral and capped agents, followed by a disjoint public task if the effect reproduces. A saved pre-loop input replay can test whether the cap actually interrupts the repetitive continuation. Investigate bounded tool output and explicit success markers as a separate mechanism, since the first run's 5,000-character truncation hid its marker. Do not interpret a win on `rich_3894` alone as general task reliability. Broader screening, training and competition upload remain future decisions with their own budgets and evidence gates.

The latest run receipts are under `runs/gguf-smoke-20260925T182020781393Z/` and `runs/gguf-output-cap-20260925T183540969763Z/`. Both contain exact commands, source snapshots, endpoint envelopes, official task logs/traces, submitted patches, verifier logs, and GPU/cleanup receipts. Those artifacts and model files are Git ignored. No model service or port 8001 listener remains; the original sandbox image and the unrelated running Docker container were preserved.
