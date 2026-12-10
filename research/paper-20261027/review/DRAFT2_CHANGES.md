# Draft 2: what changed, and why (6 Nov 2026, Claude)

Owner, 5 Nov: "Yes, start draft 2". This file lists every change from draft 1 (`f992be9a`) to draft 2 against the two reviews, plus one line for each finding that draft 2 does not take up.

Codes:
- **V1–V16:** the merged MUST list in [`VERIFIED_2026-11-04.md`](VERIFIED_2026-11-04.md).
- **A-:** findings in [`CLAUDE_ARGUMENTS_REVIEW_DRAFT1.md`](CLAUDE_ARGUMENTS_REVIEW_DRAFT1.md).
- **N-:** findings in [`CLAUDE_NUMBERS_REVIEW_DRAFT1.md`](CLAUDE_NUMBERS_REVIEW_DRAFT1.md).

Section numbers below are draft 2's.

## Length

`word_count_draft2.py` counts from the title to the References, with tables and captions included and image links and markers removed. Draft 2 comes to:
- **2,848 whitespace tokens**, under the 2,850 target;
- 2,654 word-like tokens.

Draft 1, on the same basis, was 3,254 whitespace tokens (2,953 word-like).

Not counted:
- the 16 references, which the host excludes (paper forum 749546);
- five ⟦UPDATE⟧ markers, which will add about 20 tokens when they resolve.

What paid for the new Abstract, Introduction, Related work and fixes:
- Draft 1's §8 "Smaller notes" (edit failures and forecasts) is gone.
- The static-ban rows of the instruction table now appear only in Figure 4.
- The power table lost its SD column and its ×8 row; Figure 2 still shows eight pairs.
- Six variant rows were merged into three.
- Captions and every section were tightened.

## New facts in draft 2 (not from the reviews)

- **c32 hosted is 0 for 6.**
  - 57989033 and 58014768 timed out; 58039248, the seventh attempt, is pending.
  - `figures.py` now has c32 `hosted_attempts` 6, and Figures 3–5 were re-rendered.
  - Figures 1–2 came out byte-identical, so the re-render changed only what was edited.
- **Leaderboard on 6 Nov** (Kaggle CLI): Yurnero 0.29, then nine teams at 0.24, and none at 0.26 or 0.28 (15–16/58).
- **Tail ratios under all six model settings** (new `tail_shape_check.py`). The ratio is teams at 15–16 per team at 17 or above, for a lucky v2-class team with 18 entries.

  | Draws used | Heterogeneous, τ 0 / 0.25 / 0.5 | Homogeneous, τ 0 / 0.25 / 0.5 |
  |---|---|---|
  | All four | 25.1 / 13.8 / 4.9 | 4.7 / 3.6 / 2.0 |
  | Without the incident-window draws | 10.5 / 5.8 / 1.8 | 1.8 / 1.3 / **0.6** |

  - The arguments review's tail argument therefore does not hold in every setting. Homogeneous rates at τ 0.5, without the incident draws, reverse it (0.6 to 1).
  - §5 now claims it only for settings that keep §4's per-task differences, where the ratio runs from 25 to 1.8. Homogeneous settings contradict §4's data (33 tasks never solved, 4 always solved).
- **Kumar's post (753524), read in full.** It says two runs of one agent differ by about 2.5–3 tasks (one SD), and uses the board's top to bound that noise. The review's "~2 tasks per 58" was a paraphrase, so §2 now gives the post's own numbers.
- **All 16 references checked against their own pages on 6 Nov:**
  - [1]–[5] and [8]–[13], [15] by a web-fetch subagent;
  - [6], [7], [14] and [16] in the built-in browser.

  Two titles were corrected:
  - [6] is "Check your agent config locally before you submit".
  - [16] is "Gemma 4 | Budget - Aware Coding Agent v2", by Igor Zharov.

## The 16 MUST items

| # | Finding | Draft 2 |
|---|---|---|
| V1 | Required sections missing (A-M1) | Subtitle added. Summary → **Abstract**; §1 → **Introduction**; new **§2 Related work**; 16 numbered references |
| V2 | Over the limit if tables count (N-S13) | 2,848 including tables and captions |
| V3 | "Most runs on 4×L4" (N-M1, A-M11) | §3: "Six of the 18 main runs (358 of 1,732 episodes) and every run since 30 Oct used Kaggle's 4×L4" |
| V4 | Adapter sentence mixes two adapters (N-M2, A-M10) | §7 and §8 name one v2 adapter: −5 over two pairs; 82 vs 66 capped episodes; about 12% fewer calls. They also give its bench serving flags (20% toll) and its time scale 20% tighter than intended. The older-base adapter is stated separately (+1). New: "No adapter has been tested on tasks at the scorer's flags." The Abstract no longer says adapters are closed |
| V5 | Only the 31B allowed (A-M2) | §1: "one of four Gemma 4 QAT variants; we used the 31B" |
| V6 | Private is a fresh run (A-M3, N-S1) | §1: "the other ~62 of the same run" |
| V7 | Summary finding 2 contradicts §4 (A-M4) | Abstract 2 is dated to 26 Oct and names the 0.29 as not fitting luck. The "0.21 explains the top" sentence is gone |
| V8 | 0.29 multiplicity (A-M5) | §5: 0.1% per team, 0.41 for some team among 306, then the tail argument |
| V9 | Cosmorin draws inside the incident window (A-M6, N-S12) | §5 Inputs say the two draws came during the staff-acknowledged incident. §5 gives the mean without them (10.0/58, 0.173). §9 says "0.15–0.17 hosted". The Figure 5 caption names all five v2 finishes |
| V10 | "Follows static prohibitions" (A-M7, N-C13) | Abstract 3 and §6 rewritten. The table now holds only lines with a same-run control, plus call 12; the v2-act `python -c` ban is added (103/148 vs 107/148). New habit caveat: graph tools got 0 calls when recommended (8/8). The shell-only case is framed as a fallback to habit |
| V11 | c32 rests on run 2 (A-M8) | Abstract 4: "resting on one run". §7: without the +8, +4 (p = 0.27) |
| V12 | Time-cut mechanism contradicted (A-M9) | §8 gives the outcome odds (0.03 if all of the gain was kept, 0.11 if half) and says "Why is open", citing 0 late last edits. The late-wins sentence is gone |
| V13 | "Fifth paired full54" (N-M3) | §7: "(the fourth a 16-task screen)" |
| V14 | Readout fields incomplete (N-M4) | §3 adds command category and masked skeleton, and the pattern match for one variant |
| V15 | Figure 5's v2 finishes (N-M5) | Caption: "ours, three draws on two other accounts (two during the scorer incident) and the author's 0.22". The `figures.py` comment says the same |
| V16 | 8,498 uses a fitted rule (N-S2) | §6: "using one rule calibrated on them (7,602 without it)" |

## Arguments review: SHOULD and COULD

| # | Draft 2 |
|---|---|
| A-S1 Ramp wording, BATS contrary | §2 "Budgets in prompts". "At a much larger scale" is gone |
| A-S2 746250 caveats; 752671 for "faster" | §8 cites [6] for 3× faster and [14] for 23 vs 48 as a "single run". The 60-minute cap and 50 calls were cut for length; [14] carries them |
| A-S3 relabel 25/54 | Moot: the stated-budget row (no same-run control) was dropped |
| A-S4 shared v2 arms | §7: "Five of the negative nets come from three runs whose v2 arm scored 14". The "local optimum" claim is dropped |
| A-S5 sign count; mechanism; confound | "Positive in 3 of 4" and "has a mechanism" are dropped. The warning moving from call 18 to 22 is named as a confound. **Not added:** the run 1 vs run 2 split on calls 29–32 (length) |
| A-S6 bench time does not order outcomes | §8 "The cliff" |
| A-S7 late wins | Dropped; 0 of 548 added |
| A-S8 "conservative"; quota | §4: "consistent" (interval 1.1–3.1). Abstract: "about a week of Kaggle's GPU quota". §4: "up to 14 of Kaggle's 30 weekly GPU-hours" |
| A-S9 "every real improvement" | Dropped; §4 says "A +2/54 gain is worth about 0.03" |
| A-S10 attachment plan | **Deferred to the owner.** Draft 1's attachment sentence is out of the body until the owner decides what to attach (open items) |
| A-S11 hosted AI tools (755542) | The forecasting paragraph that named Codex and Gemini is gone. Whether the writeup states AI assistance is now an owner item |
| A-S12 concurrent forum work | [7] and [14] cited in §2. **Not added:** 746250's 25 vs 50 calls (−14 of 129) and the 753524 reply's null cap-raise replay. Both bear on the call lever, one each way, at about 25 words; candidates for draft 3 if words free up |
| A-S13 board over-prediction | §5: "the model bounds luck from above" |
| A-S14 private-half wording | §5 Reading |
| A-S15 author's entries | §5: "the author's 23 development entries", stated as consistency only |
| A-C1 context-composition facts | **Not added** (length). Strongest candidate for draft 3 under Quality |
| A-C2 coin-flip panel efficiency | §4: "about a full54 pair's power at 37% of the compute" |
| A-C3 locked predictions table | **Not added**; the forecasts paragraph was dropped (A-C8) |
| A-C4 P(≤) column | **Not added.** The text no longer claims harm, so a harm p-value is not needed |
| A-C5 why 13 ids are excluded | The exclusion sentence is dropped: none of the 13 ids is in any panel (N-S4) |
| A-C6 cite v2's source and the harness | v2 cited [16]. **Not added:** a harness citation; we have no public reference for `adk_submission` beyond the competition pages |
| A-C7 Best New Resource | Owner item, unchanged |
| A-C8 drop forecasts | Done |
| A-C9 "call and time caps" | Abstract 3 |
| A-C10 wall includes sandbox setup | §1 |

## Numbers review: SHOULD and COULD

| # | Draft 2 |
|---|---|
| N-S3 25/54 label | Moot (row dropped) |
| N-S4 exclusion wording | Sentence dropped |
| N-S5 −0.75% vs 1–3% | Moot: §8 gives 0.9–2.7%, and the forecast paragraph with −0.75% is gone |
| N-S6 "three forecasters before each run" | Moot (dropped) |
| N-S7 sub-agent controls | §7: "−6 (−5 against v2's copy)" |
| N-S8 "±6–7%" ambiguous | §8: "a 95% half-width of 4–7%" |
| N-S9 Figure 4 units | Caption and figure subtitle say file writes for the shell-only group |
| N-S10 copies' source | Sources table §4 → `c1_power.json` `identical_arm_pairs` |
| N-S11 hosted outcomes' source | Sources table §8 → STATUS entries; the receipts record uploads only |
| N-C1 +0.03 source | Sources table §4 → numbers review H§8 |
| N-C2 tenth v2 run (10/54) | **Not added.** The power model was fitted on nine runs, and the text says "nine". Re-fitting on ten is draft-3 work |
| N-C3 536 from traced episodes | §6: "536 over-cap calls in traced episodes" |
| N-C4 "5–7% slower" | Moot (sentence cut) |
| N-C5 17–24% edit failures | Moot (draft 1's §8 cut) |
| N-C6 "one change to v2" | Table header is now "Variant"; §1 says "Most experiments change one thing"; the fast6 row lists three of its four changes (its prompt edit only restates the minutes) |
| N-C7 15- and 16-task panels | §3: "Screens of 15–23 tasks … mostly v2's coin-flip tasks" |
| N-C8 "five weeks" | Dropped; the Abstract gives the episode count only |
| N-C9 80-turn limit untested | Abstract 3 says "call and time caps" |
| N-C10 Figure 3 title | Retitled "The 26 Oct top needed no agent better than v2-class" |
| N-C11 Figure 2's 20% vs the Summary's 64% | **Not linked** (length). §4 gives the 5% rule (table) and the +3 rule (text) side by side |
| N-C12 Figure 5 mixes metrics | **Not changed** (length). The caption says "point or range" |
| N-C13 graph tools habit | V10 |
| N-C14 0.1% is the low end; settings fit equally | §5 says "the main model gives 0.1%", and the tail argument is stated across settings. The equal fits themselves are not stated (length) |
| N-C15 v2-rft at time scale 0.49 | §8: "a time scale 20% tighter than intended" |
| N-C16 bf runs have no v2 arm | §3: "Most experiments run v2 and a variant" |

## Also changed

- **Figure 4** is retitled "How often the agent followed each line of its own prompt". The old title, "follows bans, not bookkeeping", was the claim V10 retracts.
- **Kirchner [6]:** the "3× faster" now cites the post that measured it (n = 12).
- **The c32 table row** reads 5 runs, +12 (`c32_pooled.json`), not 4 runs, +11.

## Still open

These are listed in the draft's open items:
- ~~F2 run 2~~ (done 7 Nov; see below);
- ~~shell-only pair 2~~ (done 7 Nov; see below);
- the final hosted c32 count (0 for 8 on 7 Nov; the queue uploads c32 daily, so the count is set at submission);
- the 0.29's author;
- the owner's decisions.

Optionally, Codex and Google can review draft 2.

## 7 Nov: F2 run 2 folded in

Run 2 netted +4 (c32 12, v2 8), so F2 pooled to +5: CONFIRMED under the 29 Oct rule (`eval/dev-loop/20261030-friday/README.md`, `readout-confirm-c32.json`).

| Where | Before | After |
|---|---|---|
| Abstract 4 | +12 over five paired runs, p = 0.03, resting on one run; marker "F2 run 2; eighth hosted attempt" | +16 over six, p = 0.01, half from one run; marker "eighth hosted attempt" |
| §7 table, c32 row | 5 / +12 / 0.03 | 6 / +16 / 0.01 (`c32_pooled.json`: P 0.013, null SD 6.93) |
| §7 "What the table says" | p = 0.03 among fifteen is about chance; five runs; without the +8, +4 (p = 0.27) | Chance gives one p = 0.01 among fifteen about one time in six (1 − 0.987^15 = 0.18); six runs; dropping the +8 leaves +8 (p = 0.117, check A); the confirmation passed at +5, which no effect reaches 13.5% of the time (null SD 4.08); v2's arm scored 10 and 8 against a mean of 12.2 |
| §8 time cuts | 0.03 if all kept, 0.11 if half | 0.02 and 0.10 (check B; the c32 shift rose to +2.79 per full54) |

To hold the body at 2,850, three cuts that drop no finding: "(v2's mean is 12.2)" moved into the confirmation sentence; the thinking-cap sentence drops "completion tokens moved −5% to 0%" (agent time −0.9 to −2.7% stays); §8 drops "perhaps through overhead the bench does not see" (speculation). Body: **2,848** whitespace tokens, 2,654 word-like.

The §8 bench-time range for c32 (1.00–1.03, from FRONTIER) is unchanged; F2's pooled duration ratio, 1.0016, falls inside it.

## 7 Nov: shell-only pair 2 folded in

Pair 2 netted −5 (v2 15, shell-only 10), so the shell-only screen pooled to −5: PARK, and NOT A DONOR at duration 1.008 (`eval/dev-loop/20261030-friday/readout-info23-v2-shell.json`).

| Where | Before | After |
|---|---|---|
| §6 "A ban against a habit" | one pair: 33 of 43 writes `python -c`, none a heredoc; v2 2 of 53 | two pairs: 60 of 74 `python -c`, none a Python heredoc ("Python" added: 8 writes were `cat` heredocs or redirects); v2 5 of 107 (`edit-shape-pair1.json`, `edit-shape-pair2.json`) |
| §7 "Later results" | 0 on its first pair, marker | −5 over two 23-task pairs (0, −5) |
| Figure 4 | shell-only group from pair 1 (10/43, 0/43) | both pairs (14/74, 0/74); `figures.py` sums the two JSONs; Figures 1–3 and 5 re-rendered byte-identical |
| Marker legend | F2 run 2 / shell-only pair 2 / hosted | hosted results only |

Body: **2,850** whitespace tokens. One marker remains: the eighth hosted c32 attempt (Abstract 4 and the §8 table).

## 7 Nov: eighth hosted attempt and line-range reads folded in

Hosted 58072886 (c32 repeat 7) exceeded the runtime: c32 is 0 for 8. v2-reads60 (v2 plus one prompt line: every `read_file` names `start_line` and `end_line`, at most 60 lines) pooled +6 over two 23-task pairs (+2, +4): ADVANCE under the 1 Nov rule (`eval/dev-loop/20261030-friday/README.md`, `readout-info23-v2-reads60.json`). That made two draft claims false: Abstract 4 and the §7 title ("only one positive estimate"), and §6's "no same-run comparison shows a measurable difference".

| Where | Before | After |
|---|---|---|
| Abstract, first paragraph | 2,302 episodes | 2,548: the later runs had not been updated for F2 run 2 (108) or shell-only pair 2 (46); line-range pairs add 92. All traced (trace files counted) |
| Abstract 3 | four same-run comparisons, no measurable difference | six; one prompt line halved what it banned, the rest did nothing measurable |
| Abstract 4 | only more tool calls positive; seven hosted attempts; marker "eighth hosted attempt" | two positive estimates: more tool calls and line-range file reads (+6 on two small screens, unconfirmed); eight attempts; marker "count at submission" |
| §3 Scale | four later runs, 246 traced | eight later runs, 492 traced |
| §6 table | five rows | adds "Give `read_file` a line range (calls)" 371/417 vs 319/408, and "Read at most 60 lines (ranged calls)" 325/371 vs 272/319. Per call, because the readout counts calls; ranged = calls − open-ended |
| §6 "What it shows" | no same-run comparison shows a measurable difference | only the line-range rule shows a difference, halving open-ended reads without ending them; "Two of those cues" became "Two of the other cues" |
| Figure 4 caption | each prompt line | each per-episode prompt line (the two new rows are per call and not in the figure) |
| §7 title | one positive estimate | two positive estimates |
| §7 Later results | (none) | line-range file reads +6 (+2, +4), all from three pydicom tasks won twice |
| §7 table sentence | No other variant estimates above +1 | No other variant in the table … |
| §8 table, Figure 5 | seven times, marker | eight times, marker "count at submission"; `figures.py` c32 `hosted_attempts` 8; Figures 1–4 re-rendered byte-identical |
| Marker legend | a pending hosted result | later hosted results (the queue uploads c32 each day) |

**Cuts to hold the body at 2,850.** None drops a finding; each removes a repeat:
- §1 "Contributions" paragraph: it restates Abstract items 1–4, and §2 already says what we add.
- §1 "Most experiments change one thing in v2 and compare with it" (§3 Paired arms says it).
- §5 "The tail's shape says more." (connective).
- §5 Inputs: "posted … acknowledged by staff" became "staff acknowledged".
- §6 "(7,602 without it)" (still in the sources table, row 6).
- §7 Later results "32 calls with a 7.5-minute cap: −3 over two 23-task pairs" (§8 states it) and "serving in section 8".
- §8 "hosted, a run past 12 hours scores nothing" (§1 Scoring says it).
- Abstract closing "The lessons apply to" became "Lessons for".

Body: **2,850** whitespace tokens, 2,643 word-like.

**For the owner's read:**
- The +6 is two 23-task screens with no full54 confirmation. A sign test on the 14 split tasks gives P 0.09, and by task it is 7 up and 4 down.
- The full54 confirmation can only run after the 14 Nov reset, after the paper deadline. The paper says "unconfirmed".
- The §6 change also bears on the paper's thesis ("enforce rather than ask"). A prompt line did move behaviour, but only halfway: the model still made 11% open-ended reads under "Never". Its 60-line limit was followed no better than in the paired v2 arm, which had no such limit (88% against 85%). Read that way the line supports the thesis, but the Abstract now says one line did something.
