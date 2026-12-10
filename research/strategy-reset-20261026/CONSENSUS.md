# Advisor comparison — 26 October 2026

**No new cross-provider consensus established.** The owner is obtaining parallel reviews. The OpenAI subagent audits in this folder are internal reviews, not independent Google or Anthropic opinions. The 24 October consensus record is historical.

Shared factual packet: [ADVISOR_BRIEF.md](ADVISOR_BRIEF.md). Read it before the [OpenAI recommendation](ASSESSMENT_AND_SPRINTS.md). Fresh hosted evidence: both c32 and lean timed out; no scores. Preserve incoming responses separately, with actual model/version and timestamp if supplied.

| Review | Primary proposal | Decisive evidence or objection | Falsifying test | State |
|---|---|---|---|---|
| OpenAI / this Codex session | Establish exact v2 hosted anchor; use archived timing to select one supported cap-only c32 challenger before spending remaining quota | Both 8-minute c32 bundles timed out; lean's offset did not survive flagged-row sensitivity; existing c32 development direction is promising but mixed | Wall-saving/risk audit, then one fixed candidate and paired complete development screen if resumed; reject on harm or inadequate timing | Research assessment in this folder |
| Owner's Google review for 26 October ([GOOGLE_ASSESSMENT_2026-10-26.md](GOOGLE_ASSESSMENT_2026-10-26.md), [trace receipt](google-trace-forensics-20261026.json)) | Agree on (1) byte-exact `ext-budgetaware-v2` hosted anchor next, and (2) one cap-only challenger on frozen `v2-c32` (park `v2-c32-lean`). Recommend `max_time_minutes: 7.0` (`-6.75%` agent / `-6.50%` total duration on `c32_r3`) over `7.5` (`-2.74%` / `-2.64%`, which fails to offset `v2-c32`'s `+6.02%` Full54 L4 expansion) | 170-trace audit shows why `lean` timed out: `v2`'s `4.38%` refused post-28 tail became `14.69%` executed calls `29-32` in `c32` (`17->25` timeouts), leaving only `0.40%-2.15%` post-32 tail; `c32_r3` also burned `116` uncounted ADK missing-param turns (`4.00%` time). Patch chronology proves `13/13` (`c32_r3`) and `8/8` (`c32_r4`) solved `c32` runs finished their final source edit before `7.5m`, and `11/12` clean `c32_r3` solved runs (`12/12` `edit_file`/`write_file`) before `7.0m` | Hosted: if byte-exact `v2` (`28`/`8.0m`) also times out, pivot to `28`-call time-cap reduction (`7.0m`). Dev screen (`<=4.5` quota-h on Kaggle 4xL4): reject `c32-7.0m` if duration saving `<5.0%` vs `c32` (`> v2` duration) or net solve loss `>=2` vs `c32` | Received (2026-10-26 ~09:31 MDT); 2-of-3 alignment on anchor + cap-only `c32` base (Anthropic pending) |
| Owner's Anthropic review for 26 October (Claude Opus 5.5, Claude Code desktop session; [r21 assessment](../r21-reset-20261026/ASSESSMENT_AND_PLAN_2026-10-26.md), [external scan](../r21-reset-20261026/EXTERNAL_2026-10-26.md)) | Agree: byte-exact v2 anchor next; frozen `v2-c32` base; park lean. **Choose `max_time_minutes: 7.0`** (with Google). Add `max_turns: 40` as a separate variant (exit path verified: `agent_runner.py:741–776` grades the diff on turn exhaustion as on timeout). Screen `c32-7m` **against v2**, not c32, and upload it as soon as the anchor returns rather than after the screen. Thinking 2048 is the second lever if `c32-7m` times out | New external facts: single hosted draws of exact v2 by other teams score 0.13–0.15; v2's 0.22 is best of 23; one 0.24 bundle is public and v2-class. So v2's true hosted mean ≈ 0.13–0.16; target = +2 tasks true mean, not a public number. Hosted wall is stochastic (identical zips finish/time out on different days; vLLM start-up 454–1,677 s); a timeout costs a slot, not score | Screen: net solves ≥ 0 vs v2, no loss on the 5 late-edit tasks, total duration ≤ v2 −3%, else park c32. Hosted: `c32-7m` times out twice while v2 finishes → add thinking 2048, don't cut the cap below 7.0 | Received 2026-10-26 (this entry) |
| Additional owner-supplied OpenAI review | Pending | Pending | Pending | Not received here |

Reconciliation rules:

1. Resolve factual differences against the dated API receipt, pinned code and recomputed metadata; append corrections without rewriting old readouts.
2. Require one supported mechanism, one comparator, one finite cost ceiling, and a predicted observation that distinguishes it from noise.
3. Count repeated tasks, distinct tasks and repositories separately. Flagged/incomplete outcomes remain recorded and block complete evidence claims.
4. Do not infer current consensus from two providers' agreement last Saturday, or count shared citations as independent evidence.
5. Choose one next experiment after comparing replies. Preserve the strongest dissent and define what would reverse the choice.
6. This document does not launch testing, uploads, validation or promotion. The owner asked to stop and assess.

Decision record (pending replies): chosen mechanism; strongest objection; candidate/control hashes; expected time saving and solve risk; complete eligible cohort; available resources; stop/advance rule; owner decision to resume work.

26 October, 09:30 MDT factual supplement: [proposal-validation research](PROPOSAL_VALIDATION_RESEARCH.md) and [trace metadata receipt](cap-support-20261026T152626Z.json). Literature supports studying early termination/resource allocation but not an exact Gemma cap. c32's eligible full-panel projection saves 2.78% at 7.5 minutes and remains 3.44% above its same-study v2 active time; its late successful editing-tool responses precede the cutoff. Lean has one successful edit beyond its cutoff. These findings leave the cap provisional. No additional provider review was received and no new consensus is inferred.

## 2026-10-26 ~09:31 MDT — Google + OpenAI Reconciliation Note (Anthropic Pending)

1. **Points of 2-of-3 Agreement (OpenAI + Google):**
   - **Shared facts:** Both `57605562` (`v2-c32`) and `57639992` (`v2-c32-lean`) timed out on the 12-hour hosted wall; `10.89 / 30` weekly Kaggle GPU quota-hours remain; `v2-c32` holds a `20W / 9L / 149T` lead across `178` paired observations (`54` distinct tasks), while `v2-c32-lean` showed `0` net solve lift (`4/14` vs `4/14` clean) and `+0.97%` clean duration vs `v2`.
   - **Next hosted slot (conditional on owner resume):** Submit **byte-exact `ext-budgetaware-v2` (`28` calls / `8.0` min)** to establish our account's baseline finish/timeout and score.
   - **Parent base for next development challenger:** Use **frozen `v2-c32` (`max_tool_calls: 32`, unmodified `v2` prompt)** rather than `v2-c32-lean`. Park `v2-c32-lean`, `9.0m` variants, `ParallelAgent`, and `Cat C` verification-format edits.
   - **Mechanism:** Cap-only per-task time reduction (`max_time_minutes`) on `v2-c32`.

2. **Sprint 1 Patch-Chronology Resolution (`7.5m` vs `7.0m` on `v2-c32`):**
   - Both OpenAI's [cap-support-20261026T152626Z.json](cap-support-20261026T152626Z.json) and Google's [google-trace-forensics-20261026.json](google-trace-forensics-20261026.json) independently verified `last_source_edit_s` across the L4 traces:
     - **At `7.5m` (`382.5s` in `c32_r3`, `337.5s` in `c32_r4`):** **`0 / 13` (`c32_r3`) and `0 / 8` (`c32_r4`) solved `v2-c32` episodes had a source edit after `7.5m`**, because all late-finishing solved episodes spent their final `44s–150s` running verification tests after completing their final patch (`<= 333.53s` on clean tasks). However, `7.5m` clips only **`2.74%–3.09%`** of `v2-c32` agent time (`2.64%–2.90%` of total task duration)—less than half of `v2-c32`'s **`+6.02%`** Full54 L4 duration increase over `v2`.
     - **At `7.0m` (`357.0s` in `c32_r3`, `315.0s` in `c32_r4`):** Clips **`6.75%–7.09%`** of `v2-c32` agent time (`6.50%–6.66%` of total duration)—enough to completely offset `v2-c32`'s `+6.02%` Full54 L4 expansion and bring total runtime below `v2`—while `0 / 12` clean solved `c32_r3` episodes had a late `edit_file`/`write_file` (`1 / 12` if counting `pvlib_1589`'s `python3 -c` write at `360.8s`/`371.5s`, which occurred only after `56` consecutive uncounted ADK parameter-validation error turns consumed `287.3s`).
   - **Remaining choice to lock with Anthropic & Owner:** Whether the single cap-only `v2-c32` screen uses **`max_time_minutes: 7.0`** (Google recommendation: sized to fully offset `+6.02%` Full54 L4 expansion) or **`max_time_minutes: 7.5`** (conservative step: `-2.74%` to `-3.09%` agent time, `0/21` late edits).

## 2026-10-26 (Anthropic session) — three-way reconciliation note

1. **3-of-3 agreement:** the next hosted slot is byte-exact `ext-budgetaware-v2` (author's V10 output zip, SHA-256 `6ff73d104725cc31deadd18787f3f55e5ce534889cec82387e3b280637d34887`, re-hashed 2026-10-26). The next challenger is frozen `v2-c32` with only `max_time_minutes` reduced. `v2-c32-lean`, the 9-minute cap, ParallelAgent and verification-format work stay parked.
2. **2-of-3 on the cap value:** Google and Anthropic choose **7.0** (it offsets c32's +6.0% full54 L4 expansion; patch chronology puts 0–1 of 12 clean solves at risk). OpenAI treats 7.5 as the first diagnostic. Dissent preserved.
3. **Open, owner's call:**
   - **Comparator:** `c32-7m` vs c32 (OpenAI, Google) or vs v2 (Anthropic).
   - **Sequencing:** upload `c32-7m` only after its screen passes (OpenAI, Google), or as soon as the anchor returns, in parallel with the screen (Anthropic).
   - **`max_turns` guard:** Google proposes 38. Anthropic proposes 40 as a separate variant. OpenAI asks for a turn-tail census first.
4. **Fact for every adviser** (from the Anthropic external scan; sources in `../r21-reset-20261026/EXTERNAL_2026-10-26.md` §2.3): other teams' single hosted draws of the exact v2 artifact scored 0.15, ≤0.13 and ≤0.13. Expect the anchor at ≈ 0.13–0.16, not 0.22.

## 2026-10-26 afternoon (Anthropic session) — amendment after independent trace check

Evidence: `../r21-reset-20261026/FRONTIER_2026-10-26.md` (r3 + r4 L4 traces, 70 task pairs; Vertex r1/r2 summary-only). Full reasoning: `../r21-reset-20261026/ASSESSMENT_AND_PLAN_2026-10-26.md` §4b and §10. The Anthropic row above is kept as first written; this note supersedes it where they differ.

1. **Cliff:** our hosted record (budget-fit at 0.925 of v2 bench time finished ×2; v5l ≈ 0.96 timed out) puts the cliff at 0.925–0.96 of v2. The trace agent estimates 15–35% that the v2 anchor finishes; other teams' many completed v2-class scores argue higher. **No c32 variant should be uploaded before the anchor result.**
2. **7.0-min cap on c32, contested:**
   - Truncation of the r3 + r4 traces gives −4.0% time vs v2 [−8.8, +1.0], with solves −1 (rule C, tree frozen) to −4 (rule A, completed by the cap) vs v2.
   - That is materially worse than Google's chronology (≈ 0–3 of c32's solves at risk).
   - The difference is how commands after the last edit are classified. A behavioural screen is required; expectation lowered to ≈ v2 solves at −1% to −4% time.
3. **`max_turns` guard withdrawn:** M = 40 on v2 saves 0.2% of agent time and loses 3–4 solves; on c32 only M ≥ 34 is neutral. Anthropic no longer supports Google's turn guard.
4. **Thinking:** 75% of decode tokens are thought, mostly in segments below 2048, so budgets 2048/3072 save ≤ 6.1% / ≤ 2.3%. A thinking-light screen (budget 1024) becomes the main line **if the anchor times out**.
5. **Unchanged 3-of-3:** anchor first; the cap question is the next test; lean, 9-min cap, ParallelAgent and verification stay parked.

## 2026-10-26 — Decision record (owner decisions, recorded by the Anthropic session)

Combined view of all three reviews: [THREE_MODEL_SYNTHESIS_2026-10-26.md](THREE_MODEL_SYNTHESIS_2026-10-26.md).

- **Chosen mechanism:** time cap on frozen `v2-c32`, `max_time_minutes: 7` (`v2-c32-7m`, archive `12034feb341912684c63cea492ffc29e18d0fd2e3b5f727961ca8ac9eca20b6d`). Harness admission 6/6; kernel check 10/10.
- **Control:** `ext-budgetaware-v2` (author V10 files; hashes in `submissions/ext-budgetaware-v2/SOURCE.md`). The owner chose v2 over c32 as comparator.
- **Hosted:** byte-exact v2 anchor uploaded as 57671612 (archive `6ff73d10…6887`). `c32-7m` is not uploaded until the anchor result and the screen are in.
- **Screen:**
  - Kaggle 4×L4 kernel `raydestar/gemma-c32-7m-swing20-l4` v1, 20 tasks (swing15 + pvlib_1224, pvlib_1589, sqlfluff_2419, sqlfluff_2573, sqlfluff_4753), scale 0.75, 2 arms concurrent.
  - Hard cap 145 min ≈ 5.0 quota-h (owner's choice over a strict 4.5 h); expected ≈ 4.2 h; 10.89 h were left before launch.
- **Advance / park rule** (fixed before results; `eval/dev-loop/20261026-c32-7m/README.md`):
  - **advance:** net solves vs v2 ≥ 0, no paired loss on the 5 v2-stable tasks, and summed agent time ≤ v2 −3%;
  - **park:** net < 0, a stable-task loss, or time > v2;
  - otherwise **inconclusive**; an incomplete panel is also inconclusive.
- **Strongest objection:** truncation puts c32 at 7.0 min at −1 to −4 solves vs v2 (Anthropic rules C/A), against ≈ 0–1 lost by Google's chronology. The screen measures the behaviour directly.
- **`max_turns` guard:** parked (2 of 3 against).

## 2026-10-26 ~10:48 MDT (Antigravity / Google) — Rule C, `max_turns`, and Screen Prediction Reconciliation

Full tables and receipt: [GOOGLE_RECONCILIATION_2026-10-26.md](GOOGLE_RECONCILIATION_2026-10-26.md), [google-reconciliation-20261026.json](google-reconciliation-20261026.json).

1. **Reconciling `7.0m` solves at risk (`c32_r3 + c32_r4`, `20` clean / `21` raw solved `v2-c32` episodes):**
   - Of the `10` solved episodes ending after `7.0m` (`6` in `r3` > `357s`, `4` in `r4` > `315s`), **Rule C loses `7` (`4` in `r3`, `3` in `r4`), putting `c32 (32, 7.0)` at `14` vs `v2 (28, 8.0)` `15` (`-1`)**:
     - **Agreed Safe (`3`):** `r3/marshmallow_1810` (`last_edit_s=302.75s`), `r3/sqlfluff_4834` (`322.00s`), `r4/pvlib_1193` (`194.82s`).
     - **Rule C False Positives -> Safe (`2`):** `r3/pvlib_1193` (`last_edit_s=315.21s`; calls `#21–#23` were `python3 -c` verification checks that all failed with `CommandError`, which `analyze.py:80-85` counted as mutating because `st != 'error'` was omitted for `run_command`) and `r4/sqlfluff_2998` (`last_edit_s=270.94s`; calls `#18–#20` were `CommandError` CLI `--dialect` invocations and `#21–#23` were non-writing `python3 -c` checks).
     - **Agreed At Risk (`3` clean / `4` raw):** `r3/pvlib_1589` (`python3 -c` file writes at `360.81s`/`371.45s` after `56` ADK error turns), `r4/marshmallow_1810` (`edit_file` at `329.97s`), `r4/pvlib_1154` (`edit_file` at `315.64s`, `+0.64s` past cutoff), plus exposure-flagged `r3/marshmallow_1524` (`write_file` at `363.58s`/`371.68s`).
     - **Genuinely Unknown (`1`):** `r3/pydicom_965` (`last_edit_s=333.53s`; call `#31` at `362.60s` runs `python <path>` before `git diff` and `submit_patch`).
   - **Reconciled count (`20` clean / `21` raw solved):** **`16` Safe, `3` At Risk (`4` raw), `1` Genuinely Unknown** (pooled `+1` to `+2` vs `v2(28, 8.0)`).
2. **Reconciling `max_turns` (`M = 38` vs `M = 40`):**
   - Our earlier count (`0` normal solves clipped at `38`) excluded solved episodes with `11–56` uncounted ADK `missing old_string` error turns; Anthropic counted all `134` solved `v2` episodes (`475` traced) and `21` solved `c32` episodes as executed (`M=40` loses `3` `v2` solves under Rule C / `4` under Rule B: `v2fast6/marshmallow_1524`, `v2act_r2/marshmallow_1524`, `twophase/sqlfluff_4753`, plus `c32_r3/sqlfluff_2419` under Rule B; `M=38` also loses `locator/marshmallow_1524` and `v2act_r2/pvlib_1589`, plus `c32_r3/pvlib_1589`, `c32_r3/marshmallow_1524`, `c32_r3/pvlib_1154` on `c32`).
   - **Anthropic's count is right for evaluating a hard `max_turns` cap:** in all affected episodes, the ADK error loop happened *mid-episode* before the final fix, and the agent recovered on turns `38–69`. Concur with parking `max_turns`.
3. **Locked Pre-Result Prediction for `c32-7m` vs `v2` (`20`-task screen):**
   - **Net solves:** **`+1`** (central range `0` to `+1`); **Summed agent-time change:** **`-4.0%`** (central range `-1.5%` to `-6.5%`; `c32_r3` panel-20 was `-1.08%`, `c32_r4` `swing15` was `-12.46%`); **Verdict:** **`ADVANCE`** (`~45%` `ADVANCE` / `~30%` `INCONCLUSIVE` if the 5 fast `v2`-stable tasks dilute time saving into `(-3%, 0]` / `~25%` `PARK`).


## 2026-10-26 — Codex CPU-only reconciliation

Evidence: [CODEX_RECONCILIATION_2026-10-26.md](CODEX_RECONCILIATION_2026-10-26.md), [JSON receipt](CODEX_RECONCILIATION_2026-10-26.json), and [prediction frozen at 10:40:25 MDT](CODEX_RECONCILIATION_PREDICTION_2026-10-26.json). Independent arithmetic on the existing sanitized structural extract; no raw patch, thought or test-output inspection, inference, bundle changes, uploads, or current-kernel/result access.

- Cancellation/non-agent accounting: all 278 historical episode durations reconcile as observed span + silent pre-deadline time + residual. The 2,886.10 seconds of silent pre-deadline time are agent-budget time, not measured cancellation latency. Actual post-deadline cancellation remains inseparable from setup/validation/cleanup; the report gives accounting bounds rather than fabricated point estimates.
- With overhead fixed, 100% of saved agent seconds reaches total duration, but only about 92–96% of the percentage reduction. c32 7m projects to −6.50%/−6.66% total duration against its own 8m parent in r3/r4. Against v2, r3 is only −0.87% (−0.67% sensitivity), so a hosted margin is not established.
- Anthropic's agent-only bracket reproduces as (0.9251, 0.9579]. Including each run's residual shifts the conditional total-duration bracket to (0.9540, 0.9959], or (0.9613, 1.0040] with existing exclusions. This weakens the narrow hosted-cliff claim; task bootstrap uncertainty, unequal original caps and scorer/runtime differences prevent identifying the true cliff. Local total duration also includes verification, which the earlier official-source review says is outside the hosted 12-hour generation clock.
- Nine late successful c32 observations, seven distinct tasks: no cutoff/final tree fingerprint pair is available in the inspected metadata. Final sizes do not prove earlier-tree equality or difference. This research gate remains unknown.
- Result-blind screen prediction, unchanged: **net 0 solves, summed agent time −5%, no stable-task paired losses → ADVANCE**, conditional on a complete evaluable 20-pair panel. Low confidence; this is a predicted rule verdict, not an upload or promotion decision. The running screen was neither touched nor awaited.

## 2026-10-26 ~11:15 MDT (Anthropic) — corrections accepted

Anthropic accepts Google's two rule C false positives: c32-7m projects +1 to +2 vs v2, not −1 to −4. It also accepts Codex's total-duration cliff accounting: (0.954, 0.996]; the 15–35% v2-completion estimate and the ≤ 0.92 target are withdrawn. Combined view: [THREE_MODEL_SYNTHESIS_2026-10-26.md](THREE_MODEL_SYNTHESIS_2026-10-26.md) §7. All three locked their screen predictions before the result.

## 2026-10-26 ~12:45 MDT — c32-7m screen result (recorded by the Anthropic session)

**ADVANCE** under the pre-set rule:
- v2 12 vs c32-7m 12 on 20 tasks (5W / 5L, net 0), no stable-task loss;
- agent time −6.96%, total duration −8.54%;
- 40/40 rows, 0 flags, delivered scale ≈ 0.596, 4.11 quota-h.

Predicted (net / time / verdict): Google +1 / −4.0% / ADVANCE; OpenAI 0 / −5.0% / ADVANCE; Anthropic 0 / −3% / INCONCLUSIVE. **OpenAI was closest.**

Reading: a wall fix at equal solves on this panel, not a demonstrated score gain. Three of the five late-edit tasks were c32-7m losses. Readout: `eval/dev-loop/20261026-c32-7m/README.md`.


## 2026-10-27 — Codex CPU-only reconciliation and forecast audit

Evidence: [today's report](CODEX_RECONCILIATION_2026-10-27.md), [JSON receipt](CODEX_RECONCILIATION_2026-10-27.json), [08:36 MDT hosted metadata](hosted-metadata-20261027T143627Z.json), and [Friday A forecast](CODEX_RECONCILIATION_PREDICTION_2026-10-27.json). Yesterday's report, receipt and forecast are preserved. No other review text was edited.

- Independent metadata recomputation matches the c32-7m screen: 40/40 rows, 12/20 each, 5W/5L/10T, zero stable-task losses and flags; ADVANCE. The prior net 0 / -5% / ADVANCE forecast matched net and verdict, with actual agent time -6.963%.
- Total task duration fell 537.77 seconds (-8.545%): 386.47 seconds of accounted agent time and 151.30 of residual overhead. Only 71.87% of the observed saving is agent time; fixed residual would imply -6.141% total duration. Exact post-deadline cancellation/setup/validation decomposition remains unidentified. No new cutoff-tree fingerprint evidence resolves yesterday's nine late successes.
- Anchor 57671612 is still PENDING at 08:36 MDT, with no score or error. GPU quota 6.7803/30 hours remains; reset Friday 30 Oct 18:00 MDT. Historical conditional cliff scenarios remain (0.9540, 0.9959], sensitivity (0.9613, 1.0040]; the new swing20 ratio 0.91455 is not a matched hosted-clearance proof.
- Keep A first, then the already chosen anchor-dependent branch. New result-blind option-A forecast: net -1, agent time -6%, no stable-task loss => INCONCLUSIVE, low confidence. It is recorded before any Friday result and does not change the rule.
- Repair confirmation evidence checks before trusting the staged readout: it infers expected task IDs from returned rows, can label one run CONFIRMED while dropping an incomplete second run, and does not make evaluator flags block that label. A synthetic CPU probe also returns WALL-SAFE EQUIVALENT for equal solves at +10% duration. [Probe](confirmation-readout-probe-20261027.json). Process code remains unchanged; thresholds are not relaxed.
- Confirmation-branch expected cost is about 26.1 quota-hours, but declared session caps imply 31.5 hours against a 30-hour weekly allowance. Preserve full panels and incomplete attempts; do not treat expected cost as guaranteed coverage.

This is an adviser reconciliation, not a new three-provider consensus or promotion decision. No inference, GPU operations, Docker, uploads, bundle edits or job waits occurred.


## 2026-10-27 — Google (Antigravity) CPU-only trace forensics, thinking-budget audit, and sprint plan

Evidence: [Google 2026-10-27 assessment](../strategy-reset-20261027/GOOGLE_ASSESSMENT_2026-10-27.md), [forensic validation receipt](../strategy-reset-20261027/google-validation-20261027.json), [locked result-blind predictions](../strategy-reset-20261027/GOOGLE_PREDICTION_2026-10-27.json), and [08:52 MDT hosted metadata](../strategy-reset-20261027/hosted-metadata-20261027T145242Z.json). All prior review text is preserved untouched.

- **Why `v2-c32-7m` tied `v2` (`12/20` vs `12/20`, `5W/5L`, `-6.96%` agent time, `-8.54%` duration, `ADVANCE`):** Across all `12` solved `c32-7m` episodes, **`0 / 12` performed a source edit on calls `29–32`** (only `sqlfluff_2998` and `pydicom_965` even executed calls `29–32`, after editing on calls `27` and `28`). Lowering `max_time_minutes: 8 -> 7` (`360s -> 315s`) cut off the `315s–360s` window where `v2` completed its winning edits on `pvlib_1193` (`357.6s`), `marshmallow_1810` (`349.8s`), and `pvlib_1707` (`321.2s`), **quintupling Category A empty-patch failures (`patch_chars == 0`) from `1/20` (`v2`) to `5/20` (`c32-7m`)** (`pvlib_1154`, `pvlib_1165`, `pvlib_1193`, `pvlib_1707`, `sqlfluff_4834`). Meanwhile, `4` of `c32-7m`'s `5` wins finished in `6, 8, 23, and 27` calls because `v2` suffered `30` uncounted ADK `missing old_string` error turns across `4` episodes (`10` on `pydicom_1000` vs `0` in `c32-7m`) and `3,876–3,998` thought-token single-turn stalls on `pvlib_1606` and `sqlfluff_2573`.
- **The invisible killed in-flight LLM turn at `time_cap`:** Across **`150 / 151` (`99.3%`)** historical time-capped `v2` episodes, **`22 / 23` (`95.7%`)** time-capped `c32` episodes, and **`10 / 10` (`100%`)** time-capped episodes in yesterday's screen, `last_step_has_obs == True` — they died waiting on an **in-flight vLLM generation / compaction turn** (not a tool call) that was cancelled at `time_cap` and never written to `trace.json`. `vllm:generation_tokens_total` proves vLLM spent the final **`89.9s`** on `pvlib_1154` (`c32-7m`), **`51.4s`** on `pvlib_1707` (`c32-7m`), **`112.8s`** on `pvlib_1606` (`v2`), and **`97.7s`** on `pvlib_1165` (`v2`) decoding `3,000–4,900` tokens in-flight before session timeout killed the episode.
- **`thinking_budget: 1024` episode-level denominator illusion vs rescue upside:** While `B=1024` clips only `5.3%` of `v2` calls (`4.2%` of `c32` calls), episodes average `~25` calls and concentrate deep reasoning into `1–2` pre-edit synthesis turns (Turns `6–15`). Consequently, `B=1024` clips pre-edit thoughts on **`79 / 134` (`59.0%`) of solved `v2` episodes**, **`11 / 21` (`52.4%`) of solved `c32` episodes**, and **`9 / 12` (`75.0%`) of yesterday's solved screen episodes** (vs `30.6%` / `19.0%` at `B=2048` and `42.5%` / `33.3%` at `B=1536`). However, capping single-turn thinking decode at `~32.5s` (`1024` tokens) instead of `~130.2s` (`4096` tokens) directly eliminates the `90–130s` single-turn stalls that killed `v2` and `c32-7m` in flight.
- **Locked result-blind predictions ([`GOOGLE_PREDICTION_2026-10-27.json`](../strategy-reset-20261027/GOOGLE_PREDICTION_2026-10-27.json)):**
  - **Option A (`v2-k1024` vs `v2` on `swing20`):** net solves **`0`** (range `-2` to `+2`), `0` stable-task losses, summed agent time **`-8.5%`** (range `-11.5%` to `-5.5%`) $\rightarrow$ **`ADVANCE`** (borderline `INCONCLUSIVE` if net is `-1`).
  - **Option B (`v2-c32-7m-k1024` vs `v2-c32-7m` on `swing20`):** net solves **`+1`** (range `-1` to `+3`, rescuing empty-patch timeouts on `pvlib_1707`/`pvlib_1154`), `0` stable-task losses, summed agent time **`-7.5%`**, chained duration ratio vs `v2` **`0.846 <= 0.95`** $\rightarrow$ **`ADVANCE`**.
- **Critical schedule/quota optimization — spend `~4.0h` of this week's expiring `6.78h` GPU quota TODAY:** Kaggle's weekly `30.0h` GPU quota resets `Fri 30 Oct 18:00 MDT` (`2026-10-31 00:00 UTC`) and **does not roll over**. Leaving **`6.7803` hours** unused until Friday wastes a full `swing20` screen (`4.11h` measured yesterday; `5.05h` at the `145m` hard cap) AND causes Friday's `optA + 2x confirm-full54` branch (`31.5h` declared caps) to overflow next week's `30.0h` cap. Running `optA` (or `optB` if `57671612` times out first) **today** uses expiring quota for free, delivers the `k1024` readout **3 days early**, and leaves Friday's full `30.0h` for `2x confirm-full54` (`22.8h` expected / `26.5h` cap). Also concur with Codex on repairing `readout_friday.py` before any confirmation run is evaluated.


## 2026-10-27 — option A result (Anthropic)

**v2-k1024 vs v2 on swing20: PARK.**
- Net −1, with a stable-task loss (sqlfluff_2573).
- Agent time −0.75%; completion tokens unchanged; 7% more steps.

| Locked prediction (net / time / verdict) | |
|---|---|
| Codex | −1 / −6% / INCONCLUSIVE |
| Google | 0 / −8.5% / ADVANCE |
| Anthropic | −1 / −8% / INCONCLUSIVE |
| **Result** | **−1 / −0.75% / PARK** |

- Codex and Anthropic had the net right; nobody had the time or the verdict right.
- The shared error: per-call thinking savings were treated as episode-time savings. With call and time limits fixed, the agent spent the saved time on more turns.
- Evidence: [Friday runbook, optA result](../../eval/dev-loop/20261030-friday/README.md).


## 2026-10-27 — the edit-failure lead, checked on real traces (Anthropic)

[`edit_failure_check.py`](../strategy-reset-20261027/edit_failure_check.py) → [`.json`](../strategy-reset-20261027/edit_failure_check.json). It counts every traced v2 episode in `runs_extract.json` (415 episodes, 11 runs), using metadata only.

| v2 episodes | n | Solved | Mean failed edits | Mean s on failed edits |
|---|---:|---:|---:|---:|
| Edited, no failed edit | 276 | 31.2% | 0 | 0 |
| ≥ 1 failed edit (ADK rejection or FileEditError) | 72 | 36.1% | 4.7 | 48 |
| ≥ 3 consecutive failed edits | 26 | 46.2% | 10.9 | 89 |

- Failed edits are common: 17% of episodes, 285 uncounted ADK rejections in all.
- They do not predict failure: affected episodes solve at least as often as clean ones.
- Across all episodes they cost about 8 s each, roughly 3% of agent time.
- So a fix is at best a small time lever. Single cases exist, such as pydicom_1000 on 26 Oct.

**A pasted external report** (owner-supplied, 27 Oct, provider not named; it claims 13/54 affected, 7.7% vs 41.5% solve rate, +2.5 solves from a fix, and c32-8m-k1024 at 0.812 of v2) **is not evidence:**
- The files it says it wrote (`report-20261027.md`, `receipt.json`, a CONSENSUS addendum) do not exist.
- It gets the bundle wrong: it says v2 has 45 calls / 10 min / 2048 thinking (actual: 28 / 8 / 4096), it names files the bundle does not have, and it describes a "4.5-minute gate" that c32-7m does not have.
- Its −14.2% k1024 time saving is refuted by option A (−0.75%).
- Its edit-loop numbers do not match the table above.

## 2026-10-27 — v2 anchor result and the c32-7m upload (Anthropic)

- **Anchor 57671612** (byte-exact v2): COMPLETE, public **0.18**, no runtime error, about 27 h from upload to result including queueing.
- **Against the predictions:**
  - Expected score 0.13–0.16 (Anthropic external scan, §4 of the reconciliation note above): **too low**. Our draw is the best of the four known single draws of exact v2 (0.18, 0.15, ≤0.13, ≤0.13). v2's true hosted mean is plausibly ≈ 0.14–0.18, still well below the author's best-of-23 0.22.
  - Chance that v2 finishes the wall, 15–35% (Anthropic trace agent, amendment §1): it **finished**.
  - The cliff bracket 0.925–0.96 of v2 bench time is contradicted by this draw, since v2 itself is 1.00. Treat the hosted wall as stochastic, as the 26 Oct scan said: one finish doesn't make v2 safe, and v5l's timeout at ≈ 0.96 doesn't make 0.96 unsafe.
- **Upload:** the owner's 26 Oct approval held on two conditions (screen ADVANCE; anchor finishes). Both were met, so `v2-c32-7m` (`12034feb…`) went out once as **57711443**. Pending.
- **Unchanged:** Friday runs the full54 confirmation ×2 (decided for both anchor branches), then the v24 time/wall check.
