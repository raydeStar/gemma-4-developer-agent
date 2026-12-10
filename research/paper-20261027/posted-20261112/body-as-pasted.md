## Abstract

In the Gemma 4 Developer Agent competition, entrants configure a fixed open model as a coding agent, and a hosted scorer runs about 120 hidden tasks inside a 12-hour wall. We ran 2,548 episodes of Gemma 4 31B, mostly paired runs on 54 development tasks, to learn which settings move solves.

1. **Noise.** Detecting a true gain of 2 tasks in 54 (80% power, 5% false positives) takes about 14 paired full runs. Two pairs, about a week of Kaggle's GPU quota, give 64% power at a 27% false-positive rate.
2. **Leaderboard.** Under a max-of-N model fitted to hosted draws, the 26 Oct public top needed no agent better than the best public baseline. A later 0.29 does not fit luck.
3. **Instructions.** In six same-run comparisons, one prompt line halved what it banned and the rest did nothing measurable; harness-enforced call and time caps were never exceeded.
4. **The wall.** Of about twenty variants, two have positive estimates: more tool calls (+16 over six paired runs, p = 0.01, half from one run) and line-range file reads (+6 on two small screens, unconfirmed). More calls finished once in ten hosted attempts; time cuts meant to let them finish showed no gain.

Lessons for any fixed-model agent under a compute budget: plan power in compute, pool rather than pick, enforce rather than ask, and price each lever against the time budget.

## 1. Introduction

**The competition.** Each entry picks one of four Gemma 4 QAT variants; we used the 31B (W4A16) throughout. An entry is a configuration bundle, not code: system prompt, sampling and per-turn thinking budget, tools, call cap, minute cap per task, and optional skills or adapters. Tasks are SWE-bench-style issue fixes [5].

**Scoring.** The scorer runs the hidden tasks one after another on 4×L4 machines; a task is solved when its hidden tests pass on the final repository state. The whole run, sandbox setup included, has a 12-hour wall, and uploads that run past it score nothing. The public board scores 58 tasks; the private board scores the other ~62 of the same run.

**Our baseline, v2,** the strongest public bundle we found, is Igor Zharov's budget-aware bundle [17] (public 0.22): 28 tool calls, an 8-minute cap per task, and a 4,096-token thinking budget per turn.

## 2. Related work

**Evaluation noise.** Miller [11] gives error-bar and power formulas for model evaluations. Ariño de la Rubia and Pafka [1] find that identical coding-agent runs on open-weight models vary more than pairings differ. We add a per-task model for planning paired runs.

**Leaderboards.** Repeated submissions overfit a public holdout [2], and selective disclosure of private variants biases Arena rankings [14]. Roelofs et al. [13] found little such overfitting across over a hundred Kaggle competitions; 58 noisy agent tasks are less forgiving. Here, Kumar [7] simulated run-to-run gaps of up to about 3 of 58 tasks and bounded them with the board's top; we fit exact-repeat draws and test the board's tail. Concurrently, Mobassir [12] reports eight scored copies of v2's files (mean 9.25/58, SD 1.98, consistent with section 5) and the same entries-to-score pattern.

**Budgets in prompts.** Frontier agents never referenced an in-prompt token meter in over 14,000 messages [3], and BAGEN [9] finds agents poorly budget-aware. BATS [10] reports a budget tracker that helped. Ours holds only for Gemma 4 31B in this harness.

**Ablations here.** Thakur [15] ran single-run ablations of thinking, call limits and graph tools on 129 local tasks. Our adapter uses rejection-sampling fine-tuning [16] with LoRA [4].

## 3. Method

**Paired arms.** Most experiments run v2 and a variant in one session, on the same tasks, concurrently. Six of the 18 main runs (358 of 1,732 episodes) and every run since 30 Oct used Kaggle's 4×L4, the scorer's hardware class; the rest used A100s. A time scale shrinks every cap (mostly by 0.55–0.85) to mimic the scorer's slower clock: 0.61 on A100, set so that v2's bench rate matched its public 0.22, and scaled by per-call latency elsewhere (L4: 0.75).

**Panels.** full54 is 54 tasks from four repositories (marshmallow, pvlib, pydicom, sqlfluff). Screens of 15–23 tasks, chosen beforehand, are mostly v2's coin-flip tasks.

**Rules and data.** Each run's decision rule was written down before the run. Readouts use resolved flags, durations, call and token counts, tool names, exit codes, error categories, and shell commands reduced to a category and a masked skeleton (for one variant, a pattern match over the command text). We never opened hidden tests, reference patches or held-out tasks.

**Scale.** The main measurements are 1,732 episodes in 18 runs, 1,246 of them fully traced. Eight later runs add 492 traced episodes, and three adapter runs add 324.

## 4. The noise floor

@@FIG:fig1_per_task_rates:1@@
*Figure 1. v2's success rate per development task (677 episodes); the noise comes from the 17 in the middle.*

- **Where the noise sits.** v2 never solved 33 tasks and always solved 4. The other 17 are coin flips, solved 7% to 84% of the time.
- **Run to run.** v2's nine full54 counts were 13, 10, 10, 12, 11, 14, 14, 14, 12 (mean 12.2, SD 1.6).
- **Copy against copy.** Three runs of v2 against a byte-identical copy on 20 tasks came out −3, −1 and −2.

**The power model.** Each task gets its own success rate (weak empirical-Bayes prior), and the net between two arms is computed exactly by convolution; a treatment shifts every task's log-odds equally. The model's single-arm SD, 2.0, lies inside the 95% interval for v2's observed 1.6 (1.1–3.1).

| Design | Net needed for 5% false positives | Power at +2/54 | Power at +4/54 |
|---|---|---|---|
| 20 tasks × 1 pair | +5 | 12% | 26% |
| full54 × 1 | +6 | 12% | 31% |
| full54 × 2 | +8 | 20% | 55% |
| full54 × 4 | +10 | 40% | 86% |

@@FIG:fig2_power:2@@
*Figure 2. Power at a 5% false-positive rate, by number of paired full54 runs (per-task model).*

**Pairs needed for 80% power at 5% false positives:** 4 for +4/54, 14 for +2/54, 54 for +1/54. A full54 pair costs up to 14 of Kaggle's 30 weekly GPU-hours. A 20-task coin-flip screen has about a full54 pair's power at 37% of the compute.

**Decision rules.** Our confirmation rule, two full54 pairs pooled at +3 or more, passes a do-nothing change 27% of the time and catches a real +2 64% of the time. It is a harm filter, not a proof. A +2/54 gain is worth about 0.03 on the expected private score.

## 5. The leaderboard is max-of-N

**Inputs.** Four single hosted draws of the exact v2 bundle: ours (11/58), another account's (9), and a third account's two (≤ 8 each, 21–22 Oct, during a scorer incident staff acknowledged).

**The model.** We shift section 4's per-task rates to fit the draws by maximum likelihood; sensitivity runs add a run-level shift shared by both halves.

**Results.**
- v2's hosted mean is 8.5/58 (0.146; 95% interval 0.11–0.18), SD about 2 tasks per draw. Without the incident-window draws it is 10.0/58 (0.173).
- The best of 23 draws averages 12.4/58 (0.21), consistent with the author's 23 development entries topping out at 0.22.
- 11% of v2-class teams with 17 entries reach 0.24 (14/58; sensitivity 11–58%).

**Against the board.** If all 246 teams at 0.20 or above on 26 Oct ran v2-class bundles with 17 entries, about 119 would sit at 13/58 or above and 41 at 14 or above. The board had 48 and 4. Nothing at the top needed a better agent; most teams were below v2-class or had fewer draws, so the model bounds luck from above. On 8 Nov the pattern held across all 5,127 teams: median entries per team were 4, 10, 14, 19.5 and 23 at best scores of 0.15, 0.18, 0.20, 0.22 and 0.24 (entry count may also track effort).

@@FIG:fig3_max_of_n:3@@
*Figure 3. Left: expected best public score of N hosted v2-class draws. Right: teams at or above each score on 26 Oct, against the model (17 entries per team).*

**The 0.29.** On 29 Oct a team with 18 entries posted 17/58. Under the main model a v2-class team with 18 entries gets there 0.1% of the time, but some team among the 306 at 12/58 or above would with probability 0.41. Under every setting that keeps section 4's per-task differences, luck puts more teams at 15–16 than at 17 or above: 25 to 1 under the main model, 2 to 1 under the most generous. On 10 Nov there were none at 15–16. So it is probably a real change. Its author has not published a method.

**Reading.** Under max-of-N, the public board rewards entry count as much as quality, and says little about which of a team's similar entries will do better privately. Choosing finals by public score is choosing mostly on noise.

## 6. Instructions are not limits

We measured from step metadata whether the agent followed each line of its own prompt, only on arms whose prompt has the exact text. Our call counter reproduces all 8,498 harness `(used/max)` warnings using one rule calibrated on them.

| Prompt line | Followed | Same run, without the line |
|---|---|---|
| Edit right after the budget warning | 0 / 52 | 0 / 26 |
| Edit when 4 calls remain | 8 / 53 | 6 / 55 |
| After an edit-argument error, do not retry the edit tool | 0 / 7 | 0 / 2 |
| Never prototype a fix with `python -c` | 103 / 148 | 107 / 148 |
| Give `read_file` a line range (calls) | 371 / 417 | 319 / 408 |
| Read at most 60 lines (ranged calls) | 325 / 371 | 272 / 319 |
| Edit a source file by call 12 | 301 / 1,061 | none: in every v2 arm |

@@FIG:fig4_instructions:4@@
*Figure 4. Share of applicable episodes following each per-episode prompt line, including bans with no same-run control; the bottom group counts shell-only file writes (two 23-task pairs).*

**What it shows.** Only the line-range rule shows a difference, halving open-ended reads without ending them. Two of the other cues arrive in the current tool result, so memory is not the problem. Bans on actions the model rarely takes hold at 84–100% (Figure 4), but obedience and habit look alike: the graph tools got 0 calls in 990 episodes that banned them, and in 8 of 8 that recommended them.

**A ban against a habit.** We cut v2 to shell, status and submit, and asked for every edit as a quoted-heredoc Python script, not `python -c`. Over two 23-task pairs, 60 of 74 file writes were `python -c` one-liners, and none used a Python heredoc. v2's own arm, which has an edit tool, used `python -c` for 5 of 107 writes. Without the tool, the model fell back on its next habit. It never called a removed tool.

**Enforced limits.** The call cap was never exceeded (0 of 1,732 episodes; 536 over-cap calls in traced episodes were refused), and no traced episode called a tool after the time cap (0 of 1,246). The harness's `budget_warning` is a message, not a limit: of 277 v2 episodes that reached it without an edit, 5% edited next and 50% never did.

**Reading.** To change what this agent does, change what the harness allows.

## 7. Twenty variants, two positive estimates

Pooled against v2, under the null that both arms share v2's per-task rates:

| Variant | Paired runs | Pooled net | P(≥ net, no effect) |
|---|---|---|---|
| **32 tool calls instead of 28 (c32)** | 6 | **+16** | **0.01** |
| 32 calls, trimmed prompt | 1 | +1 | 0.42 |
| 32 calls with a 7-minute cap | 1 | 0 | 0.58 |
| Temperature 1.0 / 0.4 | 1 / 1 | 0 / −3 | 0.57 / 0.89 |
| Per-turn thinking cap 1,024 / 2,048 | 1 / 1 | −1 / −2 | 0.72 / 0.84 |
| Check-proof section / with 32 calls | 1 / 1 | −1 / −5 | 0.70 / 0.97 |
| 6-minute cap, thinking 2,048, shorter output | 1 | −5 | 0.97 |
| Compaction notes / action-rules prompt | 1 / 3 | −4 / −6 | 0.96 / 0.91 |
| Locator skill / skill probe | 1 / 1 | −2 / −6 | 0.81 / 0.99 |
| Two sub-agents (scout, then fixer) | 1 | −6 (−5 against v2's copy) | 0.995 |

**Later results.** Line-range file reads: +6 over two 23-task pairs (+2, +4), all from three pydicom tasks won twice. Shell-only interface: −5 over two 23-task pairs (0, −5). A LoRA adapter fine-tuned on v2's solved trajectories: −5 over two full54 pairs (+1, −6). On an older base, an adapter scored +1 in one pair.

**What the table says.** Among fifteen tests, chance gives one at p = 0.01 about one time in six. c32's runs went −3, +8, +3, +3, +1, +4 (the fourth a 16-task screen); dropping the +8 leaves +8 (p = 0.12). The last two, a confirmation under a rule fixed in advance, passed at +5 (v2's arm scored 10 and 8; mean 12.2); no effect does that 13% of the time. c32 also moves the harness warning from call 18 to 22, a confound. No other variant in the table estimates above +1. Five negative nets come from three runs whose v2 arm scored 14, so we do not claim they hurt.

## 8. The wall prices every lever

**Finished or timed out.** On the bench, time-capped episodes never resolve (0 of 548).

| Bundle | Bench time vs v2 | Hosted outcome |
|---|---|---|
| Budget-fit (v2's ancestor) | 0.925 | finished twice |
| v2 | 1.00 | finished five times |
| 28 calls with edit skills | 0.96–0.98 | timed out |
| 32 calls (c32) | 1.00–1.03 | finished 1 of 10 (0.15) |
| 32 calls, trimmed prompt | 0.98–1.01 | timed out |
| 32 calls with a 7-minute cap | 0.915 | finished twice (0.15, 0.15) |

@@FIG:fig5_wall:5@@
*Figure 5. Bench time relative to v2 (point or range) and hosted outcome. v2's five finishes: ours, three draws on two other accounts (two during the scorer incident) and the author's 0.22.*

**The cliff** sits within a few percent of v2's time, and bench time does not order the outcomes: the edit-skills bundle (0.96–0.98) timed out while v2 finished. Bench averages are also too noisy to place a bundle (a paired full54 time difference has a 95% half-width of 4–7%). Scorer drift alone is unlikely to explain c32: the 7-minute variant finished twice in the same period.

**Paying for calls with time.** Two cuts were meant to make c32 fit: 7 minutes (net 0 on a 20-task screen; it finished twice) and 7.5 minutes (−3 over two 23-task pairs). Pooled, −3 over 66 paired tasks has probability 0.02 if the cuts kept all of c32's estimated gain, and 0.10 if they kept half. Why is open: no solved c32 episode made its last edit after 7.5 minutes.

**Thinking caps buy little time.** In two clean pairs, a per-turn cap of 1,024 or 2,048 tokens cut tokens per turn 7–8% but added 3–8% more turns, so agent time fell only 0.9–2.7%. A concurrent 297-task pair at 2,048 found 8% [12]. Thinking off ran about 3× faster in one contestant's 12-task test [6], but resolved 23 tasks against 48 in another's 129-task single run [15].

**Adapters pay a per-token toll.** At the scorer's vLLM [8] flags, LoRA decoding is 14.7% slower at rank 8 and 18.5% at rank 32. Generation is about 80% of the agent loop, so an adapter must cut generated tokens by about 13–16% to break even. Our v2 adapter cut calls about 12% but hit the time cap more often (82 against 66 episodes) and lost 5 solves, under wider bench serving flags (a 20% toll) and a time scale 20% tighter than intended. No adapter has been tested on tasks at the scorer's flags.

## 9. Limitations and transfer

- **Four repositories.** The hidden set uses others, and the noise model borrows its heterogeneity from these four.
- **Bench against hosted.** v2 solves 0.22 on the bench against 0.15–0.17 hosted. Our time scale was calibrated to v2's public 0.22, a best of 23 draws (section 5), so the bench is too generous with time. That favours levers that need time, and may be why c32 gained on the bench and mostly timed out hosted.
- **Proxies.** Instruction-following is measured from tool names, exit codes, call positions and command patterns, not intent. Counts are episodes, and tasks repeat across runs.
- **Replays.** Time estimates for untested changes replay old traces, made under another budget.

**What transfers.** For any fixed-model agent under a compute budget: plan power in compute and screen on coin-flip tasks; pool paired runs against one baseline and pick finals on the pooled estimate; change behaviour through the harness; price each lever against the time budget first.

No amount of polish turns a small denominator into a large one.

## References

1. E. Ariño de la Rubia, S. Pafka. Identical Runs, Different Results: Benchmarking AI Coding Agents on Open-Weight Models. arXiv:2609.33812, 2026.
2. A. Blum, M. Hardt. The Ladder: A Reliable Leaderboard for Machine Learning Competitions. arXiv:1502.04585, 2015.
3. S. Hariri. Coding agents ignore their own budgets. Ramp Labs, 21 April 2026. https://labs.ramp.com/research/coding-agents-ignore-spend/
4. E. J. Hu et al. LoRA: Low-Rank Adaptation of Large Language Models. arXiv:2106.09685, 2021.
5. C. E. Jimenez et al. SWE-bench: Can Language Models Resolve Real-World GitHub Issues? ICLR 2024. arXiv:2310.06770.
6. Z. Kirchner. Check your agent config locally before you submit. Kaggle discussion 752671, Gemma 4 Developer Agent competition, October 2026.
7. H. Kumar. How noisy is the public score? 58 tasks, 1 task = 0.017 (simulation + leaderboard stats). Kaggle discussion 753524, Gemma 4 Developer Agent competition, October 2026.
8. W. Kwon et al. Efficient Memory Management for Large Language Model Serving with PagedAttention. SOSP 2023. arXiv:2309.06180.
9. Y. Lin et al. BAGEN: Are LLM Agents Budget-Aware? arXiv:2606.00198, 2026.
10. T. Liu et al. Budget-Aware Tool Use Enables Effective Agent Scaling. arXiv:2511.17006, 2025.
11. E. Miller. Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations. arXiv:2411.00640, 2024.
12. Mobassir. Why Your Leaderboard Can't See a 3-Point Gain. Kaggle notebook (companion to a paper-track writeup), https://www.kaggle.com/code/mobassir/why-your-leaderboard-can-t-see-a-3-point-gain, 10 November 2026.
13. R. Roelofs et al. A Meta-Analysis of Overfitting in Machine Learning. NeurIPS 2019.
14. S. Singh et al. The Leaderboard Illusion. arXiv:2504.20879, 2025.
15. A. Thakur. Gemma 4 agent experiments: sampling, thinking, time limits, and tool ablations. Kaggle discussion 746250, Gemma 4 Developer Agent competition, 2026.
16. Z. Yuan et al. Scaling Relationship on Learning Mathematical Reasoning with Large Language Models. arXiv:2308.01825, 2023.
17. I. Zharov. Gemma 4 | Budget-Aware Coding Agent v2. Kaggle notebook, https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2, 2026.

**AI assistance.** AI assistants did much of this work under the author's direction. Anthropic's Claude and OpenAI's Codex built and ran the experiment tooling and the analyses, Claude drafted the text, and Codex and Google's Gemini reviewed plans and drafts. Every number comes from our own runs and logs and was checked by script; the attached notebook reproduces the noise, power and leaderboard models from per-task summary data with task ids masked.
