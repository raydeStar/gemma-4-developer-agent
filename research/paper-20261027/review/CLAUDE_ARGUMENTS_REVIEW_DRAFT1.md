# Referee report on PAPER_DRAFT.md: arguments, rules and outside citations (Claude, 4 Nov 2026)

- **What was reviewed:** `research/paper-20261027/PAPER_DRAFT.md` at commit **f992be9a**. The working file is identical: `git diff --stat f992be9a -- research/paper-20261027/PAPER_DRAFT.md` is empty.
- **Scope:** the body only, from the title to the end of section 9. ⟦UPDATE⟧ markers are known and were not treated as defects. Numbers were spot-checked only where an argument depends on them; a second reviewer is recomputing them.
- **How it was done:** CPU only. Repo files were read, plus public web pages in the built-in browser. No inference, GPU, Docker, Kaggle CLI/API, upload, sign-in, join, post or vote. Run data was read only through `research/paper-20261027/runs.py` and `research/r21-reset-20261026/extract_runs.py`, and only resolved flags were used.
- **Helper script:** `research/paper-20261027/review/claude_review_checks.py` (new; prints to stdout and writes no file). Its output is quoted below as "helper A" to "helper E". Run it with `python -I research/paper-20261027/review/claude_review_checks.py` from the workspace root; it takes about 6 s.
- **Page text:** paraphrased closely, with URL and section. Because of my limits on reproducing page text, there is only one short verbatim quotation, in §3.1.

---

## Findings, ranked

### MUST FIX: the evidence does not support the claim, or there is a rules problem

| # | Where | Problem | Fix (detail in the section named) |
|---|---|---|---|
| M1 | Whole body | **Required sections are missing.** The paper track's Submission Requirements list: a title *and subtitle*, an Abstract, an Introduction, methods and experiments, and **Related works and citations**. The draft has no subtitle, no related-work section, and cites almost nothing. ([overview](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper), "Submission Requirements") | Add a subtitle, label Summary as the Abstract and §1 as the Introduction, and add a short Related work section. References do not count toward the word limit (host, [749546](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/discussion/749546)). §3.4 |
| M2 | Summary ¶1 | **"Every agent runs the same model, Gemma 4 31B" is false.** The competition supports four QAT variants (31B, 12B, E4B, E2B) and pays a small-model bonus. The rule is that every agent *within one submission* uses the same model. ([overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview), "Model Selection…"; pinned topic "New Gemma 4 Models Available: 12B, E4B, and E2B" on the [forum](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion)) | "Each entry chooses one of four Gemma 4 QAT variants. We used the 31B (W4A16) throughout." |
| M3 | §1 bullet 4; §4 Reading | **"The private board is a fresh run on 62" is unsupported, and the paper's own source says otherwise.** The leaderboard page says the public board uses about half the test data and the final result uses the other half. Our notes put the hidden set at about 120 tasks in one 12-hour run, and call the private score "a fresh draw on the other half of the same run" (`research/r21-reset-20261026/EXTERNAL_2026-10-26.md` §0 item 2 and §2.5). A timeout therefore costs both halves, and run-level conditions are shared between them. | "The public board scores 58 tasks; the private board scores the other ~62 tasks of the same submission run." Re-word §4's "fresh draw" to match (§1.2). |
| M4 | Summary finding 2 | **Two problems.** (a) "The public leaderboard's top is consistent with luck" is contradicted by §4's own conclusion that the current 0.29 is more likely a real change. (b) "Its best draw out of 23 averages about 0.21, which is enough to explain the board's top" does not follow, because 0.21 is below the 0.24 it is meant to explain. The real argument is the tail count across ~246 teams. | Date the claim to 26 Oct, base it on the tail count, and name the 0.29 as the exception (§1.2). |
| M5 | §4 "After this analysis" | **The 0.29 probability ignores multiplicity.** About 0.1% is the chance *for one team*. Under the same main model, if the 306 teams at ≥ 0.20 on 30 Oct were all v2-class with 18 entries, the chance that *some* team reaches 17/58 is **0.41** (helper C). The valid argument is the missing tail: the same model expects about 13 teams at 15–16 and there are none, and only 3.8% of a lucky ≥ 15 tail would land at ≥ 17. | Replace the 0.1% sentence with the tail argument (§1.2). |
| M6 | §4 Inputs and Results; §9 | **v2's hosted mean rests partly on two draws the repo itself discounts.** The two cosmorin "≤ 8/58" draws are dated 21 and 22 Oct. That is inside the scorer incident (21 to ~23 Oct) that `EXTERNAL_2026-10-26.md` §2.1 says is "not evidence about bundles"; one zip in that window scored 0.00 with no error. Without those two draws (helper D, main model): mean **10.0/58 (0.173)**, best of 23 = 14.1, and the 26 Oct board check predicts 142 teams at ≥ 14 against the 4 observed. The draft does not disclose this. Figure 5's "five finishes" also counts these two draws as finishes. | Disclose both draws as in-window, add the sensitivity row, and soften §9's "bench 0.22 vs hosted 0.15" (§1.2). |
| M7 | Summary finding 3; §5 | **"It follows static prohibitions" is not supported, and "rules it can check against the current step" is contradicted.** (a) The only static ban with a same-run control (v2-act: never prototype with `python -c`) had no effect: 103/148 vs control 107/148 (`C3_ACTIVATION.md` §1). (b) The shell-only ban on `python -c` edits was broken in 33 of 43 writes (§5 itself). (c) The graph tools got 0 calls even when the prompt *recommended* them (8/8, `C3_ACTIVATION.md` §1 and §3). So 990/990 may be habit, and the other bans have no no-line baseline. (d) The "4 calls remain" and `budget_warning` cues arrive *in the current tool result*, yet compliance was 8/53 vs 6/55 and 0/52 vs 0/26. | Re-word as "prompt lines did not measurably change behaviour in any same-run comparison; bans on actions it rarely takes hold, but may be habit; only the harness reliably changes behaviour" (§1.3). |
| M8 | Summary finding 4; §6 | **"Only one lever helped: more tool calls" overstates the evidence.** §6 itself says p = 0.03 among 15 tests is about what chance gives. Leave-one-out (helper A): without run 2 (+8), c32 is +4 over four runs, p = 0.27. | "Of about twenty variants, only more calls has a positive estimate (+12 over five paired runs, p = 0.03), and it rests on one run." |
| M9 | Summary finding 4; §7 | **"Cuts that pay for it in time gave the gain back" / "Cutting the clock removes the late solves" has a mechanism that our own data contradicts, and an outcome that is only moderately supported.** Mechanism: 0 of 20 solved c32 episodes made their last edit after 7.5 of 8 scaled minutes (`research/ai-briefs-20261029/GRADES_2026-10-29.md`), and the harness grades the working-tree diff on timeout (`FRONTIER_2026-10-26.md` §A4). Outcome (helper B): both time cuts pooled are −3 over 66 paired tasks. That result has P ≈ 0.03 if they kept all of c32's estimated gain, 0.11 if they kept half, and 0.29 if there is no effect. | Report the outcome with those odds and drop the mechanism sentence (§1.4). |
| M10 | Summary finding 4; §7 adapters | **The LoRA conclusion mixes two serving setups and two adapters.** The −5 and "82 vs 66 time-capped" come from **v2-rft only** (`research/candidate-grades-20261017.md` l.57–62). Those bench runs served the adapter with `max_loras 8 / max_lora_rank 128`, with a reported 30–45% generation penalty and per-call latency 1.25× reference (`r20-drawing-board-assessment-20261024.md` l.28; `eval/dev-loop/20261030-lora-speed/README.md` "Why"; `research/ai-briefs-20261030/SYNTHESIS_2026-10-30.md` row 1). At the scorer's flags the measured toll is 14.7% for the rank-8 slice and **18.5% at the adapter's trained rank 32** (STATUS 30 Oct 22:32). v5l-rft was +1, not a loss. | "Our RFT adapter on v2 lost 5 over two pairs, but under bench serving 2–3× slower than the scorer's flags; at the scorer's flags any adapter must cut tokens ≈ 13–16% to break even. We have no adapter tested at those flags." Drop "closes … LoRA adapters". |
| M11 | §2 bullet 1 | **"Most runs used Kaggle's 4×L4" is false for the main measurements.** 6 of the 18 runs (358 of 1,732 episodes) were on L4 (`C3_ACTIVATION.md` §2 table); the rest were A100s. Counting the four later runs, it is 10 of 22. | "About a fifth of the main episodes, and every run since 30 Oct, used Kaggle's 4×L4, the scorer's hardware class." |

### SHOULD FIX

| # | Where | Problem → fix |
|---|---|---|
| S1 | §5 last bullet | **The Ramp Labs report exists and broadly agrees, but "at a much larger scale" is wrong** (see §3.3). Re-word, and cite BATS (Liu et al.) as *contrary* evidence: there, a budget tracker improved results. |
| S2 | §7 thinking | **Forum 746250 exists and matches 23 vs 48 of 129**, but it is a single run with a 60-minute cap, 50 calls, T 0.2, on faster GPUs. "Much faster" is not from 746250; it comes from 752671 (~3× faster, n = 12; `EXTERNAL_2026-10-26.md` §2.1). Cite that or drop it. |
| S3 | §5 table | "stating 32 instead: 25/54" sits in the "same-run control" column, but it is a different run (cproof) and a different prompt (cproof32) (`C3_ACTIVATION.md` §1). Relabel it "different run and prompt". |
| S4 | §6 "What the table says" | **Shared control arms bias the "below v2" count.** The three runs whose v2 arm scored 14 (cproof, locator, v2act_r2; mean 12.2) produce five of the negative nets (`c1_power.json` `v2_full54_counts`, `variants_vs_v2`). In notes_think, the v2 copy scored 3 below the original, so notes −4 / think2048 −2 against the original become −1 / +1 against the copy. "More variants sit significantly below" and "local optimum" are not robust. Use the mean of v2 arms where a copy exists, or drop the claim. |
| S5 | §6 | "It has a mechanism, and it was positive in 3 of 4 runs." The sign count is the same data as the pooled net, not a second piece of evidence. The mechanism is partial: in run 1, calls 29–32 were used 27 times with 0 wins; in run 2, 5 of 10 wins used them (`eval/dev-loop/20261024-c32/READOUT_2026-10-24.md`). c32 also moves the harness warning from call 18 to call 22 (`GRADES_2026-10-29.md`; `r20…` l.24–28), which is a confound. |
| S6 | §7 cliff table and text | **Bench time does not order the hosted outcomes.** v5l at 0.96–0.98 timed out; v2 at 1.00 finished; c32 at a mean of +0.0% (SD 5.6 pp) timed out four times (`FRONTIER_2026-10-26.md` §A1–A2). Say so. Name the candidate causes: skill-script time on the scorer (§A1, §D), per-call hosted overhead, and scorer drift (forum 748618 via §A3; start-up 454–1,677 s, `EXTERNAL` §0 item 4). Single attempts (v5l, c32-lean) are weak evidence. |
| S7 | §7 | "5 of its 10 traced wins end after 7.5 of the 8 minutes" has no base rate (v2: 6 of 108 solves made their last edit after 7.5 min, `GRADES_2026-10-29.md`). It also measures episode end, not last edit. Drop it. Use instead `FRONTIER` §A4: **0 of 548 time-capped rows resolved.** |
| S8 | §3 | (a) "Mildly conservative" does not hold: the 95% interval for v2's run-to-run SD over nine runs is 1.11–3.14, which contains the model's 2.04 (helper E). Say "consistent with". (b) "A typical contestant budget" is unsourced. Say "about one week of Kaggle's 30-hour GPU quota" (STATUS 7 Nov plan: F2 cap ~13.8 quota-h per full54 pair). |
| S9 | §3 last line | "That is the size of every real improvement we found" claims more than one demonstrated improvement; at most one candidate exists. Re-word: "the size of the one gain we may have found (c32, about +2.5 per run)". |
| S10 | Summary last line; Open items | **The attachment plan has to match the rules.** Writeups are "Viewable at Hackathon close" ([writeups tab](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups)). Private resources attached to a writeup become public after the deadline (overview). The host says derived per-task labels may be published ([749803](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/discussion/749803)) and that code is optional if you want to hold it back ([752667](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/discussion/752667)). Say exactly what is attached. (§3.1) |
| S11 | §2 Method | The draft says runs used Colab/Vertex, and that Codex and Gemini forecast and read run material. Whether Rule 2.4.b allows sending Competition Data or provided code to hosted third parties is an **open forum question with no staff answer** ([755542](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/755542)). The owner should decide the wording; "metadata only" helps. |
| S12 | §4, §6 (novelty, counter-evidence) | Public concurrent work overlaps and partly contradicts the draft. [753524](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753524) gives ~2 tasks of noise per 58 and a best-of-N argument, and a 154-run replay there found a call-cap raise null (net −1). [746250](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/746250) found 25 vs 50 calls cost 14 of 129, and an identical-config repeat went 55 → 48. Cite both. (§3.3, §3.4) |
| S13 | §4 board comparison | Say what the comparison shows: the model over-predicts the tail by 2.5× (≥ 13) to 10× (≥ 14). So "all teams v2-class with 17 entries" is an upper bound, and the same tail is then a shaky base for the 0.29 per-team number. |
| S14 | §4 Reading | "A high public number carries almost no information": add "about which of a team's similar entries will do better on the private half". Run-level effects (τ) are shared within a run (M3). |
| S15 | §4 Results | "Its author's 23 entries topped out at 0.22": those were development versions, not 23 v2 draws. It is a consistency check (N = 1), not validation. The author's count is 30 entries on 4 Nov ([leaderboard](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard)). |

### COULD

| # | Suggestion |
|---|---|
| C1 | Add the large-n descriptive trace facts (485 episodes): 57% of context growth is tool output, `read_file` is 73% of tool output, 22% of reads are open-ended and carry 45% of read text, and 0 of 12,925 steps had two calls (`research/candidates-20261101/SHORTLIST_2026-11-01.md`). These help the Quality (generality) criterion. |
| C2 | State the 20-task coin-flip panel's efficiency: one 20-task pair gives the same power as one full54 pair (12% / 26% vs 12% / 31%, §3 table) at ~37% of the compute. Express "14 pairs" in GPU-hours. |
| C3 | Add a small table of locked predictions against outcomes (c32-7m5 predicted +2, got −3; T1 predicted −1, got 0; LoRA predicted +12%, got +14.7%: STATUS 30–31 Oct). It backs "rules before results" better than the one forecast example in §8. |
| C4 | §6 table: add P(≤ net) or a two-sided p, so readers can see "significantly below". |
| C5 | §2: say in one clause *why* 13 task ids are excluded (exposure quarantine, `experiments/process-v1/policy.json`). |
| C6 | Cite v2's public source (the flexonafft notebook named in `EXTERNAL_2026-10-26.md` §2.3) and the harness. |
| C7 | Consider a Best New Resource angle: package the power calculator, the max-of-N model and the per-task coin-flip map ([overview](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper), "Tracks and Awards"). |
| C8 | Drop the §8 Forecasts paragraph (one example, three forecasters); it frees ~70 words. |
| C9 | Summary finding 3, "harness-enforced limits are never exceeded": the 80-turn limit was never reached, so say "call and time caps" (`C3_ACTIVATION.md` §2). |
| C10 | §1 "12-hour wall": add "including sandbox setup, excluding patch validation" (overview, "Evaluation"). |

**Counts:** 11 MUST FIX, 15 SHOULD FIX, 10 COULD.

---

## 1. Arguments

### 1.1 Finding 1: "The noise floor is high"

| Claim | (a) Supported as worded? | (b) Strongest objection, and what answers it | (c) Alternative not ruled out |
|---|---|---|---|
| "Identical runs of one bundle differ by up to 3 tasks on a 20-task panel" | Yes, as an observed maximum over **three** copy pairs: −3, −1, −2 (`c1_power.json` `identical_arm_pairs`). | Three pairs cannot bound anything. Add the external repeats: [746250](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/746250), where E30 and its repeat E34 resolved 55 vs 48 of 129; and [753524](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753524), ~2 tasks per 58-task draw. | All three copies came out below the original (P = 1/8 under symmetry). This is probably chance, but worth one clause. |
| "+2/54 at 80% power and 5% FPR takes about 14 paired full runs" | Yes, *as a model output* (`c1_power.json` `full54_pairs_for_80pct_power_at_5pct_fpr`). Add "under a per-task model with a uniform logit shift". | The effect model is untested. The per-task rates are estimated from the same pooled runs (hardware time scales 0.549–1.0). The fit check rests on 9 runs and 3 pairs. **CPU answers:** (i) parametric bootstrap of each task's rate from its own 9–19 episodes, re-running `c1_power.net_dist`, to put an interval on "14"; (ii) the empirical spread of nets for variants believed null (t10, k1024) against the model's SD. | A real lever may act only on a subset of tasks, for example call-capped ones (c32's wins: `READOUT_2026-10-24.md`). Power is then different, possibly higher on a targeted panel. |
| "Two pairs, a typical contestant budget, give 64% power at a 27% FPR" | The numbers match `c1_power.json` `our_rules`. "Typical contestant budget" is unsourced (S8). | — | — |
| §3 "Worth noting… every real improvement we found" | No (S9). | — | — |

**What the model-vs-observation checks show.**
- **SD of v2's own count:** model 2.0 vs observed 1.6. The observation's 95% interval is 1.1–3.1, so this shows *consistency*. It shows neither conservatism nor misfit.
- **Copy pairs:** P(|gap| ≥ observed) = 0.33, 0.84, 0.56. These test the centre of the null, not its tails; the 5% thresholds in the table live in the tails.
- **What neither check covers:** the effect model, which is what "power" depends on.

### 1.2 Finding 2: "The public leaderboard's top is consistent with luck"

**(a) Supported wording:**

> "As of 26 Oct, the public top (14/58, four teams) needed no agent better than v2-class. Under our model, about 11% of v2-class teams with 17 entries reach 14/58, and the board held fewer such teams than that model predicts (4 vs 41). The 29 Oct score of 17/58 is different. A lucky v2-class tail would put about 13 teams at 15–16 before one reached 17, and there are none. So it is probably a real change."

**The 0.29 sentence (M5).** Helper C, main model, with 306 teams at ≥ 12/58 on 30 Oct (`research/leaderboard-20261030/leaderboard-summary-20261030T1430Z.json`):

| | Main model | τ 0.25 | τ 0.5 |
|---|---|---|---|
| Per team, 18 entries (the draft's number) | 0.0012 | 0.0043 | 0.035 |
| Any of 306 teams reaches 17 | **0.41** | 0.82 | 1.00 |
| Expected teams at 15–16 (observed: 0) | **13.1** | 23.9 | 59.5 |
| Share of a ≥ 15 tail landing at ≥ 17 | 0.038 | 0.068 | 0.170 |

The conclusion survives, but on the tail argument, not on the 0.1%. `research/leaderboard-20261030/FINDINGS_2026-10-30.md` §1 already reasons this way.

**(b) Strongest objection: the inputs.**
- **The draws:** four, two of them censored, and those two are dated inside a documented scorer-incident window (M6).
- **Helper D, without the cosmorin draws:** mean 10.02/58 (0.173), E[best of 23] = 14.1, P(best of 17 ≥ 14) = 0.57, and the board check predicts 218 / 142 / 64 teams at ≥ 13 / ≥ 14 / ≥ 15 against 48 / 4 / 0 observed. The paper's finding ("the top needs no better agent") gets *stronger*. But the stated mean, the private projection, the 0.29 per-team number (→ 0.023) and §9's bench-vs-hosted gap all move.
- **CPU analysis that would answer it:** fit the board's shape itself (teams at 12, 13, 14) with entry count, or a spread of team means, as free parameters. The gross over-prediction of the tail says most teams at ≥ 0.20 are below v2-class, or have fewer effective draws. Saying so is more informative than "consistent with luck".

**(c) Alternatives not ruled out.**
- Some top teams may simply be better with few entries. pluris has 0.24 from **2** entries ([leaderboard](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard)); P(best of 2 ≥ 14) = 0.014 under the main model (`c2_maxofn.json`).
- Teams' entries are versions, not repeats, so "N draws" is an idealisation.

**The private half (M3, S14).** Staff said the private score is the better of the two picks (`EXTERNAL` §2.2, thread 752220). Since the private half is the same run, selection on public carries information about run-level conditions when τ > 0. The draft's own sensitivity runs model exactly this (`c2_maxofn.py` docstring: τ is "shared by the public and private halves of one run"), and they contradict "fresh run".

**Comparisons with observation.**
- **Best of 23 = 0.21 vs the author's 0.22:** one observation of a maximum over non-identical entries. It is consistent, not confirmatory.
- **Board check:** it shows the model's population assumption is an *upper bound*. It does not show who is v2-class.

### 1.3 Finding 3: "Follows rules it can check against the current step, not rules that need memory"

**(a) Supported wording (replaces the finding):**

> "Prompt lines did not measurably change behaviour in any of our four same-run comparisons. Three asked for an edit at a budget cue: 0/52 vs 0/26, 8/53 vs 6/55, 0/7 vs 0/2. One banned `python -c` prototyping: 103/148 vs 107/148. Bans on actions the model rarely takes hold at 84–100%, but we cannot separate obedience from habit: the graph tools got 0 calls even when the prompt recommended them. The one ban against a habitual action (`python -c` edits in the shell-only variant) failed in 33 of 43 writes. Call and time caps enforced by the harness were never exceeded."

Sources: `C3_ACTIVATION.md` §1–2; `eval/dev-loop/20261031-v2-shell/edit-shape-pair1.json`.

**Why the draft's dichotomy fails (M7).**
- The `budget_warning` and "4 calls remain" cues are present *in the current step's tool result*, and they were not acted on.
- The pattern that fits every row is **"does the line require departing from what the model would do anyway?"**, not memory vs. current step.

**(b) Strongest objection: no baseline for the "followed" rows.** `C3_ACTIVATION.md` caveats: every v2 arm carries the same bans, and only 225/1,098 episodes ran a test at all.
- **CPU answer:** run `c3_activation.py`'s prohibition and "edit by call 12" tests on traced arms whose prompt *lacks* the line. Candidates are the budget-fit / v5l arms in `bf_l4`, and the B00-family runs if traced. Check prompt copies first, as the script already does.
- **Prior work cuts both ways (§3.3):**
  - Ramp Labs (in-prompt token meter ignored) supports the finding.
  - BATS (Liu et al., arXiv 2511.17006) reports that a budget tracker *helps*: 36.8% → 55.4% on SWE-bench Verified at a 50-call limit with Gemini, per `research/strategy-reset-20261026/FOCUSED_RESEARCH.md` §1.
  - So "decoration" must be scoped to Gemma 4 31B in this harness.

**(c) Alternatives.**
- *Infeasibility, not disobedience.* "Edit by call 12" and "edit when 4 calls remain" ask for a result (a correct edit) that depends on having found the fault. Also, the budget warning coincides with compaction wiping earlier reads (`r20-drawing-board-assessment-20261024.md` l.27). Non-compliance can be rational.
- *Habit.* Graph tools at 0 calls with and without the ban.

**Shell-only case.** In v2's own arm, `python -c` was 2 of 53 writes, because `edit_file` exists (`edit-shape-pair1.json`). With the edit tools removed, the model substituted its next habit. This *supports* the habit reading, and the draft can say so in fewer words than its current paragraph.

**"Practical reading":** "Prompt lines that ask the model to count… are decoration" is stronger than four small comparisons allow. Use "had no detectable effect in our four same-run comparisons". "Change what the harness allows" is supported (0/1,732 over the call cap; 0/1,246 calls after the time cap).

### 1.4 Finding 4: "Only one lever helped: more tool calls. The wall prices it."

**Sub-claim: "A 32-call bundle gained on the bench".**
- (a) Partly. Pooled +12 over five runs, p = 0.034 (`c32_pooled.json`).
- (b) **Leave-one-out (helper A):**

| Run dropped | Pooled net | p |
|---|---|---|
| r1 | +15 | 0.005 |
| **r2** | **+4** | **0.27** |
| r3 | +9 | 0.064 |
| r4 | +9 | 0.070 |
| F2 run 1 | +11 | 0.030 |

The result rests on run 2. F2 run 2 after 7 Nov is the right answer; say so now.
- Also: r4 is a 16-task run, so "a fifth paired full54 run" implies five full54 runs when there were four plus one partial (`c32_pooled.json`).
- (c) **Alternatives.**
  - c32 also moves the harness warning (call 18 → 22), and half of run 2's wins did not use calls 29–32 (S5). A CPU check: classify every c32 win across all five runs by whether calls 29–32 were used and whether v2 hit its call cap (READOUT's method, extended).
  - The bench time scale was calibrated to v2's *public 0.22*, which §4 calls a best of 23 (`eval/dev-loop/prepare_screen.py` per the draft's sources). A bench that is too generous on time favours levers that need time. This also explains c32's hosted failure, and the draft should connect the two.
  - The +8 came from a 0.61-scale run, so the most generous run (0.85, +3) does not drive it.

**Sub-claim: "timed out on every hosted attempt".**
- (a) Yes: 0 of 4 (STATUS 4 Nov).
- (b) Objection: scorer drift and incidents (`EXTERNAL` §0 items 3–4). Answer already in the repo: in the same period c32-7m finished 2/2 and v2 finished on 27 Oct (STATUS 29 Oct; `c2_maxofn.py` DRAWS). So a day effect alone is unlikely to explain 0/4. Say this in one sentence.

**Sub-claim: "Cuts that pay for it in time gave the gain back".**
- See M9 for the outcome probabilities and the contradicted mechanism.
- What the comparison shows: the time cuts are *unlikely to keep all* of c32's estimated gain. It does not show *why*. It also cannot separate "the cut removed the gain" from "the gain was smaller than estimated", since c32 is itself fragile (leave-one-out).

**Sub-claim: "Thinking caps do not pay for anything".**
- (a) The body text is supported: two clean pairs, two hardware setups (`MEASUREMENTS_2026-10-27.md` C6). The heading is too strong; "buy 1–3% of agent time" is accurate.
- (c) n = 20 tasks per pair, and the turn compensation is measured on 20 tasks, so it is an estimate, not a law.

**Sub-claim: LoRA.** See M10.

**Sub-claim: "the wall prices every lever" and the cliff.** See S6 and S7. `FRONTIER` §A4's **0 of 548 time-capped rows resolved** is the strongest single fact for "the clock decides". It is missing from the draft.

### 1.5 Sections 3–7 claims not covered above

| Claim | Verdict |
|---|---|
| §5 "Our call counter matches… 8,498 of 8,498" | Supported (`C3_ACTIVATION.md` preamble). |
| §5 "0 of 1,732 over the cap; 536 refused" | Supported; independently re-checked from raw rows (`MEASUREMENTS_2026-10-27.md` C3). |
| §5 "`budget_warning` … 5% edited, 50% never edited" | Supported (`C3_ACTIVATION.md` verdict ¶2). |
| §6 "One result at p = 0.03 among fifteen tests is about what chance gives" | Supported, and it contradicts the Summary (M8). |
| §6 Two sub-agents −6 (copy −5) | Supported (`c1_power.json`; draft open item 6a). |
| §6 RFT "on v2, −5 over two full54 pairs" | Supported as a count (`candidate-grades-20261017.md`). The serving confound applies (M10). Note the split: r1 +1, r2 −6. |
| §7 "a paired 54-task time difference has a 95% interval about ±6–7% wide" | Consistent with `FRONTIER` §A2 (per-run SD 5.6 pp; within-run SE 2.1–3.5 pp). |
| §7 "Generation is about 80% of the agent loop" | `research/r14-v2-time-audit-20261021.md` l.31 gives decode ~82% of LLM time, which is not the same as the agent loop. Check the denominator. |

---

## 2. Coverage

**Better-supported findings the draft leaves out:**

1. **Time-capped episodes never resolve: 0 of 548** (v2 0/205, c32 0/74, others 0/269; `FRONTIER_2026-10-26.md` §A4). This is large-n and clean, and it underwrites §7 better than the late-wins anecdote.
2. **Where the context goes** (485 traced episodes; `research/candidates-20261101/SHORTLIST_2026-11-01.md` items 1–3):
   - 57% of context growth is tool output, 31% re-sent thoughts, 7% call arguments;
   - `read_file` is 73% of tool output;
   - 22% of reads are open-ended and carry 45% of read text;
   - 0 of 12,925 steps carried two tool calls.

   This is descriptive, general and transferable (the Quality criterion).
3. **The coin-flip panel buys full54's power for ~37% of the compute** (draft §3 table). It is the most actionable design result, and it is implicit but unstated.
4. **External corroboration and counter-evidence** (S12): 746250 (calls and time both bind; repeat noise of 7/129) and 753524 (null cap-raise replay; flippy-task shares close to our 17/33/4 split).

**Claims to drop or demote:**

- "That is the size of every real improvement we found" (S9).
- The "5 of 10 traced wins" sentence (S7).
- "Cutting the clock removes the late solves…" (M9).
- "The same accounting closes … LoRA adapters" (M10).
- The §8 Forecasts paragraph (C8).
- "A v2-class team's expected private score is about 0.165": it depends on M6's draws and is not needed for any finding.

---

## 3. External facts (read 4 Nov 2026 in the built-in browser; public pages only; nothing joined, accepted, posted or voted)

### 3.1 The paper competition

- **Real slug: `gemma-4-developer-agent-paper`.** https://www.kaggle.com/competitions/gemma-4-developer-agent-paper loads "Google - The Gemma 4 Developer Agent Paper Track". https://www.kaggle.com/competitions/google-the-gemma-4-developer-agent-paper-track returns HTTP 404. The page shows "Join Hackathon", so the signed-in account has not joined yet (an owner action).
- **Deadline:** 12 Nov 2026, 23:59 UTC (overview, Timeline).
- **Word limit.** Submission Details sets the scope at 3,000 words maximum, original and unpublished. In the [Word Count thread](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/discussion/749546), the host (Elan Markowitz) said:
  - references do not count;
  - an appendix will not be used for main evaluation and should be treated as supplementary.
  - **Captions:** asked in the same thread six days ago, unanswered.
  - **Tables:** not found.
  - So assume captions and tables count.
- **Required content (a valid submission must contain):** a Kaggle Writeup with title and subtitle, abstract, introduction, research description with methods and experiments, and related works and citations (overview, "Submission Requirements"). This is M1.
- **Optional attachments:** a public notebook in Project Links (a private Kaggle notebook is made public automatically after the deadline), or a public project link such as an arXiv-ready PDF.
- **Team composition:**
  - Maximum team size five; mergers allowed (Rules §2.1).
  - Five submissions a day; up to two final submissions (Rules §2.2).
  - **A paper entrant need not be in the main competition**: the overview says participation in the main competition isn't required.
  - Whether the paper team must match the main-competition team: not found.
- **When things become public:**
  - The Writeups tab lists every submitted writeup as hidden and "Viewable at Hackathon close" ([writeups](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups)).
  - A private Kaggle Resource attached to a writeup is made public automatically after the deadline (overview, Submission Requirements note).
  - Both happen on **12 Nov, 20 days before the main final deadline (2 Dec)**.
  - The host said code is not required if you want to protect it until the main competition ends ([752667](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/discussion/752667)).
  - For datasets, the host suggested releasing a small sample now and the full set after the main track ([751413](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/discussion/751413)).
- **Judging criteria:** our notes are right that there are five, judged equally, each 0–5 and averaged. But **"Quality" is defined as generality: how far the approach translates beyond the competition and generalises**, not rigor. The rest:
  - Novelty: new insights, or important properties of existing methods.
  - Relevance: significance for software engineering and agentic learning.
  - Verifiability: enough information to understand how data was obtained, analysed and interpreted.
  - Clarity.

  (overview, "Evaluation".) There are three prizes: Overall Best Paper $15k, Best New Resource $10k, Best New Application $10k (overview, "Tracks and Awards"). The suggested topics are tuning and optimisation, code comprehension, tasks and benchmarks, and graph reasoning; the list is explicitly open-ended.

### 3.2 The main competition (`gemma-4-developer-agent`)

- **Sharing information derived from the training tasks** ([rules](https://www.kaggle.com/competitions/gemma-4-developer-agent/rules)):
  - §2.4.a allows use of the Competition Data for any purpose, including on Kaggle forums and for academic research.
  - §2.4.b forbids transmitting, publishing or otherwise making the Competition Data available to anyone not participating.
  - §3.18.a defines Competition Data as the data available from the competition website, *including any provided prototype or executable code*.
  - Nothing in the rules names derived metadata (task ids, per-task outcomes, timings, tool names): not found.
  - On the paper track, the host answered a direct question about derived labels keyed by instance id: publishing them is okay ([749803](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/discussion/749803)).
  - A related question about per-run outcomes keyed by original instance ids in a public notebook is unanswered ([751856](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/discussion/751856)).
  - **Reading:** our metadata-only extracts look covered by the host's answer, but the owner should decide.
- **Private sharing outside a team** ([rules](https://www.kaggle.com/competitions/gemma-4-developer-agent/rules)):
  - §3.5.d: no private sharing of code or data outside teams; sharing code is fine if it is made available to all participants on the forums.
  - §3.6.a: no private sharing of code built on the Competition Data during the competition.
  - §3.6.b: public sharing must be on Kaggle forums or notebooks and is deemed OSI-licensed.
  - The same clauses appear in the paper-track rules ([paper rules](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/rules)).
  - Open, unanswered: whether sending Competition Data to hosted model providers or AI assistants is allowed ([755542](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/755542)). See S11.
- **Facts the draft depends on:**
  - The 12-hour limit covers all tasks, including sandbox setup but excluding patch validation ([overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview), "Evaluation").
  - Four model variants are allowed, one per submission ("Model Selection…").
  - L4×4 machines are used for submission scoring ("Upgraded Accelerators").
  - The leaderboard says it is "calculated with approximately 50% of the test data", and that the final results use the other 50% ([leaderboard](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard)).
  - Whether selected submissions are re-run for private: asked publicly, no staff answer ([754295](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/754295)).

### 3.3 The two ⟦VERIFY⟧ citations

- **Ramp Labs, "Coding agents ignore their own budgets": exists.**
  - Author and date: Shaiyon Hariri, 21 April 2026, https://labs.ramp.com/research/coding-agents-ignore-spend/.
  - Setup: GPT-5.4 in the mini-swe-agent harness on SWE-bench Verified, with a live token-budget counter injected into the prompt.
  - Result: across more than 14,000 agent messages from several model families, the budget was never referenced, and success, spend and turn counts did not meaningfully move. A `request_more_budget` tool was called 0 times in more than 5,000 turns. Its fix is a separate controller outside the agent.
  - **Does it say what the draft says?** Mostly yes: in-prompt budget meters are ignored. But it concerns **token** budgets, frontier models and a minimal bash harness, and its scale is *not* "much larger" than ours (8,498 warnings in 1,246 traced episodes).
  - Suggested wording: "Ramp Labs (Hariri, 2026) reports the same for frontier models with an in-prompt token meter: it was never referenced in over 14,000 agent messages, and no metric moved."
- **Kaggle topic 746250: exists.**
  - Author: Ayush Thakur, "Gemma 4 agent experiments: sampling, thinking, time limits, and tool ablations", https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/746250.
  - The row is real: on a 129-task local set, E17 (thinking disabled) resolved 23 (17.83%) against the E9 reference's 48 (37.21%).
  - Caveats: these are single runs with a 60-minute active cap, 50 calls, temperature 0.2, on 32 B40 GPUs. The author says small differences need repeats.
  - The same post also reports: 25 vs 50 calls resolved 36 vs 50 (−14); an identical-config repeat resolved 48 vs 55; and graph tools showed no benefit.
  - It does **not** say thinking off is faster. That is from 752671 per `EXTERNAL_2026-10-26.md` §2.1.
  - Suggested wording: "a contestant's single-run ablation on 129 local tasks, with a 60-minute cap and 50 calls, found thinking off resolved 23 against 48 (Thakur, forum 746250)."

### 3.4 Prior work the novelty claims need (best two or three per claim)

- **Agents and in-prompt budgets:**
  - Liu et al., "Budget-Aware Tool Use Enables Effective Agent Scaling", https://arxiv.org/abs/2511.17006 (Nov 2025, rev. Aug 2026). Simply raising the tool-call budget fails because agents lack budget awareness; a Budget Tracker plug-in that gives continuous budget awareness fixes it. This is partly *contrary*.
  - Lin et al., "BAGEN: Are LLM Agents Budget-Aware?", https://arxiv.org/abs/2606.00198 (29 May 2026). Agent strength and budget awareness correlate only at r = 0.35.
  - Hariri / Ramp Labs (above).
- **Max-of-N on public leaderboards:**
  - Blum and Hardt, "The Ladder: A Reliable Leaderboard for Machine Learning Competitions", https://arxiv.org/abs/1502.04585 (2015). Repeated submissions overfit the leaderboard's holdout.
  - Singh et al., "The Leaderboard Illusion", https://arxiv.org/abs/2504.20879 (2025). Testing many private variants and disclosing the best biases Arena scores: max-of-N by another name.
- **Kaggle public/private shake-up:**
  - Roelofs et al., "A Meta-Analysis of Overfitting in Machine Learning", NeurIPS 2019, https://papers.nips.cc/paper/9117-a-meta-analysis-of-overfitting-in-machine-learning. It covers over one hundred Kaggle competitions and their public vs private rankings.
- **Run-to-run noise and evaluation statistics** (for finding 1's novelty):
  - Ariño de la Rubia and Pafka, "Identical Runs, Different Results: Benchmarking AI Coding Agents on Open-Weight Models", https://arxiv.org/abs/2609.33812 (27 Sep 2026). Identical runs varied more than pairings differed, and tens to over a hundred runs would be needed. This is the closest prior work.
  - Miller, "Adding Error Bars to Evals", https://arxiv.org/abs/2411.00640 (2024). Formulas for comparing two models and planning evaluations.
  - Anthropic, "Quantifying infrastructure noise in agentic coding evals" (Feb 2026; cited in `FOCUSED_RESEARCH.md` §4; not re-opened today).
- **Concurrent public forum work:**
  - [753524](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753524) (Harshit Kumar, with Adam Johnson's reply): noise ~2 tasks per 58, a best-of-N comparison against the real top, and a 154-run cap-raise replay that was null.
  - 746250 (above).
- **Net effect:** findings 1 and 2 need "we quantify, for this setting…" wording plus these citations. Finding 3 needs Ramp and BATS. "To our knowledge" claims are unsafe without them.

### 3.5 Leaderboard top and the 0.29 team

- **Public leaderboard on 4 Nov** ([leaderboard](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard)):
  - 1st: Yurnero, 0.29, 18 entries, last entry 7 days ago.
  - Nine teams at 0.24: Yike Xu 7 entries, MUHAMMED IDRIS BIN YACOOB 20, SAVE 24, chizhu 7, pluris 2, Alberth Moreira 22, tammam alasha 35, Pınar Aksoy 16, Takumu Hata 24.
  - Then a large 0.22 group, including Igor Zharov with 30 entries.
  - About 4,676 ranked teams.
  - The 0.24 group has grown from 4 (26 Oct) and 6 (30 Oct) to 9.
- **Has Yurnero published a method? No.**
  - A forum search for "Yurnero" returns no topics.
  - The profile (kaggle.com/samson8, a Competitions Grandmaster) lists five public notebooks, none on Gemma.
  - Recent comments include the view that Kaggle will not average multiple private runs ([754295](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/754295)), but nothing on method.

---

## 4. Scores and the five most valuable changes

The rules score 0–5 per criterion. Scored 1–5 here as asked.

| Criterion | Score | One sentence |
|---|---|---|
| Novelty | 3 | The combination of paired power, max-of-N, prompt-vs-harness and wall pricing for a fixed-model config competition is fresh. But each piece has prior or concurrent work, and the draft cites none of it. |
| Quality (generality beyond the competition) | 2 | Everything is framed around this scorer and these four repos. The transferable lessons (power in compute units, pool-don't-pick, enforce-don't-ask) are present but not stated as general. |
| Relevance | 3 | Evaluation methodology for SWE agents under a compute wall matters to the field. It sits at the edge of the listed topics ("Tasks & Benchmarks") and reports no method that improves an agent. |
| Verifiability | 3 | Provenance is unusually strong (fixed rules, scripts, metadata extracts). But the attachment plan is unresolved, the body cites file names a reader cannot open, and key inputs are second-hand (external draws, entry counts). |
| Clarity | 4 | Plain, well-ordered prose. Drag comes from a Summary that contradicts §4, a mislabelled control column, a P(≥) column for negative nets, and in-house terms (v2-class, full54, swing). |

**The five changes, in order.** Each says what to cut to pay for it, against ~2,950 words of body.

1. **Add Related work and citations, plus subtitle, Abstract and Introduction labels** (M1, S1, S2, S12; raises Novelty, Verifiability, and validity).
   - Cost: ~140 words; references are free.
   - Pay with: the §8 Forecasts paragraph (~70), the §3 "Worth noting" two sentences (~30), and the §1 "The question" paragraph (~25), folded into the Introduction.
2. **Rewrite findings 3 and 4 and their sections to what the evidence supports** (M7, M8, M9, M10, S4, S5, S7; raises Quality and Verifiability).
   - Changes: the §1.3 wording; add the v2-act control row; add the graph-tool habit caveat; the leave-one-out sentence; the time-cut odds; LoRA scoped to bench flags; the 0/548 fact.
   - Net cost: ~+40 words.
   - Pay with: the §5 "Practical reading" bullets (~45), the late-wins sentence and the "removes the late solves" bullet (~35), and the §7 "An adapter therefore pays off…" paragraph shortened to one clause (~20).
3. **Fix finding 2 and §4** (M3, M4, M5, M6, S13, S14; raises Verifiability and Clarity).
   - Changes: a dated summary; the board-wide 0.29 tail argument; the cosmorin in-window sensitivity; "other half of the same run".
   - Net cost: ~+50 words.
   - Pay with: the "Consequence for contestants" paragraph, merged into Reading (~30); the "expected private score 0.165" bullet (~20); the shorter Figure 3 caption (~10).
4. **Reframe the contribution for the Quality criterion and add the two strongest omitted facts** (C1, C2; raises Quality and Relevance).
   - Changes: one paragraph stating the transferable protocol (power in GPU-hours; coin-flip panels at ~37% of the compute; pool every paired run; price levers against the wall); the context-composition facts; the 0/548 fact if not already added in change 2.
   - Cost: ~+80 words.
   - Pay with: the §8 shell-only edit-failure bullet (~35), the third §8 edit-failure bullet (~20), and §9's "What we would tell a team", which the new paragraph replaces (~40).
5. **Correct the factual setting and method statements, and tidy the tables** (M2, M11, S3, S8, C4, C10; raises Clarity and Verifiability).
   - Changes: four model variants; L4 share; relabel the control cell; P(≤) column; "one week of quota" instead of "typical contestant budget".
   - Net ~+15 words.
   - Pay with: §2's Scale sentence (two clauses instead of three, ~15).

---

## 5. Disclosure (owner decides; listed only)

The writeup and any attached private resources become public at the paper-track close, **12 Nov, 20 days before the main final deadline** (§3.1). Claims that would most help a competitor, most useful first:

1. **Where the wall is**, from §7 and Figure 5:
   - bench-time bracket: 0.925 finished; 0.96–1.03 timed out;
   - c32 timed out 0/4, while the 7-minute-cap version finished 2/2;
   - the time-scale recipe in §2 (A100 0.61; L4 0.75 = 0.61 × 1.237).

   This tells a team how close v2-class sits to the 12-hour wall and how to calibrate a local bench to it.
2. **The call lever and its price** (§6–7): 32 vs 28 calls was the only positive estimate, and cutting the clock to fit cost it. That invites tries at intermediate settings (for example 30 calls, or 32 with 7.75 minutes).
3. **The scorer's LoRA serving flags and their measured cost** (§7: rank-8 +14.7%, rank-32 +18.5% at `--max-loras` = number of adapters). This saves others a probe and sets their break-even.
4. **The coin-flip task map and panel efficiency** (Figure 1 and §3, plus any attached per-task metadata). Which of the 54 public training tasks carry all the variance lets a competitor cut evaluation cost about 2.7×.
5. **Selection advice**: pool paired runs and don't pick finals on public score. This helps disciplined rivals choose their two finals; private is the better of two picks.
6. **Instruction-following results** (§5): prompt tinkering on budgets is wasted and harness limits are what bind. Moderate value, since it saves others GPU-hours.
7. **Thinking-cap turn compensation** (§7): small value (closes a lever).
8. **The 0.29 analysis** (§4): little competitive value.

---

*Files written by this review:*
- `research/paper-20261027/review/CLAUDE_ARGUMENTS_REVIEW_DRAFT1.md` (this file);
- `research/paper-20261027/review/claude_review_checks.py` (helper; stdout only).

No existing file was edited.
