# Friday 30 Oct runbook: three staged Kaggle 4×L4 runs (staged 2026-10-26, Claude)

Everything below is built and CPU-checked (**27/27 PASS**, [`cpu-check.json`](cpu-check.json)). Nothing is published or pushed. The Kaggle GPU quota resets **Fri 30 Oct 18:00 MDT** (00:00 UTC Sat).

## Which runs (owner decisions, recorded before the results)

From `eval/dev-loop/20261027-thinking-light/README.md` (owner decisions 1 and 2):

| c32-7m screen (26 Oct) | v2 anchor 57671612 | Run, in this order |
|---|---|---|
| **ADVANCE** (result in) | finishes | **optA**, then **confirm** ×2 (≈ 4.1 + 2 × 11 ≈ 26 quota-h) |
| ADVANCE | times out | **optA**, then **optB** (≈ 8–9 quota-h) |

The screen gave ADVANCE, so only the anchor result is still open.

## The runs

| Folder | Kaggle kernel | Arms (control, candidate) | Tasks | Cap | Expected |
|---|---|---|---|---|---|
| `optA-swing20-v2k1024-vs-v2/` | `raydestar/gemma-opta-v2k1024-swing20-l4` | v2, `v2-k1024` (`2db8ebc8…`) | 20 | 145 min | ≈ 123 min, ≈ 4.1 quota-h |
| `optB-swing20-c327mk1024-vs-c327m/` | `raydestar/gemma-optb-c327mk1024-swing20-l4` | `v2-c32-7m` (`12034feb…`), `v2-c32-7m-k1024` (`399140cb…`) | 20 | 145 min | ≈ 4 quota-h |
| `confirm-full54-c327m-vs-v2/` | `raydestar/gemma-confirm-c327m-full54-l4` | v2, `v2-c32-7m` (`12034feb…`) | 54 | 400 min | ≈ 330 min, ≈ 11 quota-h per run |

All runs use scale 0.75, 2 arms concurrent, and the reviewed c32-7m kernel code; only the first docstring line differs. The 20-task panel is the c32-7m screen's.

## Launch procedure (one run at a time)

All three runs read the same bench dataset, `raydestar/gemma-day-20261014`, and a kernel mounts whichever version is latest **when it starts**. **Never publish the next version until the previous kernel shows RUNNING.**

1. **Check live quota** (`KaggleApi().quota_view()`, as in `research/strategy-reset-20261026/refresh_hosted_metadata.py`). Don't start a run whose expected cost exceeds what's left; never shrink a panel to fit.
2. **Publish the run's dataset, with an absolute path.** The CLI breaks on relative paths.
   ```
   kaggle datasets version -p "C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\dev-loop\20261030-friday\<folder>\dataset" -m "<folder>"
   ```
   Wait for `kaggle datasets status raydestar/gemma-day-20261014` to read `ready`. Download `queue.json` and `members.json` and `cmp` them with the staged copies.
3. **Push:** `kaggle kernels push -p "<absolute path>\<folder>\kernel"`. Watch until RUNNING, then until COMPLETE.
4. **Fetch:** `kaggle kernels output <kernel id> -p <folder>/out-v1`. For the second confirm run, push the same kernel again (version 2) and fetch into `out-v2`.
5. **Read out** with the rule fixed before results:
   ```
   python -I eval/dev-loop/20261030-friday/readout_friday.py optA <folder>/out-v1/<label>/working/full54
   python -I eval/dev-loop/20261030-friday/readout_friday.py optB <run root> --c32-7m-vs-v2-duration-ratio 0.9146
   python -I eval/dev-loop/20261030-friday/readout_friday.py confirm <run1 root> <run2 root>
   ```
   0.9146 is the c32-7m / v2 total-duration ratio from the 26 Oct screen (−8.54%).

## Rules (fixed before any result)

- **optA and optB:**
  - **ADVANCE:** net ≥ 0 vs control, no paired loss on the 5 v2-stable tasks, agent time ≤ control −5%. optB also needs chained total duration ≤ 0.95 × v2.
  - **PARK:** net ≤ −2, a stable-task loss, or time > control −2%.
  - Otherwise **INCONCLUSIVE**. An incomplete panel is inconclusive.
- **confirm**, pooled over both full54 runs, c32-7m vs v2:
  - **CONFIRMED:** pooled net ≥ +3, a score lever.
  - **WALL-SAFE EQUIVALENT:** pooled net −2 to +2. Keep it as the wall-safe v2-class bundle; no score claim.
  - **PARK:** pooled net ≤ −3.
  - Report the pooled total-duration change alongside. This rule is new today, from §7d of the 26 Oct plan (which said "≥ +3 over 2 runs, or park"), with a middle reading added for net −2 to +2. **Owner approved 2026-10-26, before any confirmation run and while anchor 57671612 was pending.**

## Owner decision, 27 Oct 09:20 MDT (before any optA result)

The owner replied "Ok let's go" to the 27 Oct plan ([ANTHROPIC_PLAN_2026-10-27.md](../../../research/strategy-reset-20261027/ANTHROPIC_PLAN_2026-10-27.md)). That approves:
1. **Run optA today** on this week's expiring quota (6.78 h left at 09:15 MDT; expected ≈ 4.1 h, cap 5.05 h). Same kernel, panel and rule. Friday's fresh 30 h then holds only the anchor-dependent branch: two confirm runs (cap 26.5 h) or optB.
2. **Repair `readout_friday.py`** before any confirm readout, as Codex found:
   - pin the 54-task manifest from the confirm `queue.json`;
   - require both confirm runs complete, otherwise INCONCLUSIVE;
   - pool duration as a ratio of summed durations.
3. **Two rule additions**, made before any optA, optB or confirm result:
   - a positive label (ADVANCE / CONFIRMED) must still hold with flagged tasks removed, otherwise INCONCLUSIVE;
   - WALL-SAFE EQUIVALENT also needs pooled total duration ≤ 0.95 × v2. Otherwise the label is SOLVE-EQUIVALENT, NOT WALL-SAFE.

### Done the same morning

- **optA launched 09:22 MDT:** dataset version published (absolute path), `queue.json` and `members.json` downloaded and `cmp`-identical, kernel `raydestar/gemma-opta-v2k1024-swing20-l4` v1 pushed. Fetch into `optA-swing20-v2k1024-vs-v2/out-v1`.
- **`readout_friday.py` repaired**, with both additions. [`readout_check.py`](readout_check.py) **26/26 PASS** ([`readout-check.json`](readout-check.json)). It uses synthetic dicts and a stubbed row loader, and covers Codex's five defects, the additions and the optA/optB rule. The staged-run `cpu_check.py` still passes 27/27. The 26 Oct c32-7m readout is untouched.

## optA result (27 Oct; kernel ran 09:25–11:18 MDT): **PARK**

[`readout-optA.json`](readout-optA.json), outputs in `optA-swing20-v2k1024-vs-v2/out-v1/`.
- **Run:** 40/40 rows, 0 infrastructure rows, 0 flagged. Cost **3.80 quota-hours**; 2.98 left until the Fri 30 Oct reset.

| | v2 | v2-k1024 |
|---|---|---|
| Solved (20) | 12 | 11 |
| Time-capped | 4 | 3 |
| Summed agent time | 5,394 s | 5,353 s (**−0.75%**) |
| Summed task duration | 5,891 s | 5,711 s (−3.06%) |
| Completion tokens | 142,423 | 142,587 (+0.1%) |
| Trace steps | 513 | 550 (+7%) |
| Gaps > 60 s between trace events | 11 | 2 |

- **Net −1** (1 win: pydicom_800; 2 losses: pvlib_1606, sqlfluff_2573).
- sqlfluff_2573 is a v2-stable task, so that loss is a stable-task loss.
- **PARK fires on two conditions:** a stable-task loss, and agent time −0.75% against a −2% bound.

**Why it failed (trace timing and token counts only):**
- The cap did take effect: long single turns fell from 11 to 2, and the longest gap went from 146 s to 78 s.
- But the model spent the same completion tokens over 7% more steps. The thinking saved per turn went into more turns, so episode time hardly moved.
- The two losses are the tasks k1024 was expected to rescue from thinking stalls. v2 solved both on this run, after failing both on 26 Oct.

**Predictions, locked before launch** (net / agent time / verdict):

| | Predicted | Result |
|---|---|---|
| Codex | −1 / −6% / INCONCLUSIVE | |
| Google | 0 / −8.5% / ADVANCE | |
| Anthropic | −1 / −8% / INCONCLUSIVE | |
| **Result** | | **−1 / −0.75% / PARK** |

All three got the time wrong. Each treated per-call token savings as episode-time savings, but an agent with fixed call and time limits spends the saved time on more turns.

**Consequences:**
- The plan's c32-8m-k1024 idea fails its gate (needed net ≥ 0 and agent time ≤ −8%).
- Option B (c32-7m-k1024 vs c32-7m) depends on the same mechanism. Whether B still runs in the timeout branch is the owner's call, made before any B result.
- The confirmation branch (anchor finishes) is unaffected.

## Owner decision, 27 Oct (after optA, before any optB result): option B dropped

Owner's words: "Drop option B (c32-7m-k1024 vs c32-7m) from Friday's timeout branch: option A showed k1024 doesn't save episode time. Leave that quota for the next graded candidate."

Friday branch table, updated (optA is done):

| v2 anchor 57671612 | Friday |
|---|---|
| finishes | **confirm** ×2 (cap 26.5 quota-h) |
| times out | No staged run. The quota is held for the next graded candidate. |

`optB-swing20-c327mk1024-vs-c327m/` stays staged but unpublished, as a record. It is not to be launched without a new owner decision.

## Owner decision, 27 Oct (after the candidate grading, before any Friday result): confirm ×2 in both branches

Owner's words: "Approved: Friday runs the c32-7m vs v2 full54 confirmation x2 whichever way the anchor goes; build and CPU-check the v24 replica for any leftover quota." Grading: [`CANDIDATE_GRADES_2026-10-27.md`](../../../research/strategy-reset-20261027/CANDIDATE_GRADES_2026-10-27.md).

| v2 anchor 57671612 | Friday (fresh 30 quota-h) |
|---|---|
| finishes | **confirm** ×2 (cap 26.5 h), then **v24** if the live quota covers its 5.05 h cap |
| times out | the same |

## v24 screen, staged 27 Oct for leftover quota: `v24-swing20-v24-vs-v2/`

| | |
|---|---|
| Arms | v2 (author V10 bytes) vs `ext-idris-v24` (archive `4beb61d7bc195a19802cd24abb4a1c99d194560cef49a6aad871d5bf1f98c92a`) |
| Bundle | Idris v24, the published 0.24 bundle, byte-for-byte from the author's Kaggle dataset `muhammedidris28/gemma4-agent-runs` `agents/v24/` (Apache-2.0). Copy and hashes: `research/external/20261027/muhammedidris28_gemma4-agent-runs_v24/`. Differs from v2 in sampling (T 1.0, top_k 64), tools (no graph tools) and a 3.2 KB prompt; `eval_config.yaml` is byte-identical |
| Kernel | `raydestar/gemma-v24-swing20-l4`: the reviewed kernel, only the first docstring line changed |
| Dataset | `prepare_screen.py`, same 20 tasks and label scheme as optA. Then the same caps as optA (145 / 150 min) and a rehash of `members.json` |
| Expected | ≈ 123 min, ≈ 4.1 quota-h (cap 5.05) |
| Checks | `cpu_check.py` **36/36** (the 27 earlier ones plus 9 for v24). [`harness_check.py`](v24-swing20-v24-vs-v2/harness_check.py) **8/8** in the real harness with a fake model: both bundles execute 28 calls, refuse from 29, warn from 18, and state 8 minutes; sampling differs only by T 1.0 / top_k 64. `readout_check.py` **33/33** |

**Rule (fixed 27 Oct, before any result; owner approved: "Approved the v24 screen rule as proposed: ADVANCE at net >= +2, no stable-task loss and duration <= v2; PARK at net <= -1, a stable-task loss or duration > v2 +5%; else INCONCLUSIVE."):**
- **ADVANCE** (a full54 pair or a hosted v2-class draw is worth spending on): net ≥ +2, no stable-task loss, total duration ≤ v2's.
- **PARK:** net ≤ −1, a stable-task loss, or total duration > v2 +5%.
- Otherwise INCONCLUSIVE.
- The owner's flagged-task rule applies.
- Read out with `python -I eval/dev-loop/20261030-friday/readout_friday.py v24 <run root>`.

Launch it last, after both confirm runs show COMPLETE, and only if the live quota covers the 5.05 h cap. Same one-at-a-time publish rule as the others.

## Owner policy, 27 Oct (before any Friday result): full-power solve tests only

"Solve-side candidates get two full54 pairs or no test; 20-task screens only for time/wall checks. Plan the remaining weeks around one solve candidate per week." Plan: [`PLAN_TO_FINAL_2026-10-27.md`](../../../research/strategy-reset-20261027/PLAN_TO_FINAL_2026-10-27.md).

**Effect on the v24 screen:** it still runs last on leftover quota, but now only as a time/wall check.
- The duration part of its approved rule decides whether v24 is eligible for week 2's full-power slot (total duration ≤ v2 +5%).
- Its net solves and its ADVANCE/INCONCLUSIVE label are reported for information only.
- The confirm runs are unaffected: they are already two full54 pairs.

## Anchor result, 27 Oct (before any Friday run)

v2 anchor 57671612 finished: public 0.18, no runtime error. c32-7m was uploaded as hosted 57711443 under the owner's 26 Oct conditional approval. Friday's order is unchanged: confirm ×2 first, then the v24 time/wall check if the live quota covers its cap.

## Anthropic predictions, locked 28 Oct ~12:30 UTC (before any result of 57711443, confirm or v24)

[`predictions_anthropic.py`](predictions_anthropic.py) → [`PREDICTIONS_ANTHROPIC_2026-10-28.json`](PREDICTIONS_ANTHROPIC_2026-10-28.json), using the C1/C2 paper models. The c32-7m solve effect is taken as centred on 0 (SD ≈ 1 per full54 run): the swing20 screen gave net 0, truncating c32 at 7 min gives −4 to −1 over two runs, and c32 at 8 min gave +11 over 4 runs.

| Result | Predicted | Actual |
|---|---|---|
| Hosted 57711443 (c32-7m) | finishes the wall 75%; if scored, median 0.13, 80% 0.08–0.20, P(≥ 0.18) 19%, P(≥ 0.22) 5% | **Finished the wall; 0.15 (9/58).** Inside the 80% interval, one task above the median (P(≥ 0.15) was 47%). Resolved 22:00–22:15 UTC 28 Oct, ≈ 26.7 h after upload. |
| Confirm ×2, pooled net | 0, 80% −6 to +6; CONFIRMED 29%, WALL-SAFE EQUIVALENT 41%, PARK 30% | |
| Confirm ×2, pooled duration | −6%, 80% −10% to −2% | |
| v24 time check | runs 70%; duration +3%, 80% −5% to +10%; eligible (≤ +5%) 60% | |

**Reading note:** under no true difference, the confirm rule parks about as often as it confirms (C1: 27% each way), so a PARK would not show c32-7m is worse than v2, only that it showed no gain.

## Owner decision, 29 Oct (before any Friday result): Friday runs c32 vs v2 ×2 (F2), replacing c32-7m vs v2

The owner chose F2 from [SECOND_PICK_2026-10-29.md](../../../research/second-pick-20261029/SECOND_PICK_2026-10-29.md) §5b ("c32 vs v2 ×2"), the same day the upload queue switched to c32 on every free slot. The c32-7m confirm is no longer run. `confirm-full54-c327m-vs-v2/` stays staged but unpublished, as a record.

**New run: `confirm-full54-c32-vs-v2/`**

| | |
|---|---|
| Kernel | `raydestar/gemma-confirm-c32-full54-l4`, the reviewed kernel with only the first docstring line changed |
| Arms | v2 (author V10 bytes) vs `v2-c32` (package `eval/packages/v2-c32-20261024`, archive `306cbf42…`, the queue's upload archive) |
| Dataset | `prepare_screen.py --baseline ext-budgetaware-v2 --candidates v2-c32 --tasks full54 --label confirm-full54-c32-vs-v2-20261030`, then the c32-7m confirm's caps (400 / 410 min) and a rehash of `members.json`. Against `confirm-full54-c327m-vs-v2/` the dataset differs only in the candidate arm's files, the label, the evidence dataset (`raydestar/gemma-bench-4900978766`) and the queue/config notes. Same 54-task manifest, same scale (L4 0.75, hosted-equivalent ≈ 0.60) |
| Expected | ≈ 330–345 min, ≈ 11–11.5 quota-h per run, ≈ 23 for two (cap ≈ 27). c32 vs v2 full54 on 4×L4 took a 340 min session at the more lenient 0.85 (24 Oct r3) |
| Checks | `cpu_check.py` **45/45** (the 36 earlier plus 9 for this run). `readout_check.py` **44/44** (33 earlier plus 11 for the c32 rule, including an end-to-end run through `run_one`) |
| Read out | `python -I eval/dev-loop/20261030-friday/readout_friday.py confirm-c32 <run1 root> <run2 root>` |

**Rule (fixed in the memo before any result; pooled net of the two new runs, c32 vs v2):**
- **≥ +3: CONFIRMED.** Keep c32 on every upload slot; final picks favour c32.
- **−2 to +2: CONSISTENT.** Keep c32 on every slot. The six-run total is still positive.
- **≤ −3: NOT CONFIRMED.** Recommend reverting the queue to leader repeats, with picks by public score. Reverting needs the owner's word.
- Fewer than two runs or an incomplete run is INCONCLUSIVE. The owner's 27 Oct flagged-task rule applies to CONFIRMED. The readout also reports the pooled duration ratio and the six-run net with c32's earlier −3, +8, +3, +3. Duration does not affect the label: c32 is already known to sit past the wall line.

**Order:** confirm-c32 run 1, then run 2 when run 1 shows COMPLETE, then the v24 time/wall check only if the live quota covers its 5.05 h cap. Same one-at-a-time publish rule.

**Anthropic prediction, locked 29 Oct before any run** (memo §3 effect weights 0 / +1 / +2 / +2.75 per 54 at 30 / 30 / 30 / 10%, C1 null SD 4.08 for two pairs): pooled net mean +2.4; **CONFIRMED 49%, CONSISTENT 37%, NOT CONFIRMED 14%**; pooled duration ratio ≈ 1.03 (80% 0.98–1.08).

| Result | Predicted | Actual |
|---|---|---|
| confirm-c32 ×2, pooled net | +2.4; CONFIRMED 49% / CONSISTENT 37% / NOT CONFIRMED 14% | **+5, CONFIRMED** (+1, +4; +5 without flagged tasks) |
| confirm-c32 ×2, pooled duration ratio | 1.03 (80% 0.98–1.08) | **1.0016** (inside the band, below its centre) |

## Staged 29 Oct for free quota: c32-7m5 on the 23-task screen (pipeline, not yet scheduled)

Owner, 29 Oct: "Proceed with all free options." Pipeline and rules: [PIPELINE_2026-10-29.md](../PIPELINE_2026-10-29.md). Grades: [GRADES_2026-10-29.md](../../../research/ai-briefs-20261029/GRADES_2026-10-29.md).

| | |
|---|---|
| Folder | `info23-c32-7m5-vs-v2/` |
| Kernel | `raydestar/gemma-info23-c32-7m5-l4`, the reviewed c32-7m kernel with only the first docstring line changed |
| Arms | v2 (author V10 bytes) vs `v2-c32-7m5` (package `eval/packages/v2-c32-7m5-20261029`, archive `5728470f…`) |
| Tasks | 23: swing20 plus the 3 canaries (`prepare_screen.py --tasks swing20 --canaries`) |
| Cap | 165 / 170 min |
| Expected | ≈ 140 min, ≈ 4.6–5 quota-h per pair |
| Checks | Harness admission 6/6 (`eval/dev-loop/20261029-c32-7m5/`); `cpu_check.py` 54/54; `readout_check.py` 54/54 |
| Read out | `readout_friday.py info23-c32-7m5 <pair 1 root>` after pair 1, then with both roots |

**When it runs needs the owner's word.** After the two c32 confirm runs, about 7 quota-h remain this week. The approved use of that leftover is the v24 time check (≈ 4.1 h). c32-7m5's pair 1 (≈ 5 h) would replace it; the two do not both fit. Otherwise pair 1 waits for the 7 Nov reset.

## Owner decision, 29 Oct (before any Friday result): leftover quota goes to c32-7m5 pair 1, not v24

Owner's words, answering "Should the leftover go to c32-7m5 … or stay on v24": "Go with your recommendations". This replaces the v24 step in the F2 order above.

**Order (one run at a time, same publish rule):**
1. confirm-c32 run 1 (`confirm-full54-c32-vs-v2/`).
2. confirm-c32 run 2, when run 1 shows COMPLETE.
3. **c32-7m5 screen pair 1** (`info23-c32-7m5-vs-v2/`, kernel `raydestar/gemma-info23-c32-7m5-l4`), when run 2 shows COMPLETE and only if the live quota covers its cap: 170 min, about **5.7 quota-h**. Expected ≈ 140 min, ≈ 4.6–5 quota-h.
4. Read out pair 1 alone: `python -I eval/dev-loop/20261030-friday/readout_friday.py info23-c32-7m5 <pair 1 root>`. Net ≤ −3 → PARK, and pair 2 does not run. Otherwise pair 2 runs after the next quota reset (Sat 7 Nov 00:00 UTC = Fri 6 Nov 17:00 MST); then read out with both roots under the pipeline rule.

**v24** (`v24-swing20-v24-vs-v2/`) stays staged and unlaunched. It is not dropped; it has no slot this week, and its next slot is decided after the c32-7m5 readout.

**If the live quota does not cover the 5.7 h cap after run 2**, pair 1 waits for the reset. The panel is never shrunk to fit.

**Prediction (locked 29 Oct in [GRADES_2026-10-29.md](../../../research/ai-briefs-20261029/GRADES_2026-10-29.md), before any run):**

| Result | Predicted | Actual |
|---|---|---|
| c32-7m5 screen ×2, pooled net | +2 (80% −3 to +7); ADVANCE ~45% / HOLD ~20% / PARK ~35% | **−3, PARK** (at the bottom of the 80% band) |
| c32-7m5 screen ×2, duration ratio on the panel | ≈ 0.95 (80% 0.91–1.00) | **0.976** (inside the band, above the 0.95 line) |

## Owner decision, 30 Oct (before any Friday result): the updated weekend plan

Owner's words: "Run updated plan", answering the plan in [SYNTHESIS_2026-10-30.md](../../../research/ai-briefs-20261030/SYNTHESIS_2026-10-30.md) §6. This replaces the F2-first order above. Act-first and E4B are shelved; the paper starts this weekend.

**Order (one Kaggle run at a time; check that the live quota covers each run's cap before starting it):**

| # | Run | Folder / kernel | Cap (quota-h) | Gate |
|---|---|---|---|---|
| 1 | c32-7m5 screen pair 1 | `info23-c32-7m5-vs-v2/`, `raydestar/gemma-info23-c32-7m5-l4` (publish its dataset, `cmp`, push) | ~5.7 | Starts 18:07 MDT |
| 2 | LoRA speed probe | `../20261030-lora-speed/`, `raydestar/gemma-lora-speed-l4` (push only; no dataset publish, does not touch `raydestar/gemma-day-20261014`) | ~3.2 (expected ~1.9) | CPU check 19/19 PASS on 30 Oct |
| 3 | c32-7m5 screen pair 2 | same kernel, version 2, fetched into `out-v2` | ~5.7 | Read out pair 1 first: `readout_friday.py info23-c32-7m5 <pair 1 root>`. Net ≤ −3 → PARK, skip pair 2 |
| 4 | F2 (c32 vs v2) run 1 | `confirm-full54-c32-vs-v2/` (publish, `cmp`, push) | ~13.8 | After the run before it shows COMPLETE (or is skipped) |

F2 run 2 follows the 7 Nov reset. The F2 readout rule is unchanged and applies to the two runs pooled, whenever they ran.

After pair 2: `readout_friday.py info23-c32-7m5 <pair 1 root> <pair 2 root>`. ADVANCE leads to the full54 confirmation and, separately, to the question of moving the upload queue to c32-7m5. Both need the owner's word.

## c32-7m5 screen pair 1 (30 Oct; kernel ran 18:53–21:16 MDT): **CONTINUE, run pair 2**

[`readout-info23-c32-7m5.json`](readout-info23-c32-7m5.json), outputs in `info23-c32-7m5-vs-v2/out-v1/`. Kernel `raydestar/gemma-info23-c32-7m5-l4` version 1, queued 18:09–18:53 MDT after the reset. The published `queue.json` and `members.json` were byte-identical to the staged copies, and the run's own member hashes match them.
- **Run:** 46/46 rows, 0 infrastructure rows, 0 flagged tasks, session 143 min. Cost **4.77 quota-hours** (25.2 left this week).

| | v2 | v2-c32-7m5 |
|---|---|---|
| Solved (23) | 10 | 9 |
| Time-capped | 7 | 11 |
| Call-capped | 1 | 0 |
| Summed agent time | 6,766 s | 6,550 s (−3.2%) |
| Summed task duration | 7,419 s | 7,123 s (ratio **0.960**) |

- **Net −1:** 3 wins (pvlib_1589, pydicom_1050, pydicom_965), 4 losses (marshmallow_1810, pvlib_1606, pydicom_1000, sqlfluff_4834). No stable-task loss.
- **Rule (pair 1 alone):** net ≤ −3 stops; −1 does not, so **pair 2 runs**. The pooled rule after pair 2 is unchanged: ≥ +3 ADVANCE, +1/+2 HOLD, ≤ 0 PARK. Pair 2 therefore needs net ≥ +4 to advance, and ≥ +2 to avoid PARK.
- The per-run "PARK" printed by the shared base script is the 26 Oct screen's rule, which `readout_friday.py` discards; the governing label is the one above.
- The duration ratio, 0.960, is just above the 0.95 wall-evidence line. c32-7m5 hit its 7.5-minute cap on 11 tasks against v2's 7; total duration fell 4%, a little less than the ~5% predicted.

**Prediction table** (locked 29 Oct; filled after pair 2): pooled net predicted +2 (80% −3 to +7); duration ratio ≈ 0.95 (0.91–1.00). Pair 1 alone: net −1, ratio 0.960, both inside the 80% bands.

## c32-7m5 screen pair 2 and pooled readout (31 Oct; kernel ran 22:52–01:15 MDT): **PARK**

[`readout-info23-c32-7m5.json`](readout-info23-c32-7m5.json) now holds both pairs; outputs in `info23-c32-7m5-vs-v2/out-v2/`. Kernel `raydestar/gemma-info23-c32-7m5-l4` version 2, pushed 22:31 MDT after the dataset was re-checked byte-identical, queued 21 min. The run's ten bundle files hash to the staged `members.json` in both pairs.
- **Run:** 46/46 rows, 0 infrastructure rows, 0 flagged tasks, session 143 min. Cost **4.75 quota-hours** (10.59 used, 19.4 left this week).

| | v2, pair 2 | v2-c32-7m5, pair 2 | v2, pooled | v2-c32-7m5, pooled |
|---|---|---|---|---|
| Solved | 13/23 | 11/23 | 23/46 | 20/46 |
| Time-capped | 8 | 8 | 15 | 19 |
| Call-capped | 0 | 0 | 1 | 0 |
| Summed agent time | 6,909 s | 6,753 s (−2.3%) | 13,675 s | 13,303 s (−2.7%) |
| Summed task duration | 7,399 s | 7,338 s (ratio 0.992) | 14,817 s | 14,461 s (ratio **0.976**) |

- **Pair 2 net −2:** 3 wins (pvlib_1160, pvlib_1606, sqlfluff_2998), 5 losses (marshmallow_1810, pvlib_1349, pydicom_965, sqlfluff_4151, sqlfluff_5206). No stable-task loss.
- **Rule (pooled, fixed 29 Oct):** ≥ +3 ADVANCE, +1/+2 HOLD, ≤ 0 PARK. Pooled net **−3 → PARK.** No full54 confirmation; the upload queue stays on v2-c32. The per-run "PARK" printed by the base script is again discarded; the label comes from the pooled rule and agrees.
- **Wall evidence:** pooled duration ratio 0.976, above the 0.95 line. Total task duration fell 2.4% and agent time 2.7%, against the ~5% predicted.
- **Noise, for the record:** v2 alone went 10/23 then 13/23 on the same tasks. On 11 of the 23 tasks, at least one arm's result differed between the two pairs. Only one task was a win or a loss in both pairs: marshmallow_1810, which v2 solved and c32-7m5 failed both times. pydicom_965 was a win in pair 1 and a loss in pair 2, pvlib_1606 the reverse. Per-task wins and losses here are mostly coin flips; the pooled count is the only thing the rule reads.
- **Prediction:** pooled net −3 sits at the bottom edge of the locked 80% band (−3 to +7). PARK had been given ~35%. The duration ratio, 0.976, is inside its band but on the slow side of the 0.95 point estimate.

**Next, under the approved order:** F2 run 1 (c32 vs v2 on full54), if the live quota covers its ~13.8 h cap.

## F2 run 1 launched (31 Oct 01:23 MDT)

Live quota before launch: 10.59 of 30 quota-h used, 19.4 left against the ~13.8 h cap; no kernel running. `cpu_check.py` re-run: **54/54 PASS**. Dataset `raydestar/gemma-day-20261014` version published from `confirm-full54-c32-vs-v2/dataset` at 01:22; `queue.json` and `members.json` downloaded and `cmp`-identical to the staged copies (and different from the info23 screen's, so the download is the new version). Kernel `raydestar/gemma-confirm-c32-full54-l4` version 1 pushed 01:23:14 MDT. Fetch into `confirm-full54-c32-vs-v2/out-v1`. Run 2 follows the 7 Nov reset; the readout waits for both.

## Staged 31 Oct: v2-shell (Codex T1) on the 23-task screen (not yet launched)

Owner, 31 Oct, answering "Treat LoRA as shelved and build Codex's T1 shell-only candidate next?": "Yes, build T1". LoRA on the 31B is shelved under the probe's CONDITIONAL result (no token-cutting adapter in hand).

| | |
|---|---|
| Candidate | `submissions/v2-shell`: v2 with tools cut to `run_command`, `get_status`, `submit_patch`; the Locate sentence that offered `read_file` now reads through `run_command` (sed ranges or bounded git grep); the first two Edit bullets now make every edit one quoted-heredoc Python script with a literal old string asserted unique. 28 calls, 8 minutes, 240 s, 80 turns, sampling and thinking byte-identical to v2. Exactly Codex's T1 (`research/ai-briefs-20261029/REPLY_CODEX_CANDIDATES.md`), graded C in `GRADES_2026-10-29.md` |
| Package | `eval/packages/v2-shell-20261031`, archive `35259416…` (5 files, parser-safe) |
| Folder | `info23-v2-shell-vs-v2/` (prepare_screen `--tasks swing20 --canaries`, label `info23-v2-shell-vs-v2-20261031`; caps set to the c32-7m5 screen's 165 / 170 min; members rehashed) |
| Kernel | `raydestar/gemma-info23-v2-shell-l4`, the c32-7m5 screen kernel with only the first docstring line and the id changed |
| Expected | ≈ 140 min, ≈ 4.75 quota-h per pair (cap ≈ 5.7) |
| Read out | `readout_friday.py info23-v2-shell <pair 1 root>` after pair 1, then with both roots |

**Checks:**
- Harness admission ([`../20261031-v2-shell/cpu_check.py`](../20261031-v2-shell/cpu_check.py), real swegemma 0.2.11 / ADK 1.36.1, scripted fake model) **10/10 PASS**:
  - every request offers exactly the three tools, and neither prompt names a removed workspace tool;
  - undeclared `read_file` / `edit_file` calls come back as tool errors (the harness's `ToolErrorPlugin`, also in the hosted 0.2.10 wheel) and the episode carries on; they do not use up the call allowance;
  - the prompt's heredoc edit resolves the synthetic task (6 passed);
  - the 28-call cap behaves exactly as v2's, run alongside.
- The first run of that check failed one line: it compared the budget warning with v2's call 19 from 24 Oct, but today's environment warns at 18 for v2 too (the 29 Oct c32-7m5 check showed the same one-call shift). The control now runs alongside; both runs are kept (`cpu-check-20261031T064000`, `…T064210`).
- Parser ([`../20261031-v2-shell/parser_check.py`](../20261031-v2-shell/parser_check.py)) **2/2 PASS**: the pinned vLLM 0.19.1 Gemma 4 parser takes heredoc edits full of brackets, braces, quotes and newlines back byte-exact. String values are read verbatim between delimiters; the known freeze is in array arguments only.
- `cpu_check.py` **63/63**; `readout_check.py` **64/64** (10 new for this screen).

**Rule (fixed 31 Oct, before any T1 run):**
- **Solve label:** the pipeline's info23 rule, unchanged. Pair 1 net ≤ −3 stops (PARK). Pooled over two pairs: ≥ +3 ADVANCE, +1/+2 HOLD, ≤ 0 PARK.
- **Donor label**, read alongside after two complete pairs. This is Codex's predeclared target for a time donor:
  - **DONOR:** pooled total duration ≤ 0.92 × v2 **and** pooled net ≥ 0. The same interface with 32 calls (Codex #1) then gets its own screen.
  - **NOT A DONOR** otherwise. T1 is not tuned and re-run.
- **Reported only:** model turns, completion tokens, reads, searches, edit attempts and failures, and calls to undeclared tools, per arm and pair. For reference, v2 on this panel in c32-7m5's pair 2 made 550 tool calls, 240 reads and 45 edit attempts, 15 of which failed.

**Anthropic prediction, locked 31 Oct before any T1 run:**

| Result | Predicted | Actual |
|---|---|---|
| v2-shell screen ×2, pooled net | −1 (80% −6 to +4); ADVANCE ~20% / HOLD ~15% / PARK ~65% (pair-1 stops included) | **−5, PARK** (0, −5; inside the band) |
| v2-shell screen ×2, duration ratio on the panel | 0.98 (80% 0.93–1.03) | **1.0078** (inside the band) |
| Donor label | DONOR ~6% | **NOT A DONOR** |
| Undeclared-tool calls by v2-shell, both pairs | a handful (80% 0–15) | **0** (at the band's floor) |

Basis:
- Thinking is ~55% of loop time, and an interface change does not touch it.
- A heredoc edit costs more output tokens than an `edit_file` call.
- The saving has to come from fewer turns: batched reads and fewer failed edits.
- Codex's own central forecast is 0.96 with flat solves.

**When it runs** is the owner's call. After F2 run 1 (expected ≈ 11–11.5 quota-h), about 7–8 quota-h remain this week: enough for T1's pair 1 (cap 5.7), not also v24 (cap 5.05). Otherwise pair 1 waits for the 7 Nov reset, alongside F2 run 2.

## F2 run 1 result (31 Oct; kernel ran 01:25–06:53 MDT): no label until run 2

[`readout-confirm-c32.json`](readout-confirm-c32.json) (one run: INCONCLUSIVE by rule, needs both); outputs in `confirm-full54-c32-vs-v2/out-v1/`. 108/108 rows, 0 infrastructure rows; session 328 min; cost **10.97 quota-hours** (21.56 used, 8.4 left this week).

| | v2 | v2-c32 |
|---|---|---|
| Solved (54) | 10 | 11 |
| Time-capped | 25 | 26 |
| Call-capped | 1 | 0 |
| Summed agent time | 16,391 s | 16,190 s (−1.2%) |
| Summed task duration | 17,572 s | 17,451 s (ratio 0.993) |

- **Run 1 net +1:** 4 wins (pvlib_1193, pvlib_1606, sqlfluff_2573, sqlfluff_4151), 3 losses (marshmallow_1810, pydicom_1413, pydicom_965). No stable-task loss.
- Two flagged tasks (test exit 2/4): pvlib_1738, sqlfluff_4997. Without them the net is still +1.
- **The label waits for run 2** (after the 7 Nov reset), pooled under the rule above: ≥ +3 CONFIRMED, −2..+2 CONSISTENT, ≤ −3 NOT CONFIRMED. Run 2 therefore needs ≥ +2 for CONFIRMED and ≤ −4 for NOT CONFIRMED.
- c32's five full54 runs so far: −3, +8, +3, +3, +1.
- marshmallow_1810 was lost again: v2 solved it and the c32-family arm did not, in all three runs this week (both c32-7m5 screen pairs and this one).
- Duration came in at 0.993, under the locked 1.03 (80% 0.98–1.08). Duration does not affect this label.


## T1 (v2-shell) screen pair 1 launched (31 Oct 08:19 MDT)

Owner, 31 Oct, answering "Run T1's first screening pair on this week's leftover quota now?": "Yes, run it".

Live quota before launch: 21.56 of 30 quota-h used, 8.44 left against the ≈ 5.7 h cap; 0 s reserved, and every pushed kernel COMPLETE (F2 run 1, the c32-7m5 screen, optA). Dataset `raydestar/gemma-day-20261014` version published from `info23-v2-shell-vs-v2/dataset` at about 08:17 MDT and `ready`; the downloaded `queue.json`, `members.json`, `v2-shell__agent.yaml` and `v2-shell__prompts-SLASH-system.md` are `cmp`-identical to the staged copies. Kernel `raydestar/gemma-info23-v2-shell-l4` version 1 pushed 08:19:42 MDT (14:19 UTC). Fetch into `info23-v2-shell-vs-v2/out-v1`; read out pair 1 under the rule above (net ≤ −3 stops). Pair 2 follows the 7 Nov reset, alongside F2 run 2.

## T1 (v2-shell) screen pair 1 (31 Oct; kernel ran 08:24–10:48 MDT): **CONTINUE, run pair 2**

[`readout-info23-v2-shell.json`](readout-info23-v2-shell.json); outputs in `info23-v2-shell-vs-v2/out-v1/`. 46/46 rows, 0 infrastructure rows; cost **4.81 quota-hours** (26.37 used, 3.63 left this week).

| | v2 | v2-shell |
|---|---|---|
| Solved (23) | 10 | 10 |
| Time-capped | 9 | 8 |
| Call-capped | 0 | 0 |
| Summed agent time | 6,807 s | 6,820 s (+0.2%) |
| Summed task duration | 7,402 s | 7,498 s (ratio 1.013) |

- **Pair 1 net 0:** 2 wins (marshmallow_1810, pydicom_965), 2 losses (pydicom_1000, sqlfluff_2573). It is above the −3 stop, so pair 2 runs under the rule.
- sqlfluff_2573 is one of the five v2-stable tasks. The info23 rule does not count stable-task losses; it is reported here only.
- One flagged task (pvlib_1738). Without it the net is still 0.
- The line `"verdict": "PARK"` in the console output is the 26 Oct screen's rule, printed by the shared base readout; `readout_friday.py` drops it and applies this screen's rule.

**What pair 2 needs** (after the 7 Nov reset), pooled under the fixed rule:
- **Solve label:** pair 2 net ≥ +3 → ADVANCE; +1/+2 → HOLD; ≤ 0 → PARK.
- **Donor label:** pooled duration ≤ 0.92 needs pair 2's ratio at about 0.83 or under, given pair 1's 1.013. That is out of the predicted range (80% 0.93–1.03), so DONOR is now very unlikely.

**Mechanism (reported only):**

| Pair 1 | v2 | v2-shell |
|---|---|---|
| Model turns | 589 | 683 (+16%) |
| Completion tokens | 159,460 | 178,331 (+12%) |
| Tool calls | 563 | 661 |
| Reads / searches | 225 / 161 | 182 / 200 |
| Undeclared-tool calls | 0 | **0** |
| File-writing calls | 53 | 43 |
| ...that failed, excluding budget stops | 22 of 47 | 10 of 38 |

- **T1 mostly ignored its own edit instruction.** 33 of its 43 file writes were `python -c` one-liners, which the prompt says not to use. None was the quoted-heredoc script it asks for; only 1 asserted the old string was unique.
- `readout_friday.py`'s mechanism counter files `python -c` writes as inline Python, so it showed 8 edit attempts and 0 failures for v2-shell. The table uses the recount from [`../20261031-v2-shell/edit_shape.py`](../20261031-v2-shell/edit_shape.py) ([`edit-shape-pair1.json`](../20261031-v2-shell/edit-shape-pair1.json)). No rule reads either.
- **Codex's thesis was** fewer turns through batched reads and fewer failed edits. Edits failed less often, but the episodes took more turns and more tokens, not fewer, and ran 1.3% longer.
- T1 is not tuned or re-run (fixed rule). Pair 2 runs the same archive, `35259416…`.

**Against the locked prediction** (the table above is filled after pair 2):
- Duration 1.013 is inside the 80% band (0.93–1.03), on the slow side of 0.98.
- Net 0 so far against a pooled −1.
- Undeclared-tool calls: 0, the bottom of the "handful (0–15)" band.

**Next:** nothing more fits this week (3.63 quota-h left; v24's cap is 5.05). After the 7 Nov reset: F2 run 2 (cap ≈ 13.8) and T1 pair 2 (cap ≈ 5.7), one at a time.

## Staged 1 Nov: v2-reads60 (bounded reads) on the 23-task screen (not yet launched)

Owner, 1 Nov, answering "Build v2-reads60 for the 7 Nov week?": "Yes, build it". This is the top pick (C+) in [`research/candidates-20261101/SHORTLIST_2026-11-01.md`](../../../research/candidates-20261101/SHORTLIST_2026-11-01.md); nothing graded higher.

| | |
|---|---|
| Candidate | `submissions/v2-reads60`: v2 plus one HARD LIMITS line after the full-suite line: "Never call `read_file` without both `start_line` and `end_line`, and never ask for more than 60 lines. Find line numbers first with `git grep -n` or `grep -n`." Tools, 28 calls, 8 minutes, 240 s, 80 turns, sampling and thinking are byte-identical to v2 |
| Why | 22% of v2's `read_file` calls give no end line and carry 45% of read text. `read_file` is 73% of tool output, and tool output is 57% of context growth. Replay: compactions 1.44 → 1.18 per episode at full compliance (about 2% of agent time). Bucket g (no edit, three or more re-reads after a compaction) is 20% of v2's failures |
| Package | `eval/packages/v2-reads60-20261101`, archive `e04d2560…` (5 files, parser-safe) |
| Folder | `info23-v2-reads60-vs-v2/` (prepare_screen `--tasks swing20 --canaries`, label `info23-v2-reads60-vs-v2-20261101`; caps set to the earlier screens' 165 / 170 min with a cap note; members rehashed). Against T1's staged dataset, the only differences are the label, the evidence slug, the bundle name and notes, and the candidate's files |
| Kernel | `raydestar/gemma-info23-v2-reads60-l4`, T1's screen kernel with only the first docstring line and the id changed |
| Expected | ≈ 140 min, ≈ 4.75 quota-h per pair (cap ≈ 5.7) |
| Order | After F2 run 2 and T1 pair 2, one at a time. Pair 2 follows unless pair 1 nets ≤ −3, quota permitting; otherwise it waits for the 14 Nov reset |
| Read out | `readout_friday.py info23-v2-reads60 <pair 1 root>` after pair 1, then with both roots |

**Checks:**
- Harness admission ([`../20261101-v2-reads60/cpu_check.py`](../20261101-v2-reads60/cpu_check.py), real swegemma 0.2.11 / ADK 1.36.1, scripted fake model, v2 run alongside) **9/9 PASS**:
  - both bundles are offered the same nine tools and the same harness task prompt;
  - their system prompts differ by exactly the new line;
  - a ranged `read_file` is served and is shorter than an open-ended one, so the rule is prompt-only and the harness still serves open-ended reads;
  - the scripted fix resolves the synthetic task on both (6 passed);
  - the 28-call cap behaves as v2's (28 execute, refusal from 29, warning at 18).
- The first run of that check failed one line because of the check's design. It read lines 1–13, but the fixture file is about that long, so both reads returned the whole file. The ranged read is now lines 1–5. Both runs are kept (`cpu-check-20261101T194404`, `…T194625`).
- `cpu_check.py` **72/72** (9 new); `readout_check.py` **71/71** (7 new: arms and cap, the solve rule unchanged, no donor label, the read-shape counters on synthetic traces, end to end through `main()`).
- The read counter on real traces: in T1's pair 1, v2's arm made 223 `read_file` calls. 28.3% were open-ended and 25 spanned more than 60 lines, with 30 compactions over 23 episodes. That is this panel's reference for the paired arm.

**Rule (fixed 1 Nov, before any v2-reads60 run):**
- **Solve label:** the pipeline's info23 rule, unchanged. Pair 1 net ≤ −3 stops (PARK). Pooled over two pairs: ≥ +3 ADVANCE, +1/+2 HOLD, ≤ 0 PARK. No donor label: the expected saving is far from 0.92.
- **Reported only:**
  - per arm and pair: `read_file` calls, open-ended reads, reads over 60 lines, compactions;
  - the T1 counters (turns, tokens, reads, searches, edits, undeclared calls);
  - the pooled duration ratio.
- **Activation:** if the open-ended share for v2-reads60 is above 15%, the rule did not activate. The result is then reported as an instruction-following data point, not a test of the mechanism.

**Anthropic prediction, locked 1 Nov before any v2-reads60 run** (from the shortlist):

| Result | Predicted | Actual |
|---|---|---|
| Pooled net over two pairs | 0 (80% −4 to +4); ADVANCE 15% / HOLD 25% / PARK 60% (stop after pair 1: 15%) | **+6, ADVANCE** (+2, +4; above the 80% band) |
| Duration ratio on the panel | 0.98 (80% 0.94–1.02) | **0.993** (0.950, 1.037; inside the band) |
| Open-ended `read_file` share, v2-reads60 | ≤ 8% (paired v2 arm ≈ 22–28%) | **11.0%** (13.6%, 8.2%; missed. Paired v2 arm 21.8%, just under its band) |
| Compactions per episode vs the paired v2 arm | −10% to −20% | **−10%** (52 vs 58; pair 1 −30%, pair 2 +16%; at the band's edge) |
| `read_file` calls per episode vs the paired v2 arm | +0 to +1 | **+0.2** (9.07 vs 8.87; inside) |

## Owner decision, 2 Nov: the 7 Nov order

Asked "After the 7 Nov reset, run F2 run 2, then T1 pair 2, then v2-reads60?", the owner answered: "Yes, that order".

1. **F2 run 2:** `raydestar/gemma-confirm-c32-full54-l4` version 2 (cap ≈ 13.8 quota-h), read out with both roots under the confirm-c32 rule.
2. **T1 (v2-shell) pair 2:** republish `info23-v2-shell-vs-v2/dataset` and push `raydestar/gemma-info23-v2-shell-l4` version 2 (cap ≈ 5.7).
3. **v2-reads60 pair 1:** publish `info23-v2-reads60-vs-v2/dataset` and push `raydestar/gemma-info23-v2-reads60-l4` (cap ≈ 5.7). Pair 2 follows if pair 1 is not ≤ −3 and the live quota covers its cap; otherwise it waits for the 14 Nov reset.

Before each launch: one run at a time; check the live quota against the run's cap; re-run `cpu_check.py`; publish the dataset; wait for `ready`; `cmp` the downloaded `queue.json` and `members.json` against the staged copies; push; start a watcher. The weekly quota resets Sat 7 Nov 00:00 UTC (Fri 6 Nov 17:00 MST). Launches need a live session.

## F2 run 2 result (7 Nov; kernel ran 00:05–05:21 UTC): pooled +5, CONFIRMED

Launched at the weekly reset per the owner's "Yes, start at reset" (6 Nov). Dataset version dated 2026-11-07 00:02:02 UTC, `queue.json` and `members.json` byte-identical to the staged copies; kernel version 2 pushed 00:02:57, RUNNING 00:05:17, COMPLETE by 05:21:17 UTC. Outputs in `confirm-full54-c32-vs-v2/out-v2/`. 108/108 rows, 0 infrastructure rows; session 315.8 min; cost **10.53 quota-hours** (19.47 left this week).

[`readout-confirm-c32.json`](readout-confirm-c32.json) now holds both runs; the run-1-only readout is at commit `9efa811a`.

| | v2 | v2-c32 |
|---|---|---|
| Solved (54) | 8 | 12 |
| Time-capped | 22 | 24 |
| Call-capped | 1 | 0 |
| Summed agent time | 16,596 s | 16,780 s (+1.1%) |
| Summed task duration | 17,238 s | 17,415 s (ratio 1.010) |

- **Run 2 net +4:** 7 wins (pydicom_1000, pydicom_1050, pydicom_800, sqlfluff_2419, sqlfluff_2573, sqlfluff_2998, sqlfluff_4834), 3 losses (marshmallow_1524, pvlib_1606, pydicom_965). No stable-task loss; no flagged tasks.
- **Pooled over the two runs: net +5, CONFIRMED** under the rule fixed 29 Oct: keep c32 on every slot; final picks favour c32. Without run 1's two flagged tasks the pooled net is still +5, so the owner's 27 Oct flagged-task rule holds. Pooled duration ratio 1.0016; duration does not affect the label.
- The per-run `verdict` fields in the JSON (run 1 INCONCLUSIVE, run 2 PARK) come from the generic A/B screen rule that `run_one` applies to every run. They are not the confirm-c32 label.
- **Caveat:** v2's arm scored 8, its lowest full54 count on record (nine earlier runs 10–14, mean 12.2; `research/paper-20261027/c1_power.json`). With no effect, two full54 pairs reach +5 or more 13.5% of the time (null SD 4.08). The +3 rule is a harm filter: at no effect it passes 27% of the time (paper §4).
- c32's six paired runs: −3, +8, +3, +3, +1, +4. Pooled +16, null SD 6.93, P(≥ +16 | no effect) 0.013 (`research/paper-20261027/c32_pooled.json`). Without the +8: +8 over five runs, P 0.117.
- **Hosted, c32 is still 0 finishes in 7.** Repeat 7 (58072886) went out at 00:06 UTC and was still pending at 05:21. CONFIRMED is a bench label and says nothing about the 12-hour wall (paper §8). Final-submission selection remains the owner's.

**Next, under the 2 Nov order:** T1 (v2-shell) pair 2 (cap ≈ 5.7), then v2-reads60 pair 1 (cap ≈ 5.7).

## T1 (v2-shell) pair 2 launched (7 Nov 05:36 UTC)

Under the owner's 2 Nov order ("Yes, that order"), after F2 run 2 showed COMPLETE. Live quota before launch: 10.53 of 30 quota-h used, 19.47 left against the ≈ 5.7 h cap. `cpu_check.py` ALL PASS. Dataset `raydestar/gemma-day-20261014` version published from `info23-v2-shell-vs-v2/dataset` (dated 2026-11-07 05:34:22 UTC) and `ready`; the downloaded `queue.json`, `members.json`, `v2-shell__agent.yaml` and `v2-shell__prompts-SLASH-system.md` are `cmp`-identical to the staged copies. Kernel `raydestar/gemma-info23-v2-shell-l4` version 2 pushed 05:35:22 UTC, RUNNING 05:36:27 UTC (cap 165 / 170 min). Fetch into `info23-v2-shell-vs-v2/out-v2`; read out with both roots: `python -I eval/dev-loop/20261030-friday/readout_friday.py info23-v2-shell <pair 1 root> <pair 2 root>`.

## T1 (v2-shell) pair 2 result (7 Nov; kernel ran 05:36–07:57 UTC): pooled −5, **PARK**, NOT A DONOR

[`readout-info23-v2-shell.json`](readout-info23-v2-shell.json) now holds both pairs; the pair-1-only readout is at commit `3f4cefd1`. Outputs in `info23-v2-shell-vs-v2/out-v2/`. 46/46 rows, 0 infrastructure rows; session 138.2 min; cost **4.61 quota-hours** (15.14 used, 14.86 left this week).

| Pair 2 | v2 | v2-shell |
|---|---|---|
| Solved (23) | 15 | 10 |
| Time-capped | 5 | 7 |
| Call-capped | 0 | 0 |
| Summed agent time | 6,757 s | 6,833 s (+1.1%) |
| Summed task duration | 7,175 s | 7,193 s (ratio 1.003) |

- **Pair 2 net −5:** 1 win (sqlfluff_2998), 6 losses (marshmallow_1810, pvlib_1193, pvlib_1606, pydicom_800, pydicom_965, sqlfluff_4834). No stable-task loss; no flagged tasks.
- **Pooled over both pairs: net −5 → PARK** (fixed rule: ≤ 0). **Donor label: NOT A DONOR** (pooled duration 1.0078, needed ≤ 0.92). Under the 31 Oct rule T1 is not tuned and re-run, and the 32-call shell interface (Codex #1) gets no screen.
- v2's arm scored 15 of 23 here, against 10 in pair 1. Most of the −5 comes from that draw, but the label stands under the fixed rule.
- **Mechanism, pair 2 (reported only):** v2 559 model turns, 171,716 completion tokens, 528 tool calls (195 reads, 166 searches, 51 edit attempts, 15 failed); v2-shell 566 turns, 178,000 tokens, 542 calls (217 reads, 193 searches), 0 undeclared-tool calls. The readout's edit counter misses `python -c` writes, so it shows 4 edits.
- **Write shapes** ([`../20261031-v2-shell/edit-shape-pair2.json`](../20261031-v2-shell/edit-shape-pair2.json), same script as pair 1): v2-shell made 31 writes, 27 of them `python -c` (16 ok, 8 command errors, 3 over budget), 3 `cat` heredoc or redirect, 1 `sed -i`, and **0 Python heredocs**. v2 used `python -c` for 3 of 54 writes. Over both pairs, 60 of 74 shell-only writes were `python -c` and 0 were Python heredocs; v2 used `python -c` for 5 of 107.
- Paper: §6, §7 and Figure 4 updated (`research/paper-20261027/review/DRAFT2_CHANGES.md`, 7 Nov).

**Next, under the 2 Nov order:** v2-reads60 pair 1 (cap ≈ 5.7; 14.86 quota-h left).

## v2-reads60 pair 1 launched (7 Nov 08:05 UTC)

Under the owner's 2 Nov order, after T1 pair 2 showed COMPLETE. Live quota before launch: 15.14 of 30 quota-h used, 14.86 left against the ≈ 5.7 h cap. `cpu_check.py` ALL PASS. Dataset `raydestar/gemma-day-20261014` version published from `info23-v2-reads60-vs-v2/dataset` (dated 2026-11-07 08:04:17 UTC) and `ready`; the downloaded `queue.json`, `members.json`, `v2-reads60__agent.yaml` and `v2-reads60__prompts-SLASH-system.md` are `cmp`-identical to the staged copies. Kernel `raydestar/gemma-info23-v2-reads60-l4` version 1 pushed 08:05:22 UTC, RUNNING by 08:05:23 (cap 165 / 170 min). Fetch into `info23-v2-reads60-vs-v2/out-v1`; read out pair 1 alone: `python -I eval/dev-loop/20261030-friday/readout_friday.py info23-v2-reads60 <pair 1 root>`. Net ≤ −3 stops; otherwise pair 2 follows if the live quota covers its cap (≈ 9.2 quota-h would remain after a typical 4.7 h pair).

## v2-reads60 pair 1 result (7 Nov; kernel ran 08:05–10:20 UTC): net +2, continue

[`readout-info23-v2-reads60.json`](readout-info23-v2-reads60.json) (pair 1 only; it is overwritten with both pairs after pair 2). Outputs in `info23-v2-reads60-vs-v2/out-v1/`. 46/46 rows, 0 infrastructure rows, no flagged tasks; session 132.7 min; cost **4.43 quota-hours** (19.57 used, 10.43 left this week).

| Pair 1 | v2 | v2-reads60 |
|---|---|---|
| Solved (23) | 9 | 11 |
| Time-capped | 7 | 10 |
| Call-capped | 0 | 0 |
| Summed agent time | 6,852 s | 6,553 s (−4.4%) |
| Summed task duration | 7,118 s | 6,764 s (ratio 0.950) |

- **Net +2:** 4 wins (pydicom_1050, pydicom_800, pydicom_965, sqlfluff_4151), 2 losses (pvlib_1154, sqlfluff_2573; sqlfluff_2573 is a stable-task loss). Not ≤ −3, so under the 1 Nov rule pair 2 follows.
- **Activation:** v2-reads60's open-ended `read_file` share is 13.6% (30 of 221), under the 15% line, so the rule activated on pair 1. It did so narrowly: the locked prediction was ≤ 8%. The paired v2 arm's share was 22.3% (48 of 215).
- **Reported only, pair 1:** reads over 60 lines 22 vs v2's 24; compactions 23 vs 33 (−30%; predicted −10% to −20%); `read_file` calls per episode 9.6 vs 9.3 (+0.3; predicted +0 to +1). T1 counters: v2 651 turns, 171,502 completion tokens, 617 calls (226 reads, 170 searches, 77 edit attempts, 48 failed); v2-reads60 575 turns, 162,199 tokens, 548 calls (222 reads, 180 searches, 56 edit attempts, 25 failed); 0 undeclared-tool calls. These are one pair; the prediction table is filled after pair 2.
- v2's arm scored 9 of 23, against 10 and 15 on the two T1 pairs. One pair at +2 is well inside what no effect gives.

## v2-reads60 pair 2 launched (7 Nov 10:29 UTC)

Under the 2 Nov order: pair 1 was not ≤ −3, and the live quota covers the cap (19.57 of 30 quota-h used, 10.43 left against ≈ 5.7). `cpu_check.py` ALL PASS. Dataset `raydestar/gemma-day-20261014` version published from `info23-v2-reads60-vs-v2/dataset` (dated 2026-11-07 10:25:16 UTC) and `ready`; the downloaded `queue.json`, `members.json`, `v2-reads60__agent.yaml` and `v2-reads60__prompts-SLASH-system.md` are `cmp`-identical to the staged copies. Kernel `raydestar/gemma-info23-v2-reads60-l4` version 2 pushed 10:26:16 UTC, RUNNING 10:29:30 UTC (cap 165 / 170 min), so COMPLETE around 12:45 UTC. Fetch into `info23-v2-reads60-vs-v2/out-v2`; read out with both roots: `python -I eval/dev-loop/20261030-friday/readout_friday.py info23-v2-reads60 <pair 1 root> <pair 2 root>`. Pooled ≥ +3 ADVANCE, +1/+2 HOLD, ≤ 0 PARK; activation requires a pooled open-ended share of 15% or less.

## v2-reads60 pair 2 result (7 Nov; kernel ran 10:29–12:45 UTC): pooled +6, **ADVANCE**

[`readout-info23-v2-reads60.json`](readout-info23-v2-reads60.json) now holds both pairs; the pair-1-only readout is at commit `f6d5a6ac`. Outputs in `info23-v2-reads60-vs-v2/out-v2/`. 46/46 rows, 0 infrastructure rows, no flagged tasks; session 134.9 min; cost **4.50 quota-hours** (24.07 used, 5.93 left this week).

| Pair 2 | v2 | v2-reads60 |
|---|---|---|
| Solved (23) | 11 | 15 |
| Time-capped | 6 | 5 |
| Call-capped | 0 | 0 |
| Summed agent time | 6,620 s | 6,863 s (+3.7%) |
| Summed task duration | 6,893 s | 7,150 s (ratio 1.037) |

- **Pair 2 net +4:** 6 wins (marshmallow_1810, pvlib_1193, pvlib_1606, pydicom_1050, pydicom_800, pydicom_965), 2 losses (sqlfluff_2998, sqlfluff_4834). No stable-task loss.
- **Pooled over both pairs: net +6 → ADVANCE** under the rule fixed 1 Nov (≥ +3). It holds with flagged tasks removed (there are none). **Activation:** pooled open-ended share 11.0% (46 of 417), under the 15% line, so this counts as a test of the mechanism and not just an instruction-following data point.
- **Where the +6 comes from.** Three pydicom tasks (pydicom_1050, pydicom_800, pydicom_965) were won in both pairs: +6. Everything else nets 0 (four single wins: sqlfluff_4151, marshmallow_1810, pvlib_1193, pvlib_1606; four single losses: pvlib_1154, sqlfluff_2573, sqlfluff_2998, sqlfluff_4834). By task, 7 went up and 4 down. On the 14 tasks that split, 10 went to v2-reads60; an exact sign test gives P(≥ 10 of 14) = 0.09. Per AGENTS.md, a repeated win on the same tasks is not evidence of broad improvement.
- **These are swing tasks.** In T1 pair 2, v2's own arm solved marshmallow_1810, pvlib_1193, pvlib_1606, pydicom_800 and pydicom_965, five of v2-reads60's six pair-2 wins. pydicom_800 and pydicom_1050 were also c32 wins in F2 run 2. v2's arm scored 9 and 11 here (10 and 15 in T1).
- **Mechanism, pooled (reported only):** v2 1,226 model turns, 338,396 completion tokens, 1,161 calls, 120 edit attempts (61 failed); v2-reads60 1,109 turns (−9.5%), 329,311 tokens (−2.7%), 1,050 calls (−9.6%), 96 edit attempts (34 failed); 0 undeclared-tool calls. Reads over 60 lines: 46 vs 47. Compactions 52 vs 58.
- **Duration:** pooled 0.993. Pair 1 was 0.950, pair 2 1.037. That is v2's own time class, above the queue's 0.95 wall gate (`dev/upload_queue.py`), so v2-reads60 is not queue-eligible as it stands. v2 finished the hosted wall five times at 1.00 (paper §8).

**What ADVANCE leads to:** the full54 confirmation (pipeline 29 Oct), as for c32 and c32-7m5. As before, it needs the owner's word (see the c32-7m5 section: "Both need the owner's word"). It cannot run this week: 5.93 quota-h are left, and a full54 pair takes about 10.5 h (F2 run 2: 10.53). Two runs at the 14 Nov reset cost about 21 of that week's 30 h, run one at a time (about 5.3 h each), and finish by about 11:00 UTC 14 Nov. The main deadline is 2 Dec.

**Proposed confirmation rule (approved with the run, 7 Nov; see below):** pooled net of two full54 pairs, v2-reads60 vs v2: **≥ +3 CONFIRMED**, −2 to +2 CONSISTENT, ≤ −3 NOT CONFIRMED. An incomplete run is INCONCLUSIVE, and the 27 Oct flagged-task rule applies to CONFIRMED. Reported alongside: pooled duration ratio, open-ended share, compactions, and the net on pydicom vs all other repositories. What a label does to the upload queue or the final picks is a separate owner decision.

## Owner decision, 7 Nov: v2-reads60 full54 confirmation ×2 at the 14 Nov reset (staged, not launched)

Asked "Run the v2-reads60 full54 confirmation (2 runs, ~21 quota-h) at the 14 Nov reset?", the owner answered: "Yes, at reset". As with F2, run 1 launches at the reset without waiting for a ping. Run 2 launches when run 1 shows COMPLETE.

**New run: `confirm-full54-v2reads60-vs-v2/`**

| | |
|---|---|
| Kernel | `raydestar/gemma-confirm-reads60-full54-l4`, the c32 confirm's kernel with only the first docstring line and the id changed |
| Arms | v2 (author V10 bytes) vs `v2-reads60` (package `eval/packages/v2-reads60-20261101`, the files the screen ran; `cmp`-identical to `info23-v2-reads60-vs-v2/dataset`) |
| Dataset | `prepare_screen.py --baseline ext-budgetaware-v2 --candidates v2-reads60 --tasks full54 --label confirm-full54-v2reads60-vs-v2-20261107 --out 20261030-friday/confirm-full54-v2reads60-vs-v2`. Caps then set to the c32 confirm's 400 / 410 min (prepare_screen's default was 520 / 530), with a cap note, and `members.json` rehashed. Against `confirm-full54-c32-vs-v2/`, the only differences are the candidate arm's files, `launch.py`'s label and evidence dataset (`raydestar/gemma-bench-8a613d3be6`), the queue and config notes, and the cap note. Same 54-task manifest, same scale (L4 0.75) |
| Expected | F2's runs: 315.8 min and 10.53 quota-h (run 2). About 21 quota-h for both; the cap is about 13.8 per run. Run 1 starts about 00:05 UTC 14 Nov, run 2 about 05:30, both done about 11:00 |
| Checks | `cpu_check.py` **81/81** (72 earlier plus 9 for this run). `readout_check.py` **81/81** (71 earlier plus 10 for this rule, including end-to-end runs through `run_one` and `main`). Re-running the info23-v2-reads60 readout reproduces its committed JSON byte for byte |
| Read out | `python -I eval/dev-loop/20261030-friday/readout_friday.py confirm-reads60 <run1 root> <run2 root>` |

**Rule (fixed 7 Nov, before any full54 v2-reads60 run; the proposal above, in `readout_friday.py`):** pooled net of the two full54 pairs, v2-reads60 vs v2.
- **≥ +3 CONFIRMED.**
- **−2 to +2 CONSISTENT.**
- **≤ −3 NOT CONFIRMED.**
- An incomplete run or a single run is INCONCLUSIVE. The 27 Oct flagged-task rule applies to CONFIRMED.
- No upload-queue or final-pick action is attached to any label: both stay the owner's decisions.
- **Reported only:** pooled duration ratio; net by repository, pydicom against the rest; per run, the T1 mechanism counters and the read-shape counters (open-ended share, reads over 60 lines, compactions).

**What the extra 31 tasks add.** full54 is the 23-task screen plus 31 tasks. marshmallow_1524 is flagged, and v2 never solved the other 30 in 25 tries each (`eval/dev-loop/screen_tasks.json`). So for regressions this is mostly a fresh draw on the same 23 tasks. But 11 of the 30 are pydicom, where the screen's +6 sat. full54 therefore also tests whether line-range reads open pydicom tasks v2 cannot solve.

**Anthropic prediction, locked 7 Nov before any full54 v2-reads60 run.** Method: shrink the screen's +6 toward the base rate of twenty variants. Prior effect per full54 pair 0 / +1 / +2 / +3 at 60 / 20 / 15 / 5%. Likelihood of the screen's +6 with null SD ≈ 4.1 for two pairs (the movable tasks are the same 23). Posterior 40 / 24 / 26 / 10%. Two full54 pairs, C1 null SD 4.08.

| Result | Predicted | Actual |
|---|---|---|
| Confirm ×2, pooled net | +2.1 (80% −4 to +8); CONFIRMED 46% / CONSISTENT 38% / NOT CONFIRMED 16% | |
| Pooled duration ratio | 0.99 (80% 0.96–1.02) | |
| Open-ended `read_file` share, v2-reads60 | 11% (80% 7–15%); paired v2 arm about 22% | |
| Net on pydicom / on the other repositories | +1 / +1 (the screen's pydicom +6 is mostly draw) | |
| New solves on the 30 never-solved tasks, either arm | 0 or 1 | |

**Launch at the reset (same procedure as F2 run 2):** a background waiter in the session ([`wait_reset.py`](wait_reset.py) `2026-11-14T00:00:30`, read-only, launches nothing) exits when the live quota shows the reset. Then:
- check the quota;
- `cpu_check.py`;
- publish the dataset from `confirm-full54-v2reads60-vs-v2/dataset`;
- poll until `ready`;
- `cmp` the downloaded `queue.json`, `members.json`, `v2-reads60__agent.yaml` and `v2-reads60__prompts-SLASH-system.md`;
- push the kernel and watch it;
- fetch into `out-v1`.

Run 2 is the same kernel's version 2, into `out-v2`, after run 1 shows COMPLETE. If no session is running at 00:00 UTC 14 Nov, any session can follow these steps; nothing else is queued for that week.

## Owner decision, 9 Nov: the 14 Nov full54 ×2 tests v2-c32-reads60 vs v2-c32 instead (staged, not launched)

The 8 Nov plan review ([PLAN_2026-11-08.md](../../../research/plan-20261108/PLAN_2026-11-08.md) §4) asked "Switch the 14 Nov run to test reads60 on top of c32?" The owner answered: "Yes, switch it". The staged v2-reads60 vs v2 run has no paper value, because the paper is due 12 Nov. The archive on every upload slot is c32, so the decision-relevant question is whether line-range reads add to c32.

- **Replaces the 7 Nov run.** This run replaces the v2-reads60 vs v2 confirmation approved 7 Nov ("Yes, at reset") and keeps its launch terms: run 1 at the reset without a ping, run 2 when run 1 shows COMPLETE.
- **The 7 Nov staging is kept.** `confirm-full54-v2reads60-vs-v2/` stays staged and unpublished as a record. It runs in a later week only on the owner's word.

**New run: `confirm-full54-c32reads60-vs-c32/`**

| | |
|---|---|
| Kernel | `raydestar/gemma-confirm-c32reads60-full54-l4`, the reads60 confirm's kernel (itself the c32 confirm's) with only the first docstring line and the id changed |
| Control | `v2-c32` (package `eval/packages/v2-c32-20261024`, archive `306cbf42…`, the queue's upload archive). Its five dataset files are `cmp`-identical to F2's c32 arm |
| Candidate | `v2-c32-reads60` (new package `eval/packages/v2-c32-reads60-20261109`, archive `b13b1a0d…`, 5 files, parser-safe). It is v2-c32's files with v2-reads60's `prompts/system.md`, so both tested changes and nothing else: `max_tool_calls` 32 and the one bounded-read HARD LIMITS line. The prompt still says 28 calls, as in c32 |
| Dataset | `prepare_screen.py --baseline v2-c32 --candidates v2-c32-reads60 --tasks full54 --label confirm-full54-c32reads60-vs-c32-20261109 --out 20261030-friday/confirm-full54-c32reads60-vs-c32`. Caps then set to 400 / 410 min with a cap note, and `members.json` rehashed, as for the 7 Nov staging. Compared with `confirm-full54-v2reads60-vs-v2/`, only these differ: both arms' files, `launch.py`'s label and evidence dataset (`raydestar/gemma-bench-ec554d753a`), the queue and config notes, and the cap note. Same 54-task manifest, same scale (L4 0.75) |
| Expected | As F2: about 316 min and 10.5 quota-h per run, about 21 for both; the cap is about 13.8 per run. Both arms are now c32-class (c32 ran at 1.0016 × v2 in F2), so expect at most about 1% longer. Run 1 starts about 00:05 UTC 14 Nov, run 2 about 05:30, both done about 11:00 |
| Checks | See below the table |
| Read out | `python -I eval/dev-loop/20261030-friday/readout_friday.py confirm-c32reads60 <run1 root> <run2 root>` |

**Checks, all on CPU:**
- **Harness admission** ([`../20261109-c32-reads60/cpu_check.py`](../20261109-c32-reads60/cpu_check.py)) **10/10**. It runs the real harness in WSL with scripted fake models, with v2-c32 run alongside.
  - Both bundles are offered the same nine tools and the same task prompt.
  - Their system prompts differ by exactly the reads line.
  - A ranged read is served and is shorter than an open-ended one.
  - The scripted fix resolves the task on both.
  - 32 calls execute, refusals start at call 33, and the budget warning comes at call 22 in both.
- **`cpu_check.py` 90/90** (81 earlier plus 9 for this run).
- **`readout_check.py` 92/92** (81 earlier plus 11 for this rule, including end-to-end runs through `run_one` and `main`).
- **Earlier readouts unchanged.** Re-running the info23-v2-reads60 and confirm-c32 readouts with the patched script reproduces both committed JSONs byte for byte.

**Rule (fixed 9 Nov, before any v2-c32-reads60 run; in `readout_friday.py`):** pooled net of the two full54 pairs, v2-c32-reads60 vs v2-c32. The thresholds and reports are confirm-reads60's.
- **≥ +3 CONFIRMED.** Next step: I rerun the slot model ([`slots_1108.py`](../../../research/plan-20261108/slots_1108.py)) with the measured pooled duration ratio, then put switching the queue's leader to v2-c32-reads60 to the owner. The switch is never automatic: the queue's wall gate (≤ 0.95) excludes both c32-class archives, and c32 holds the leader slot by owner exception.
- **−2 to +2 CONSISTENT.**
- **≤ −3 NOT CONFIRMED.**
- An incomplete run or a single run is INCONCLUSIVE. The 27 Oct flagged-task rule applies to CONFIRMED.
- **Any label but CONFIRMED:** c32 stays on every slot and no switch is proposed. Final picks stay the owner's.
- **Reported only:** pooled duration ratio against c32; net by repository, pydicom against the rest; per run, the T1 mechanism counters and the read-shape counters (open-ended share, reads over 60 lines, compactions).

**No 23-task screen first.** reads60 already passed it on v2 (+6). The full54 pair is the stronger test, and it uses the quota already planned for 14 Nov.

**Anthropic prediction, locked 9 Nov before any v2-c32-reads60 run** ([`predict_c32reads60.py`](../../../research/plan-20261108/predict_c32reads60.py)).
- **Starting point:** the 7 Nov posterior for reads60's effect per full54 pair, 0 / +1 / +2 / +3 at 40 / 24 / 26 / 10%.
- **Discount for overlap with c32:** a quarter of each non-zero weight moves to 0, giving 55 / 18 / 19.5 / 7.5%. The reason: reads60 cut calls and turns by about 10% on the screen, and c32's gain comes from four more calls.
- **Noise:** C1 null SD 4.08 for two full54 pairs.

| Result | Predicted | Actual |
|---|---|---|
| Confirm ×2, pooled net | +1.6 (80% −5 to +7); CONFIRMED 42% / CONSISTENT 40% / NOT CONFIRMED 18.5% | |
| Pooled duration ratio vs c32 | 0.99 (80% 0.96–1.02) | |
| Open-ended `read_file` share, v2-c32-reads60 | 11% (80% 7–15%); paired c32 arm about 22% | |
| Net on pydicom / on the other repositories | +1 / +1 (the screen's pydicom +6 is mostly draw) | |
| New solves on the 30 never-solved tasks, either arm | 0 or 1 | |

**What this cannot show:** anything about the hosted wall. c32 has finished 1 hosted run in 10 (58108656, 0.15). No v2-c32-reads60 upload exists, and none is approved.

**Launch at the reset:** the 7 Nov procedure, with this folder. The background waiter ([`wait_reset.py`](wait_reset.py) `2026-11-14T00:00:30`) exits when the live quota shows the reset. Then:
1. Check the quota.
2. Run `cpu_check.py`.
3. Publish the dataset from `confirm-full54-c32reads60-vs-c32/dataset` and poll until `ready`.
4. `cmp` the downloaded `queue.json`, `members.json`, `v2-c32-reads60__eval_config.yaml`, `v2-c32-reads60__prompts-SLASH-system.md` and `v2-c32__prompts-SLASH-system.md` against the staged copies.
5. Push `raydestar/gemma-confirm-c32reads60-full54-l4` and watch it.
6. Fetch into `out-v1`.

Run 2 is the same kernel's version 2, fetched into `out-v2`, after run 1 shows COMPLETE.

## Owner decision, 9 Nov (later the same day): the 14 Nov week's GPU goes to the operating-point grid; do not launch this confirmation at the reset

After a fresh review ([PLAN_2026-11-09.md](../../../research/plan-20261109/PLAN_2026-11-09.md)) the owner approved a different use of the 14 Nov week's quota: "Approved. just give me warning and you can have the local GPU."

- **Not launched at the reset:** `confirm-full54-c32reads60-vs-c32/` (staged earlier today) and `confirm-full54-v2reads60-vs-v2/` (staged 7 Nov). Both stay staged and unpublished as records. Their rules and locked predictions stand unused; no run of either exists.
- **Launched at the reset instead:** run 1 of the thinking × calls grid (two cells on the 23-task panel: `v2r-nc-c32`, full thinking with thoughts not carried and 32 calls, and `v2r-t0-c60`, thinking off with 60 calls, at the calibrated two-arm time scale), then runs 2 to 4, one at a time. The bundles are built and packaged (`research/plan-20261109/build_grid.py`, `grid.json`); the run folders are staged in `eval/dev-loop/20261109-grid/` before 14 Nov, with their own README, readout rule and checks.
- **The waiter is unchanged:** [`wait_reset.py`](wait_reset.py) `2026-11-14T00:00:30` only reports the reset. Whoever sees `RESET SEEN` follows the grid folder's README, not the launch steps above.
- **Why:** against the real board a +1 to +2 stack moves our rank odds by a few points at most (`research/plan-20261109/field_1109.py`), and a two-run confirmation takes 21 of the week's 30 quota-hours. The same hours can test twelve operating points never tried.
