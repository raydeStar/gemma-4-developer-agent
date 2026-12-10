# R21: Monday reset, research and sprint plan (2026-10-26, Claude)

Anthropic review for the owner's three-model comparison (Claude Opus 5.5, Claude Code desktop session). Written as I went. The OpenAI/Codex review and the Google (Antigravity) review from this morning are in [`../strategy-reset-20261026/`](../strategy-reset-20261026/CONSENSUS.md). I read OpenAI's after drafting sections 1–3 and Google's while drafting section 6, and compare against both in section 8.

CPU-only reading, trace metadata and web research. No inference, GPU, Docker, training, candidate edit or upload was launched. I did not open hidden tests, gold or reference patches, `fastapi_14482`, or holdout content.

Sections:
1. Where we stand
2. What the weekend established
3. What a submission can actually change (action-space audit)
4. Trace evidence: the budget frontier (CPU)
5. External research (forum, leaderboard, literature)
6. Levers, graded together
7. Recommendation and sprint plan
8. Agreement and disagreement with the OpenAI and Google reviews
9. Questions for the other advisers, and facts their brief lacks
10. **Amendment after the independent trace check** (supersedes parts of 6–8; read it before acting)

---

## 1. Where we stand

| Item | Value | Source |
|---|---|---|
| Public top | 0.24 = 14/58 (four teams with 7–19 entries each); nobody above. 44 teams at 0.22, 198 at 0.20, 3,840 teams in all | `EXTERNAL_2026-10-26.md` §1 |
| Reference | `ext-budgetaware-v2` ("v2"), public 0.22 on its author's account, **his best of 23 entries**. Other teams' single draws of the exact v2 artifact: 0.15, ≤0.13, ≤0.13 | `EXTERNAL_2026-10-26.md` §2.3 |
| One 0.24 bundle, now public | Idris v24: v2's limits (28 calls / 8 min / thinking 4096), temperature 1.0 + top_k 64, a shorter "edit by call 12, submit when <90 s left" prompt. Same author's v17 scored 0.17, then 0.13 on resubmission | `EXTERNAL_2026-10-26.md` §2.3 |
| **Our best completed hosted run** | **0.15** (budget-fit); its byte-identical repeat scored 0.12 | live `kaggle competitions submissions` (read today) |
| v2 on our account | **Never uploaded.** Budget-fit (0.15, 0.12) is our only completed bundle in the same class (§2.5) | same |
| Development base | `v2-c32` (v2 with `max_tool_calls: 32`): 20W / 9L / 149T over 178 paired observations on 54 repeated tasks; nets −3 / +8 / +3 / +3 | `eval/dev-loop/20261024-c32/`, `../strategy-reset-20261026/WEEKEND_EVIDENCE_AUDIT.md` |
| Hosted c32 (57605562) | **Timed out** ("exceeded the allowed runtime") | live receipt |
| Hosted c32-lean (57639992) | **Timed out**, although it measured −2.1% task time vs v2 on one 15-task L4 run (+1.0% after the flagged-pair sensitivity) | live receipt; `eval/dev-loop/20261025-c32lean/README.md` |
| Hosted record on our account | Finished: B00 runs, budget-fit ×2. Timed out: bf-verifyskill4, v5c (36/8), v5l (28/8), c32, c32-lean | live receipt |
| Kaggle GPU quota | 10.89 / 30 h left this week (resets Sat 31 Oct 00:00 UTC) | Codex receipt 09:12 MDT |
| Other compute | Colab ≈ 187 CU on 10-22 (not refreshed); Vertex ≈ $11.79 of the $175 cap (not refreshed); local RTX 4090 | STATUS.md, DAY_PLAN_2026-10-25 |
| Days left | 37 (deadline 2 Dec 23:59 UTC; one upload a day, one pending at a time) | COMPETITION_RECON.md, r7 |

## 2. What the weekend established

1. **The 32-call gain is real enough to chase and not yet shippable.** It is the only change in our ledger with a positive paired record against v2. Both packaged forms exceeded the 12 h wall.
2. **Our bench does not predict the hosted wall at the 1–3% level.** c32-lean measured faster than v2 on bench and still timed out, while v2 finishes on its author's account. Per-run bench time differences swing ±5% (c32: +3.0, −2.7, +6.0, −6.4%), so a single run cannot certify a 3% offset.
3. **The hosted wall is stochastic, not a fixed line.** This was already in our R7 notes and now matters most:
   - The same 50-call / 15-min bundle **completed once and exceeded the runtime twice** on different days (thread 748618).
   - Another contestant reported that 8 min + 28 calls timed out. That is v2's budget shape.
   - Displayed scoring runs take 8.9–11.9 h (thread 752017).
   - New this week: a contestant measured vLLM start-up on their own 4×L4 kernels at 454–743 s one day and 514–1,677 s the next (thread 747519). If start-up counts toward the 12 h (staff haven't said), that alone swings the wall by ~3%.
   - Staff admitted a scorer-side failure on 10-21/22 and promised reruns (thread 751339). Our c32 uploads came after that window and carry the runtime error text, so they are probably genuine timeouts.
   - Implication: each bundle has a **probability of finishing**, and v2 itself may sit well below 100%. Our two c32 timeouts are two draws, not a measurement of the overrun.
4. **A timeout costs a slot, not the final score.** Public and private tasks run in the same evaluation, final picks are chosen from completed runs, and the private score is the better of two picks. Wall risk is paid in days.
5. **The leaderboard top is best-of-many luck on v2-class bundles, and our 0.15 is in that class.** (External scan, `EXTERNAL_2026-10-26.md` §2.3.)
   - Single hosted draws of the exact v2 artifact by other teams: 0.15, ≤0.13, ≤0.13. The 0.22 is Igor's best of 23. The four 0.24 teams have 7–19 entries each, and the one that published its bundle is v2-class with different sampling.
   - So v2's true single-draw hosted mean is roughly **0.13–0.16** (8–9 of 58), not 0.22. Our budget-fit draws (0.15, 0.12) sit in the same band.
   - With a single-draw SD of about 2 tasks (our ten v2 bench runs: 11, 14, 14, 12, 8, 12, 10, 13, 10, 10 of 54), reaching 14/58 from a mean of ~9 is a 1–2% event per completed run. It happens to teams with 17–23 entries.
   - **Each final pick's private score is a fresh draw from its bundle's true mean.** Public selection buys almost nothing there, because the two halves' per-task noise is independent. The private board will be compressed around the true means. A **true +2 tasks per run** (≈ +0.03) over v2-class would likely place at or near the top.
   - **Restated target:** "+0.03 over 0.22" should mean +0.03 in true mean over v2-class, i.e. about +2 tasks per hidden run. Matching a public 0.24 is a by-product of many completed uploads of a better bundle, not a separate goal we can engineer.
6. **Our bench is easier than hosted by about 0.06.** v2 averages ≈ 0.21 on our 4-repo full54 at "scorer pressure" against ≈ 0.14–0.16 hosted. The hidden tasks come from repos outside the training set and may be harder; our time emulation may also be too generous. Relative effects measured on the bench (c32's +2.75/54 included) may shrink on hosted. This is the biggest standing caveat on everything below.

## 3. What a submission can actually change (action-space audit)

Read from the pinned scorer sources (`official/src/adk_submission/adk_submission/schema.py`, `limits.py`, `registry.py`; `official/src/swegemma/swegemma/config.py`; `official/competition/HARNESS_README.md` §7).

| Surface | Settable? | Tested on v2 lineage | Note |
|---|---|---|---|
| `max_tool_calls` | yes | **28 → 32: +11 over 4 paired runs; hosted timeouts** | Also moves the ≤10-calls-left warning from call 18 to 22 (`swegemma/tools/base.py`) |
| `max_time_minutes` | yes | 6 min (fast6, with thinking 2048): 7 vs 12 solves, −16% time | Deterministic wall saving; late solves at risk |
| `timeout_seconds` (per command) | yes | never changed (240 s) | Forum: command timeouts bind on 0.06–0.47% of commands (thread 747857). See §4 D |
| `max_turns` | yes | never changed (80) | Bounds model calls including refused post-budget calls |
| `concurrency`, compaction, harness output limits | **no** | — | Scorer-owned. README §7 lists only the four `evaluation:` keys |
| Callbacks (`before_model_callbacks`, …) | schema yes, **registry empty** | — | swegemma registers no callbacks; a YAML reference has nothing to resolve to |
| `thinking_budget` | yes, 0–32768 | 2048: −2 on swing20, ~4% less time. Forum 129-task sweep at generous time: 2048 → 50, 4096 → 51, 6144 → 48, **0 → 23** | **Hard per-segment cap** (vLLM forces the end-of-thought token). `0` turns thinking off: ~3× faster per task (EXTERNAL §3) |
| `include_thoughts` | yes | false: worse (forum sweep 35 vs 51) | Now only controls whether thoughts are carried between calls. Park |
| `thinking_level` | schema yes | never tried | Maps to the same switch as the budget (NONE = off); nothing new |
| `max_output_tokens` | yes | 3072 with a brevity rule: worse (v5 lineage) | 8192 did not bind in R14 |
| `temperature`, `top_p`, `top_k` | yes | tie or −3 | Park |
| `stop_sequences`, presence/frequency penalty, `seed` | yes | never tried | No mechanism argument for a wall or quality gain. `seed` could decorrelate repeat uploads, but noise already does that |
| Tools subset, skills, prompt | yes | many variants, all flat or worse | Park as score levers |
| Sub-agents: Sequential / Parallel / Loop / agent_tool | yes | two-phase (much worse), ParallelAgent (1.15× decode, compaction crash), analyzer agent_tool (flat, slower) | Park |
| LoRA adapter | yes | two RFT attempts, −5 each (scorer forces LoRA flags, ~20% decode tax) | Park |

**Conclusion of the audit:** most untested surfaces are small (`timeout_seconds`, `max_turns`, stop/penalty/seed). The one large unexplored region is the **thinking budget between 0 and 2048**. Quality is flat from 2048 to 6144 and halves at 0 (forum, generous time). Nobody has measured the middle, or thinking-light paired with more calls, under an 8-minute wall. The game left is **budget shape**: how calls, minutes and thinking tokens are split inside a wall we cannot widen.

## 4. Trace evidence: the budget frontier (CPU)

### 4a. From the other two reviews' trace audits (L4 runs; I checked the logic, not every number)

Sources: `../strategy-reset-20261026/google-trace-forensics-20261026.json` (170 L4 step traces) and `cap-support-20261026T152626Z.json` (OpenAI).

- **Where c32's time went (c32_r3, full54 L4):** +6.0% total duration vs v2. Executed calls 29–32 take 14.7% of c32's agent time, replacing v2's 4.4% refused post-28 tail. Cap timeouts rise from 17 to 25 of 54.
- **Why lean didn't help:** after the change, the post-budget tail lean targeted was only 0.4–2.2% of time, and lean made the same 6 post-budget calls as v2.
- **Schema-error loops:** 116 uncounted `edit_file`-missing-argument turns in c32_r3 (4.0% of agent time), up to 56 in a row on one task.
- **Cap clipping on c32:**

  | Cap | Time clipped (c32_r3 / c32_r4) | Clean solves whose final source edit falls after the cut |
  |---|---|---|
  | 7.5 min | 2.7% / 3.1% | 0 of 12 / 0 of 8 |
  | 7.0 min | 6.8% / 7.1% | 0–1 of 12 / 2 of 8 (one by 0.6 s) |
  | 6.5 min | 11.3% | 1–2 of 12 |

- **Mechanism:** solved runs spend their last 44–150 s verifying after the final edit, and a time-out grades the working-tree diff. That is why the cap is cheap at 7.0 and starts costing solves below it.
- **Caveat:** the budget text shown to the agent at the start changes with the cap. Clipping is not a counterfactual run; the screen in §7 is.

### 4b. Independent check (this session's trace agent; detail in [`FRONTIER_2026-10-26.md`](FRONTIER_2026-10-26.md))

Traces exist only for the two L4 runs (r3 + r4: 70 task pairs, c32 21 vs v2 15 solves). The Vertex runs are summary-only and were used as an approximation (B4 there). This check landed after sections 6–9 were written. **What it changes is recorded in §10**; sections 6–9 are kept as first written.

**Cliff calibration, from our own hosted record** (bench time in units of v2):

| Bundle | Bench time vs v2 | Hosted |
|---|---|---|
| budget-fit | 0.925 [0.862, 0.993], one L4 run | finished ×2 |
| v5l | ≈ 0.96 (budget-fit × 1.036) | timed out |
| c32-lean | ≈ 0.98–1.01 | timed out |
| c32 | ≈ 1.00–1.03 | timed out |
| v2 | 1.00 | **never tried on our account** |

- On these numbers alone the cliff lies at **0.925–0.96 of v2**, and the agent puts v2's chance of finishing on our account at **15–35%**.
- Against that: dozens of teams hold completed v2-class scores (44 at 0.22, single draws at 0.13–0.15). The chain rests on one budget-fit-vs-v2 run with a wide interval. **The anchor upload settles it.**

**Frontier by truncation, pooled r3 + r4** (Δ solves vs v2 at 28 calls / 8 min; time vs the same):

| Config | Time vs v2 [95% CI] | Rule A (conservative) | Rule C (tree frozen) |
|---|---|---|---|
| c32 as run (32, 8) | +3.0% [−2.5, +8.9] | +6 | +6 |
| c32 (32, 7.5) | +0.1% [−5.1, +5.5] | −1 | +3 |
| **c32 (32, 7.0)** | **−4.0% [−8.8, +1.0]** | **−4** | **−1** |
| c32 (28, 7.75) | −5.2% [−10.2, +0.1] | −2 | +1 |
| v2 (28, 7.0) | −6.0% [−7.3, −4.5] | −3 | −3 |

- **Under rule A no config beats v2 while ≥ 3% faster.** Under rule C a few reach +1 at 3–5% faster, each a coin flip (P(Δ > 0) ≈ 0.55).
- **This check's rule C and Google's chronology disagree at 7.0** by about 3–6 solves. Rule C counts any unclassified command after the last edit as possibly tree-changing; Google counted only source-mutating calls. Truncation cannot settle it, because the model is told its time and call allowances in the task prompt (`agent_runner.py` 339–350) and would adapt.
- **`max_turns`:** on v2, M = 40 saves 0.2% of time and loses 3–4 solves; M = 32 saves 1.0% and loses 8–10. On c32 only M ≥ 34 is neutral, and it saves ≈ 0.
- **None of 548 time-capped rows ever resolved.**

**Where time and tokens go:**
- **75% of decode tokens are thought**, 24% tool-call arguments, under 1% visible text. Only 0.66% of calls reach the 4096 cap, so thinking 2048 saves ≤ 6.1% (measured −4.9%) and 3072 ≤ 2.3%. The thought time sits in many medium segments that only a budget ≤ 1024, or thinking off, would reach.
- **Compaction is 8–13%** of agent time.
- **The post-budget tail is 6–13%** of v2's agent time (median 9%), spent with the tree already frozen. Neither `max_turns` nor lean's prompt line reaches it.
- **Tool execution is 1.1%.** 1 of 12,123 v2 calls ran ≥ 60 s; none hit 240 s. `timeout_seconds` is insurance, not a lever.

## 5. External research (summary; detail in [`EXTERNAL_2026-10-26.md`](EXTERNAL_2026-10-26.md))

| Finding | Strength | What it changes |
|---|---|---|
| Top of the public board is v2-class bundles plus selection over 7–23 entries; v2's single-draw hosted mean ≈ 0.13–0.16 | moderate (3 independent single-draw reports, ledgers) | Target restated as a true-mean gain (§2.5). Our 0.15 is in class. |
| One 0.24 bundle (Idris v24) is public: v2 limits, T 1.0 / top_k 64, short discipline prompt | strong for the facts, thin for causation | No hidden mechanism at the top. We already measured T 1.0 / top_k 64 on v2 (tie or −3). |
| Hosted runtime varies: staff-admitted failure 10-21/22; vLLM start-up 454–1,677 s; byte-identical zips finish, error or time out on different days | strong (staff) / moderate (contestants) | Finishing is probabilistic. Margin buys probability, not certainty. |
| `thinking_budget` is a hard per-segment cap; 0 = off, ~3× faster per task, halves solves at generous time | strong (pinned code) / moderate (one 129-task sweep) | Opens the thinking-light × more-calls region as the one large budget-shape lever left. |
| Forum: 60/234 `edit_file` calls rejected for dropped arguments in one team's 104 runs (backtick-terminated strings) | moderate | A real time sink. Our c32 traces: missing `old_string` ≈ 4.1% of time. Prompt-only fixes have unproven activation. |
| Literature: at matched compute, acting beats extra per-step thinking (Shen et al. 2025); overthinking correlates with lower SWE resolve (Cuadron et al. 2025); early stopping pays only with a trained monitor (StopLoss 2026) | moderate, none on this exact trade | Supports spending wall on calls rather than thought tokens. Rules out prompt-based "give up early". |
| Nothing found on: hidden-set size beyond ~120 tasks, which phases count toward 12 h, what the other three 0.24 teams did | — | — |

## 6. Levers, graded together

_Amended in §10: lever 1 → B (contested), lever 2 → D (withdrawn), lever 5 → B−._

Grade = evidence × size × hosted transfer × cost to a decision. Time figures are relative to the same-run v2 arm on Kaggle L4 full54 (c32_r3), where c32 cost **+6.0%** total duration.

| # | Lever | What it buys | Evidence | Expected effect | Grade |
|---|---|---|---|---|---|
| 1 | **Cap 8 → 7.0 min on c32** | Pays for c32's extra calls | Patch chronology (Google + OpenAI traces, confirmed in §4): 11–12 of 12 clean c32 solves made their final source edit before the 7.0 cut; the harness grades the working-tree diff at timeout. Clips 6.5–7.1% of time | c32 at ≈ −0.8% vs v2, solves ≈ preserved by simulation. Caveat: the agent is told the smaller budget at the start, so behaviour may shift | **A−** |
| 2 | **`max_turns` 80 → ~40** | Stops runaway schema-error loops: `edit_file` calls missing `old_string` are rejected before the budget counter, so they cost turns and time but not calls | c32_r3: 116 such turns, 4.0% of agent time; solved runs use ≤ 37 turns except one that looped after its edit was already in place | Up to −2 to −4% time; deterministic | **B+**. Verified today: the turn limit and the time cap share one exit path, and both grade the unsubmitted working-tree diff (`swegemma/harness/agent_runner.py:741–776`). The limit is also printed into the agent's budget text (line 79–80) |
| 3 | Cap 7.5 min on c32 | Same as 1, smaller | Clips only 2.7–3.1% | Leaves c32 ≈ +3% above v2 | C: insufficient on its own |
| 4 | Thinking 4096 → 2048 on c32 | Speeds time-bound runs | ~4% time (R14); quality flat 2048–6144 at generous time (forum); −2 on our swing20 (noise) | Extra margin of a few % | B−: second lever, after 1–2 |
| 5 | Thinking-light × more calls (budget 512–1024, 36–40 calls) | The one large unexplored region | "Acting beats thinking at matched compute" (Shen 2025); budget 0 halves solves at generous time | Unknown sign; possibly large | C+: one exploratory arm when quota renews |
| 6 | Byte-exact v2 upload | Same-account calibration; a v2-class draw | Never done on our account | Expect ≈ 0.13–0.16 if it finishes (§2.5) | **A (adopt)** |
| 7 | Bank ≥ 2 completed runs of the best bundle | Private best-of-two | E[max of 2] ≈ μ + 0.56σ ≈ +1.1 tasks | Pure arithmetic | **A (policy)** |
| 8 | c30 (fewer extra calls) | Half the time cost | 7 of 26 solved L4 c32 runs made their final edit on calls 29–32 | Gives up part of the gain | D |
| 9 | lean prompt lines | — | No visible activation (6 vs 6 post-budget calls) | — | D: park |
| 10 | T 1.0 / top_k 64 (the published 0.24 bundle's change) | — | Tie or −3 on our v2 bench; v24's 0.24 is one draw from a 17-entry ledger | — | D |
| 11 | ParallelAgent, verification, LoRA, locator, 9-min cap, prompt rules | — | Measured and closed | — | Park |

## 7. Recommendation and sprint plan

### 7a. A correction to our own 10-24 pick policy

On 10-24 I recommended "pick 1 safe, pick 2 upside". That framing is wrong in one respect. Picks are chosen **after** runs complete, and a completed run's private score is already fixed. A timed-out run cannot be selected, so there is no completion risk at selection time. What matters is:

- **Having completed runs at all.** Today we have none above 0.15.
- **Which bundle has the highest true mean.** Two completed draws of the best bundle give E[max] ≈ μ + 0.56σ, about +1.1 tasks on ~62 private tasks. Mixing in a weaker bundle gives less, unless we are genuinely unsure which bundle is better. Then diversifying hedges.

So wall risk is paid **in upload slots, not in final score**. A candidate with a 40% chance of finishing is affordable if it has the best mean and enough slots remain to bank two completions. That changes how hard we should squeeze the wall: enough to make completion likely, not certain.

### 7b. Slot arithmetic

- One upload pending at a time; recent results returned in under 24 h (c32 submitted 10-24 19:59 UTC, finished before lean was submitted 10-25 18:45 UTC).
- That gives roughly **25–30 usable slots** before the 20 Nov idea freeze and the 30 Nov selection. Slots are use-it-or-lose-it.
- Hosted runs cost no GPU quota. Bench runs cost quota and give solve evidence. Run the two in parallel rather than in sequence.

### 7c. The recommendation

_Items 2–5 and the pivot rules below are superseded by the table in §10: no c32 upload before the anchor result; `-t40` dropped; a thinking-light screen if the anchor times out._

**One bet: make c32's measured gain fit the wall with deterministic limits, and bank completed draws of it.**

1. **Today's slot: byte-exact v2** (`research/external/20261017/flexonafft_gemma-4-budget-aware-coding-agent-v2/output/submission.zip`, SHA-256 `6ff73d10…6887`, verified today; 4 files). All three reviews agree. It tells us whether 28/8 finishes on our account and adds a v2-class draw.
2. **Candidate `c32-7m`:** frozen v2-c32 with `max_time_minutes: 7.0`. A second variant, `c32-7m-t40`, adds `max_turns: 40`; its grading path is confirmed in pinned code (§6, lever 2).
3. **Screen against v2, not against c32** (D2 in §8). Time and solves relative to v2 decide both the wall and the score.
4. **Upload `c32-7m` as soon as the v2 result returns**, without waiting for the screen (D3). The finish bit is only observable hosted, and slots expire daily.
5. **Thinking cuts come second.** If `c32-7m` times out while v2 finishes, add thinking 2048 rather than cutting the cap further. The thinking-light × more-calls arm waits for the quota reset.

### 7d. Sprints

| Sprint | Dates | Goal | Work | Compute | Exit |
|---|---|---|---|---|---|
| **0: decide** | Mon 26 Oct | Owner picks the path | Reconcile three reviews; v2 upload (owner OK); build `c32-7m` (+ `-t40`) with CPU admission checks | 0 GPU, 1 slot | Candidate archives hashed |
| **1: fit** | Tue 27 – Fri 30 Oct (quota resets Fri 18:00 MDT) | First evidence that c32 fits | Kaggle L4 paired screen `c32-7m` vs v2 on swing15 + the 5 late-edit tasks (~20 tasks, scale 0.75). Hosted: `c32-7m` as soon as the v2 result is back | ≤ 4.5 quota-h (of 10.89); 1–3 slots | Pre-set rule: net solves ≥ 0 vs v2, no loss on the 5 late-edit tasks, total duration ≤ v2 −3%. Fail → park c32 |
| **2: confirm and bank** | Sat 31 Oct – Sun 8 Nov | ≥ 2 completed `c32-7m` runs; a full54 read | 2 paired full54 L4 runs vs v2 on fresh quota; repeat `c32-7m` uploads until two complete; one exploratory thinking arm if quota allows | ~20 quota-h, ~7 slots | Pooled full54 net ≥ +3 over 2 runs, or park |
| **3: one more step, or stop** | 9 – 20 Nov | Spend any measured margin | Only if `c32-7m` finishes reliably: one frontier step (thinking-light + calls, or calls 34–36 at 7 min). Colab renews ~10 Nov | ~150 CU, ~10 slots | Idea freeze 20 Nov |
| **4: lock** | 21 Nov – 2 Dec | Two completed picks of the best bundle | Reliability uploads; select by 30 Nov | slots only | Both picks completed and selected |

**Pivot rules, fixed now:**
- **v2 times out on our account:** 28/8 is not safe for us. Before any more c32 uploads, add the `max_turns` guard and thinking 2048 to `c32-7m`, and bank a v2-class completion (v2 at 7.0 min) as a fallback.
- **`c32-7m` loses solves to v2 on the screen, or saves < 3% time:** park the call lever. Spend the rest on banking completed v2-class draws plus the thinking exploration.
- **`c32-7m` times out twice while v2 finishes:** add thinking 2048; do not walk the cap below 7.0.
- **Never:** reopen the parked list in §6 without new evidence; tune against a single hosted score.

## 8. Agreement and disagreement with the OpenAI and Google reviews

OpenAI/Codex review: [`../strategy-reset-20261026/ASSESSMENT_AND_SPRINTS.md`](../strategy-reset-20261026/ASSESSMENT_AND_SPRINTS.md) and [`RUNTIME_OPTIONS.md`](../strategy-reset-20261026/RUNTIME_OPTIONS.md). Google/Antigravity review: [`GOOGLE_ASSESSMENT_2026-10-26.md`](../strategy-reset-20261026/GOOGLE_ASSESSMENT_2026-10-26.md).

**Three-way position on the open choice (7.0 vs 7.5 min):** I side with Google on **7.0**. On c32_r3, 7.5 clips 2.7% against c32's +6.0%, leaving c32 slower than v2 on a wall that v2 itself may only just clear. 7.0 clips 6.5%, and its solve cost is ≈ 0 by patch chronology. I also support Google's `max_turns` guard, now verified in code (§6 lever 2), as a separate variant rather than stacked silently.

**One factual correction to the Google review:** it expects the v2 anchor to score "~0.21–0.22". Other teams' single draws of the exact v2 artifact scored 0.15, ≤0.13 and ≤0.13 (§2.5), so expect ≈ 0.13–0.16. A score in that band is calibration, not a failure.

**Agree:**
1. Wall feasibility is now the gate; c32 stays the development lead.
2. Park: ParallelAgent, verification/reviewer layers, a 9-minute cap, LoRA, forced-edit prompts, more prompt offsets like lean.
3. If a cap cut is tested, put it on **c32**, not lean (lean's lines never showed activation).
4. The bench z-statistic is a development stopping rule, not confirmation. Keep flagged rows and denominators visible.
5. A byte-exact v2 upload on our account is worth a slot.

**Disagree, with the evidence that would settle it:**

| # | OpenAI position | My position | Settled by |
|---|---|---|---|
| D1 | Park thinking-budget cuts (2048 lost 7 vs 9 on swing20; 3072 saves ≤2.5%) | My first draft argued thinking was the better currency than the cap. **Google's patch chronology changed my mind:** solved runs finish editing 44–150 s before they end, and a cut grades the diff, so the cap mostly removes unsolved time. **Cap first.** I still keep thinking 2048 as the second lever if `c32-7m` times out, and the 512–1024 region as the one large unexplored lever (§3), rather than parking both. | `c32-7m` hosted finish bit; one thinking arm after the quota reset |
| D2 | Sequence: anchor → CPU audit → cap-only screen vs its parent → exact repeat → separate efficacy test vs v2 | Compare the **shippable candidate against v2 directly**. Time and solves relative to v2 are the two quantities that decide both the wall and the score, and one screen measures both. Five sequential stages don't fit 37 days. | Owner's call on pace |
| D3 | Hosted upload only after the screen passes | Run bench screens and hosted uploads **in parallel**. A timeout costs a slot, not score; slots expire daily; the finish bit is only observable hosted. | Owner's call on slot use |
| D4 | Target framed as 0.24/0.25 public | v2's true hosted mean is ≈ 0.13–0.16 (§2.5). Target = **+2 tasks true mean** over v2-class; a public 0.24 follows from completed draws of a better bundle | New external evidence; the OpenAI brief predates it |

## 9. Questions for the other advisers, and facts their brief lacks

**Facts not in the shared neutral brief** (`../strategy-reset-20261026/ADVISOR_BRIEF.md`). Each carries a source so it can be checked:
1. **Single hosted draws of the exact v2 artifact score 0.13–0.15** for other teams; v2's 0.22 is its author's best of 23 entries; the four 0.24 teams have 7–19 entries; one 0.24 bundle is public and v2-class (T 1.0, top_k 64, short prompt). `EXTERNAL_2026-10-26.md` §2.3.
2. **The hosted wall is stochastic.** Byte-identical bundles finish on one day and time out on another (748618, 752490); vLLM start-up measured at 454–1,677 s (747519); staff admitted a scorer failure 10-21/22 (751339).
3. **A timeout costs an upload slot, not the final score.** Picks are made among completed runs; each completed run's private score is fixed at completion.
4. **`thinking_budget` is a hard per-segment cap; 0 disables thinking**, ~3× faster per task; at generous time solves go 48 → 23 at 0 but stay flat across 2048–6144. Pinned `adk_submission/resolvers/generation.py`, vLLM `ThinkingTokenBudgetLogitsProcessor`; forum 746250, 752671.
5. **Our bench is ~0.06 easier than hosted for v2** (≈0.21 vs ≈0.14–0.16), so relative effects may shrink hosted.

**Questions:**
1. Given facts 1 and 3, should the next weeks optimise **true mean per completed run** and treat public 0.24 as a by-product? If not, what is the alternative objective?
2. To pay for c32's ~3% extra time: a cap cut (deterministic saving, truncates late solvers) or a thinking cut (probabilistic saving, speeds the time-bound runs)? Which archived evidence would refute your choice before any GPU run?
3. Is the thinking-light × more-calls region (budget 512–1024, 36–40 calls) worth one exploratory arm, given "acting beats thinking at matched compute" (Shen et al. 2025) and the 48 → 23 collapse at budget 0?
4. With ~25 slots, should uploads run **in parallel** with bench screens (finish bits early) or only after a screen passes?
5. What would make you abandon c32 entirely and spend the remaining five weeks only on banking completed v2-class draws?

## 10. Amendment, 2026-10-26 afternoon: after the independent trace check (§4b)

Sections 6–9 are kept as first written. Where this section differs, it supersedes them.

**What changed:**

1. **The anchor may time out.** Our own hosted record puts the cliff at 0.925–0.96 of v2's bench time, and the trace agent estimates 15–35% that v2 finishes on our account. Dozens of other teams' completed v2-class scores argue for a higher chance. Either way, the v2 anchor now decides what comes next. **No c32 variant goes up until the anchor result is in.**
2. **Lever 1 (cap 7.0 on c32): A− → B, contested.**
   - Google's chronology says the cap keeps nearly all of c32's solves.
   - This check's rules put c32 at 7.0 at −1 (rule C) to −4 (rule A) vs v2, at −4.0% time, which gives back the gain.
   - Only a behavioural screen settles it. Expectation lowered to **≈ v2 on solves at −1% to −4% time**: a wall fix, not yet a score lever.
3. **Lever 2 (`max_turns`): B+ → D, withdrawn.** It saves 0.2% of v2's time at M = 40 and loses 3–4 solves. Late tree-changing calls in looping runs are exactly what it cuts. I no longer support Google's turn guard, and the `c32-7m-t40` variant is dropped.
4. **Lever 5 (thinking-light × more calls): C+ → B−.**
   - 75% of decode tokens are thought, mostly in medium segments that budgets 2048–4096 never touch.
   - It is the only reservoir big enough to buy both wall margin, if the cliff is ≈ 0.93, and extra calls.
   - Its quality cost under an 8-minute wall is unmeasured, and thinking off halves solves at generous time.
5. **Unreachable waste, recorded:** the post-budget tail (≈ 9% of v2's time, tree frozen) cannot be cut by any config knob we have.
6. **Honest expectation:** on current evidence, no config change has a demonstrated **+2 true-mean gain that fits the wall**. c32 remains the only measured gain. Whether any of it survives the cap is the open question.

**Revised next steps (replace §7c items 2–5 and the pivot rules):**

| When | Do | Then |
|---|---|---|
| Today | Upload byte-exact v2 (owner OK). Build `c32-7m` (cap 7.0 only) with CPU admission checks | — |
| This week, ≤ 4.5 quota-h | Kaggle L4 paired screen: `c32-7m` vs v2, swing15 + the 5 late-edit tasks | Behavioural answer to the 7.0 question |
| **Anchor finishes** | Upload `c32-7m` if its screen is not negative (net solves ≥ 0 vs v2, total duration ≤ v2 −3%) | Bank completions of the better of v2 / `c32-7m` |
| **Anchor times out** | Target ≤ 0.92 of v2 bench time. A cap alone can't carry c32 there without losing its gain | After the Fri 30 Oct quota reset: thinking-light screen (`c32` and v2 with `thinking_budget: 1024`) vs budget-fit. Meanwhile bank budget-fit-class completions |
| `c32-7m` screen negative | Park the call lever | Thinking-light screen becomes the main line |

**For the consensus record:** all three reviews still agree on the anchor first and on the cap question as the next test. This amendment moves me closer to OpenAI's caution (late solves at risk) on the cap, and away from Google on `max_turns`.

## 11. Second amendment, 26 Oct ~11:15 MDT: corrections accepted from the reconciliations

1. **My rule C overcounted the cap's cost.** Google's episode-level reconciliation found two false positives (`r3/pvlib_1193`, `r4/sqlfluff_2998`): failed or read-only verification commands I counted as tree-changing. Reconciled: 16 safe, 3 at risk (4 raw), 1 unknown. c32-7m projects at **+1 to +2 vs v2**, not −1 to −4. Lever 1 goes back to **B+**: supported by trajectory evidence, unproven until the screen.
2. **My cliff bracket was too narrow and too low.** Codex showed the agent-only comparison ignored budget-fit's larger non-agent overhead. In total-duration units the bracket is (0.954, 0.996], with wide intervals. **I withdraw the "15–35% that v2 finishes" estimate** and the "≤ 0.92 of v2" target in §10. Revised: if the anchor times out, aim at least ~5% below v2 in total duration.
3. Unchanged: anchor first; the screen decides the cap; `max_turns` parked, now by all three; thinking-light (1024) staged for Friday as the next lever on the park or timeout branches.
