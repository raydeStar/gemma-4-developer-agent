# Runtime options after both c32 submissions timed out — 26 October 2026

Research only. No inference, service start, Docker action, upload, candidate edit, new task consumption, or promotion. This note uses pinned package code, existing development metadata and trace timestamps, and the live read-only hosted receipt. It does not inspect reference/test patches, hidden assertions, quarantined content, or reserved task content.

## Decision

**The next useful runtime question is whether a smaller per-task cap preserves enough of c32's solve behavior while producing measurable wall savings. A nine-minute cap is not justified.** First close the exact-v2 hosted anchor question through the separately authorized upload process. This runtime review's **minority proposal for advisor reconciliation** is **c32-lean with only `max_time_minutes: 8 -> 7.5`**. Keep its other bytes frozen, including its imperfect prompt. Do not assume this is sufficient to complete hosted evaluation or that the coordinating review agrees with this comparator choice.

**Comparator choice is unresolved.** Applying the cap to c32 retains the stronger development solve lead and avoids the unproven lean prompt changes. Applying it to lean starts from the existing attempted wall-offset package. The available noncontemporaneous c32-versus-v2 and lean-versus-v2 runs cannot determine which base is better. A cap-risk audit must precede the final base choice; the coordinating review currently favors cap-only c32 or deferring that choice until the audit. The shared question is the time-cap tradeoff, not agreement on lean7.5.

The [live receipt](hosted-metadata-20261026T151233Z.json), captured at 15:12 UTC on 26 October, records both c32 57605562 and c32-lean 57639992 as runtime errors with empty scores. API status `COMPLETE` is terminal processing, not a scored success. The purported lean headroom has therefore failed its hosted completion test.

The CPU audit below exposes real solve risk from a lower cap; it does not authorize shipping it. The research target is useful completed evaluations, not the most flattering uncensored bench number.

## What is actually configurable

| Surface | Evidence from pinned package or README | Consequence |
|---|---|---|
| Per-task budget | `HARNESS_README.md` lines 526–550: `timeout_seconds`, `max_tool_calls`, `max_time_minutes`, `max_turns`; `swegemma/harness/agent_runner.py` lines 713–727 wraps the agent loop in `asyncio.timeout` | A time-cap change is supported and bounds each agent episode. It does not bound sandbox setup or guarantee the total hidden run fits. |
| Low-budget warning | `swegemma/tools/base.py` lines 47–66: attach warning when remaining counted calls are <=10, for budgets >=20 | Changing 28 to 32 moves warning onset from call 18 to 22 as well as adding four callable actions. There is no separate exposed warning-threshold knob. |
| Custom callbacks | `adk_submission/compiler.py` lines 59–64 defaults `callback_registry=None`; `swegemma/harness/agent_runner.py` lines 616–628 supplies no registry; resolver lines 83–85 returns `{}` when absent | YAML callback fields do not provide an uploadable custom warning or deterministic early-stop hook in this path. A warning-only ablation would be harness research unless a supported runtime path is first demonstrated. |
| Compaction | Local official README lines 553–562: App config, interval 5, overlap 2, token threshold 14,336, retention 5 | Do not describe a universal step-15 compaction cliff. The token threshold matters; neither threshold nor retained source count is a submission YAML setting. |
| Source retention | Earlier source-refresh skill experiment ended 6/6 versus 6/6 on one synthetic task; skill unused (`STATUS.md`, 22 October) | Mechanically available script tools are not evidence of model adoption. Automatic injection remains unsupported by the audited submission surface. |
| Sampling/output limits | README lines 146–151 permits generation settings; c32-lean currently has thinking budget 4,096, output cap 8,192 | Available knobs, but runtime savings can destroy reasoning or tool-call completion. They need their own treatment identity. |
| Turn limit | `max_turns: 80` currently; runner lines 790–801 and 947–957 enforce model-call budget | Could deterministically truncate long refusal/malformed-call tails, but also valid recovery. Audit the joint solved-run distribution first. It is not interchangeable with counted tool calls. |

Primary package identities inspected without importing or executing the harness:

- `official/hosted-wheels-latest/swegemma-0.2.11-py3-none-any.whl`: SHA-256 `63f054a3d42eb6c582e2b42195f96b22f4b9ee69d6e42ae62cedeb4dd6cf5480`.
- `official/hosted-wheels-0.2.13/adk_submission-0.2.13-py3-none-any.whl`: `8a19afc752aa6cec4e98e25b09aa1fe4b020ad902af8f014d294c85d70247d5d`.
- `official/competition/HARNESS_README.md`: `3d6e57a13234cb4e783ba24eaab486459af76e0923ea4c6607cd41cc8961bbbb`.

The current [official ADK compaction documentation](https://adk.dev/context/compaction/) was read on 26 October. It places compaction on the App and distinguishes token-triggered and sliding-window strategies. It supports that conceptual distinction, not a claim that its latest defaults match this pinned competition package. Kaggle overview/thread pages returned no readable text in this web check; the fresh API receipt establishes today's timeout result.

## Lean's proposed stopping mechanism remains unproven

The [25 October readout](../../eval/dev-loop/20261025-c32lean/README.md) reports **six post-budget calls in each arm, spread across four tasks per arm**. Its added stop-after-BudgetExceeded sentence made no visible difference in that count. The -2.1% mean task-time result may reflect other instructions or trajectory variation. It is not proof that the intended ~4% post-budget waste was recovered.

Pinned code explains the opportunity and limitation: counted tools are refused once the budget is exhausted (`context.py` lines 467–482), but the ADK invocation can continue emitting requests until it returns. The outer loop checks exhaustion after `runner.run_async` completes (runner lines 932–945). A prompt asking for a final answer can shorten this tail if the model obeys; it is not a hard stop. Free submission/status tools exist, so describe this as the counted source-editing tools being refused, not every possible tool being disabled.

Also, c32-lean's prompt still states **28 calls**, while its config grants 32. That mismatch is part of the tested/uploaded artifact. Updating the number changes the candidate and must not be slipped into a cap-only comparison.

## Cheap cap-risk calculation from existing swing15 traces

Input: `eval/dev-loop/20261025-c32lean/kaggle-l4/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32-lean/working/full54/summary.json`, SHA-256 `57cbafb9128102ea46c851821494b181c83b80d35bed671d84ab2815caec59b3`, and the existing per-arm trace timestamps. Policy and reserved-split metadata were consulted before this analysis. No task body, patch content, or test-output field was used.

Method: for each episode, estimate active agent seconds as last recorded `elapsed_s` minus the initial `task_prompt` timestamp. For explicit `Agent exceeded session timeout (6.0 min)` rows, substitute the known 360-second bench cap so an unrecorded cancelled decode is not mistaken for saved time. There are seven such rows in lean and five in v2. Apply `sum(max(0, seconds - proposed_cap))/sum(seconds)` to the fixed observed trajectories. With time scale 0.75, hosted settings 7.5/7/6.5/6 minutes map to bench caps 337.5/315/292.5/270 seconds.

| Cap-only scenario | Lean estimated agent-time clipping, 15 episodes | Lean resolved episodes ending after cutoff, of 5 |
|---|---:|---:|
| 8 -> 7.5 min | 3.71% | 2 |
| 8 -> 7 min | 8.07% | 2 |
| 8 -> 6.5 min | 12.81% | 3 |
| 8 -> 6 min | 18.13% | 3 |

The two late resolved lean episodes are `pvlib_1154` (347.80 active seconds) and `pvlib_1707` (347.18). Their final successful patches may already have existed at an earlier cutoff; that has not been checked. Conversely, changing the cap can change the entire trajectory through the initial budget prompt. **These are late-ending risks, not measured lost solves, counterfactual scores, or hosted savings predictions.** The flagged v2 `pydicom_1000` evaluator row remains flagged; it does not turn lean's aggregate +1 into a reliable gain. Excluding that pair leaves the same two late lean endings among four remaining lean successes.

Do not perform this clipping on `summary.duration_seconds`: that field contains more than the agent loop, with some solved totals exceeding the 360-second agent cap. Trace timestamps and explicit timeout records are needed. Even the corrected estimate omits complete setup/startup and comes from a selected high-variance development panel rather than the hidden workload.

## Ranked diagnostics and explicit stop rules

1. **Cap-only 7.5-minute diagnostic, after the exact-v2 anchor decision.** Compare frozen c32-lean-8 against c32-lean-7.5 on an already-exposed, eligibility-checked development panel containing the late solved tasks and stable solved regressions. Same calls, prompt, sampling, engine and arm-order protocol. Record complete scheduled denominators, solved-task regressions, agent seconds, total task seconds, and denied/post-budget calls. The treatment must actually reduce the intended tail. Any repeated loss on an otherwise stable solved task rejects it as a free offset; then decide explicitly whether a scored-runtime tradeoff is worthwhile. One neutral result is not noninferiority. No timeout guarantee or +0.03 claim follows from the clipping table.
2. **CPU-only turn-tail census before another prompt experiment.** Across all eligible archived c32/lean episodes, measure physical LLM calls used by solved trajectories, recovery calls before a valid edit, and calls after the first BudgetExceeded. Evaluate proposed `max_turns` cutoffs on this census without changing any candidate. In this one lean swing15, solved rows reach 35 LLM calls and the overall maximum is 36, so an arbitrary 32/34-turn limit would threaten demonstrated solves, while 40 would clip nothing. Reject this route if no cutoff separates substantial pure refusal time from valid recovery. Only then would a config-only test be worth considering.
3. **7-minute cap only if 7.5 does not deliver enough measured headroom and its solve losses are bounded.** It has a larger deterministic tail effect than minor thinking-budget trims, but it spends quality to buy completion. Keep it a separate candidate and plan. The old R7 safety-margin model is a historical estimate from four hosted outcomes and uncertain hidden task count, not a measured current margin. A 7.5-minute cap does not deserve another smaller cut merely because the next upload slot is free.

**Park for this sprint:** 9-minute cap (both 8-minute c32 packages now timed out); more ParallelAgent work (measured slowdown and crash); another forced-edit/read-ban prompt (prior losses); a new verification layer (prior small reachable pool and inconclusive/negative action evidence); output-cap reduction (8,192 did not bind in R14); 2,048 thinking budget (prior losses); 3,072 thinking budget (R14 estimated at most ~2.5% saving, probably too small to justify a fresh confounded search before the cap comparison).

The immediate sequence is therefore **anchor -> one frozen runtime treatment -> exact repeat if earned -> recorded accept/park decision**. That is a research recommendation, not an upload or promotion decision. B00 and the qualification policy remain unchanged.
