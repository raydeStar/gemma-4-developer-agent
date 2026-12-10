# Thinking-light: two bundles built and CPU-checked (2026-10-26, Claude)

Staged for the Kaggle quota reset (Fri 30 Oct 18:00 MDT). Not launched, not uploaded. This becomes the main line if the v2 anchor (57671612) times out or the c32-7m screen parks. Decision tree: [`research/strategy-reset-20261026/THREE_MODEL_SYNTHESIS_2026-10-26.md`](../../../research/strategy-reset-20261026/THREE_MODEL_SYNTHESIS_2026-10-26.md) §4.

Why this lever: 75% of v2 decode tokens are thinking, mostly in segments under 2,048 tokens. A budget of 1,024 or less is the only large time reservoir we haven't tested.

## Candidates

| | `v2-k1024` | `v2-c32-7m-k1024` |
|---|---|---|
| Parent | `ext-budgetaware-v2` (anchor bytes `6ff73d10…`, upload 57671612) | `v2-c32-7m` (`12034feb…`) |
| Change | `configs/sampling.yaml` `thinking_budget: 4096 → 1024`. Nothing else; `SOURCE.md` gets a dated header (LF) | same |
| Archive | `eval/packages/v2-k1024-20261026/submission.zip` | `eval/packages/v2-c32-7m-k1024-20261026/submission.zip` |
| SHA-256 | `2db8ebc81aefd337b6b3a122e381190182bccdb10a4a2ced5c5b6e32631b8ca2` (5 files) | `399140cb81684729359f3b35d69df11754b1988c379ed1c40b015fbc7e54bd7a` (5 files) |
| Limits (unchanged) | 28 calls, 8 min, 80 turns | 32 calls, 7 min, 80 turns |

`submissions/` is gitignored. The package folders are the durable record. 1024 has run before only on other bundles: B00 `dev-think1024` (5/24 on dev24, 10-08, one run) and v5l. It has never run on v2 or c32.

## CPU admission: 12/12 PASS ([`cpu-check-20261026T104539/cpu-check.json`](cpu-check-20261026T104539/cpu-check.json))

Same method as `20261026-c32-7m/cpu_check.py`: the real swegemma/ADK harness in WSL (`envs/click_2397`), subprocess sandbox, and the scripted fake model (34 echo calls, then a final message). No inference, no Docker.

| Check | v2 → v2-k1024 | c32-7m → c32-7m-k1024 |
|---|---|---|
| Only `thinking_budget` differs. Agent, eval_config and prompt are byte-identical; same file set; `SOURCE.md` = header + parent, LF only | PASS | PASS |
| Packaged archive = bundle files = `package.json` | PASS | PASS |
| Parser-safe | PASS | PASS |
| Calls executed / first refused / first `budget_warning`, both arms | PASS 28 / 29 / 18 | PASS 32 / 33 / 22 |
| Every request carries a thinking budget of 1024 (control 4096) | PASS (35/35 requests) | PASS (35/35) |
| All other request parameters identical to the control | PASS | PASS |

**The request field.** `adk_submission.resolvers.generation.apply_thinking_config_to_model` maps the bundle's `thinking_budget` to `extra_body.thinking_token_budget`, and `enable_thinking` to `extra_body.chat_template_kwargs`. LiteLLM merges `extra_body` into the top level of the request. So the raw body carries:
- `"thinking_token_budget": 1024` (control `4096`);
- `"chat_template_kwargs": {"enable_thinking": true}`;
- otherwise only `max_completion_tokens` 8192, `temperature` 0.2, `top_p` 0.95 and the model alias.

The swegemma limits allow `thinking_budget` 0–32768 (default 4096).

**Where it was recorded.** The m2 proxy forwards only its `KEEP` fields to the fake, so the fake never sees this field. The check records the raw harness request at the proxy's ingress, before cleaning; that is the body vLLM gets on the scorer. The swing kernel (`bench_main_gemma.py`) uses the official `VllmServer` registry with no such proxy, so the field reaches vLLM there. vLLM enforces it: in the think2048 run, calls of 4,000 completion tokens or more fell from 7 to 0, and the maximum fell from 4,827 to 3,294.

Episodes end `FAIL` by design: the fake never edits source.

## Sizing (offline; [`sizing.py`](sizing.py) → [`sizing.json`](sizing.json))

Method from `research/r21-reset-20261026/FRONTIER_2026-10-26.md` §C4:
- per LLM call, the thought tokens are bounded above by completion tokens minus the fitted tool-call and visible tokens;
- tokens above the budget, times each run's fitted seconds per token, give the time a budget could save.

It reproduces C4's 3072 and 2048 rows exactly.

**Upper bound on summed agent time saved:**

| Budget | v2: all episodes | v2: episodes that ended before the cap | v2: calls over budget | c32: all | c32: ended before cap | c32: calls over |
|---|---|---|---|---|---|---|
| 3072 | ≤ 2.3% | ≤ 0.7% | 1.0% | ≤ 2.1% | ≤ 0.7% | 0.8% |
| 2048 | ≤ 6.1% | ≤ 2.2% | 1.9% | ≤ 5.5% | ≤ 2.1% | 1.7% |
| **1024** | **≤ 14.3%** | **≤ 6.3%** | 5.3% | **≤ 13.3%** | **≤ 5.5%** | 4.2% |
| 512 | ≤ 25.3% | ≤ 12.8% | 12.5% | ≤ 22.5% | ≤ 10.5% | 9.6% |

Data: v2 has 475 episodes and 12,429 calls; c32 has 70 episodes and 2,014 calls.

**Why these are ceilings:**
- **Spill.** Thinking cut short at the budget can spill into visible text. vLLM ends the thought, and the model may keep reasoning in content or take extra calls. Each spilled token is still decoded.
- **Capped episodes.** Half to two-thirds of each bound (49–68%; 56% for v2 at 1024) sits on time-capped episodes. There, the saved tokens are re-spent on more calls, not banked, unless the episode stops hitting the cap.
- **Calibration, one point.** At 2048 the bounds were 6.1% (all) and 2.2% (ended before cap). The one think2048 run (20 tasks) measured −4.9%, with time caps 8 → 4. The same-run v2 repeat moved −0.8%.

512 is not built. It truncates one call in eight. Build it only if 1024 advances with time to spare.

## The screen (staged, not launched)

- **Arms.** Pick one option at launch from the anchor and c32-7m results. I have not picked. Don't switch after seeing results.

  | Option | When | Control | Candidate |
  |---|---|---|---|
  | **A** | The c32 line parks (anchor finished) | `ext-budgetaware-v2` (bench control bytes) | `v2-k1024` (`2db8ebc8…`) |
  | **B** | The v2 anchor times out | `v2-c32-7m` (`12034feb…`) | `v2-c32-7m-k1024` (`399140cb…`) |

  For B, the wall target is ≈ ≤ 0.92 of v2 bench time (synthesis §4). The pair only measures time vs c32-7m. Chain it with the c32-7m screen's c32-7m/v2 ratio, which comes from a different run and is weaker evidence. The synthesis also names budget-fit as the safe bundle in that branch.
- **Panel, 20 tasks**, the same as the c32-7m screen. It is the `bench_config.json` queue of `20261026-c32-7m/swing20-c32-7m-vs-v2-kaggle`; I rechecked it on 2026-10-26: no task is in `excluded_task_ids`, `confirmation` or `singleton_sentinel`.
  - swing15 (`eval/dev-loop/20261024-c32/swing16.json` minus `marshmallow_1524`): marshmallow_1702, marshmallow_1810, pvlib_1154, pvlib_1165, pvlib_1193, pvlib_1349, pvlib_1606, pvlib_1707, pydicom_800, pydicom_965, pydicom_1000, pydicom_1050, sqlfluff_2998, sqlfluff_4151, sqlfluff_4834;
  - the five v2-stable tasks: pvlib_1224, pvlib_1589, sqlfluff_2419, sqlfluff_2573, sqlfluff_4753.
- **Runtime.** Kaggle 4×L4 with the reviewed swing kernel (`20261026-c32-7m/kaggle-l4/kernel`), `time_scale` 0.75, 2 arms concurrent, as in the c32-7m screen. Log the delivered scale.
- **Left for launch day** (it depends on the option): a new dataset and kernel slug carrying the chosen pair's files, the queue's `bundles` set, and the kernel's CPU check rerun. Nothing was published or pushed today.
- **Cost.** About 2 quota-hours per 4×L4 session-hour. The c32 54-task bench took a 340-min session (≈ 11 quota-hours); the swing16 r4 took ≈ 3.5 quota-hours. Expect about 2.2 session-hours, **≈ 4.5 quota-hours**, of the 30 weekly after the reset. The k1024 arm should shorten it slightly. $0.
- **Rule, fixed before any result.** Complete, evaluable panel only; otherwise inconclusive. "Control" is the option's control arm. Time is summed agent time on the same run.

  | Result | Reading |
  |---|---|
  | Net solves vs control ≥ 0 **and** no paired loss on the 5 v2-stable tasks **and** time ≤ control − 5% (B also: chained time ≤ 0.92 × v2) | **Advance:** the candidate takes the next daily upload slot |
  | Net solves vs control ≤ −2, **or** a loss on a v2-stable task, **or** time > control − 2% | **Park** thinking-light at 1024 |
  | Anything else (net −1, or time between −5% and −2%) | **Inconclusive:** one exact repeat only |

  Two differences from the c32-7m rule:
  - **Time bar −5%, not −3%.** The lever exists to buy time. A cut smaller than think2048's measured −4.9% isn't worth the truncation risk.
  - **Net −1 is inconclusive, not park.** The same-run v2 repeat on a 20-task panel differed by 3 solves (9 vs 6).

  The owner can tighten either before launch, never after.
- **Also report:**
  - completion tokens per task, and calls whose thought-token bound (sizing method) exceeds 1,024;
  - visible-text characters per call vs control: the spill check, read from character counts only, never thought text;
  - calls per task, time-capped counts and post-budget calls;
  - the late-edit tasks' outcomes, and the sensitivity view without flagged rows.

  One 20-task run catches a large loss or a failed time saving. It cannot prove a small gain.

## Owner decision (2026-10-26, before the c32-7m screen result and before the v2 anchor result)

Recorded while kernel `raydestar/gemma-c32-7m-swing20-l4` was still RUNNING and anchor 57671612 was PENDING. Where this section differs from the rules above, it supersedes them.

1. **The arm is picked mechanically from the two pending results**, with no fresh judgement on launch day (`research/strategy-reset-20261026/THREE_MODEL_SYNTHESIS_2026-10-26.md` §4, §7):

   | c32-7m screen | v2 anchor | Friday's quota |
   |---|---|---|
   | ADVANCE | finishes | No thinking-light: two full54 c32-7m vs v2 confirmation runs |
   | PARK or INCONCLUSIVE | finishes | **Option A**: v2 vs v2-k1024 |
   | ADVANCE | times out | **Option B**: c32-7m vs c32-7m-k1024 |
   | PARK or INCONCLUSIVE | times out | **Option A**, with budget-fit as the bundle to keep uploading |

2. **Option B's wall target** replaces "chained time ≤ 0.92 × v2" (withdrawn with the agent-only cliff bracket): **c32-7m-k1024 total duration ≤ 0.95 × v2 total duration**. It is chained as (c32-7m / v2 from the 26 Oct screen) × (c32-7m-k1024 / c32-7m from Friday's screen), with total duration from the summaries. Report the two factors separately and note that they come from different runs.
3. **Thinking budget stays at 1024.** No 512 or 2048 variant.
4. Everything else in the rule above is unchanged: net solves vs control ≥ 0, no paired loss on the 5 v2-stable tasks, time ≤ control − 5% to advance; park and inconclusive as written.

## Owner decision 2 (2026-10-26): option A in every branch

Recorded while kernel `raydestar/gemma-c32-7m-swing20-l4` was still RUNNING and anchor 57671612 was still PENDING. This adds a run; it does not change any rule. Item 1 of the decision above becomes:

| c32-7m screen | v2 anchor | Friday's quota (30 quota-h after the reset) |
|---|---|---|
| ADVANCE | finishes | **Option A** + two full54 c32-7m vs v2 confirmation runs (≈ 4.5 + 20–22 ≈ 26 quota-h) |
| PARK or INCONCLUSIVE | finishes | **Option A** (≈ 4.5 quota-h) |
| ADVANCE | times out | **Option A + option B** (≈ 9 quota-h) |
| PARK or INCONCLUSIVE | times out | **Option A**, with budget-fit as the bundle to keep uploading (≈ 4.5 quota-h) |

- **Order:** option A runs first, then whatever else its branch adds. Each run keeps its own rule, written above and unchanged.
- **Option A answers one question:** is thinking 1024 free on the reference bundle? Its verdict stands on its own and doesn't depend on the other runs.
- **Quota check:** if the live quota before launch can't cover the whole branch, run A first and stop. Don't shrink a panel to make it fit.

## Owner decision, 27 Oct: option B dropped (after option A, before any B result)

Option A (v2-k1024 vs v2) gave **PARK**: net −1, a stable-task loss, and agent time −0.75%. Completion tokens were unchanged; the agent spread them over 7% more steps. Option B relies on the same time saving, so the owner dropped it from Friday's timeout branch and kept the quota for the next graded candidate. Details: [`eval/dev-loop/20261030-friday/README.md`](../20261030-friday/README.md).
