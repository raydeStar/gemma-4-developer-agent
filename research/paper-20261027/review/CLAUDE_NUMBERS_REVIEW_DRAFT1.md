# Numbers review of PAPER_DRAFT.md, draft 1 (4 Nov 2026, Claude)

**Draft reviewed:** `research/paper-20261027/PAPER_DRAFT.md` at commit **f992be9a** (`git diff f992be9a -- PAPER_DRAFT.md` is empty, so the working file is that commit). Body = title (L12) to the end of section 9 (L255).

**Scope:** every number in the body, the figures, open items 4, 5, 6, 6a, 6b and the two closed source markers, the method claims in sections 2 and 5, and the word count. CPU only. No inference, GPU, model services, Docker, Kaggle CLI/API or uploads. Run traces were read only through `research/paper-20261027/runs.py` and `research/r21-reset-20261026/extract_runs.py`, plus `edit_shape.py` as instructed. Nothing was printed beyond counts. I did not open hidden tests, reference patches, `fastapi_14482` material, holdout content, or any file under `review/` other than my own.

**Scripts re-run** from the repo root with `python -I`. After each run I recorded `git status --short research/paper-20261027` and `git diff --stat`, then ran `git checkout -- <json>`:

| Script | Exit | `git status --short research/paper-20261027` | `git diff --stat` | Re-run JSON vs committed |
|---|---|---|---|---|
| `c1_power.py` | 0 | (empty) | (empty) | byte-identical |
| `c2_maxofn.py` | 0 | (empty) | (empty) | byte-identical |
| `c3_activation.py` | 0 | (empty) | (empty) | byte-identical |
| `c6_thinking.py` | 0 | (empty) | (empty) | byte-identical |
| `c7_edit_failures.py` | 0 | (empty) | (empty) | byte-identical |
| `c32_pooled.py` | 0 | (empty) | (empty) | byte-identical |
| `eval/dev-loop/20261031-v2-shell/edit_shape.py <T1 pair 1 root>` | 0 | (empty; writes stdout only) | (empty) | stdout identical to `edit-shape-pair1.json` |

No script failed, and no JSON changed.

**New files (mine):** `review/numbers_review_check.py` (recounts, cited below as **H§n** for its output section n) and `review/word_count.py`. Both are read-only and print counts only. Re-run them to reproduce: `python -I research/paper-20261027/review/numbers_review_check.py`.

**Other files:**
- `review/claude_review_checks.py` and `review/CLAUDE_ARGUMENTS_REVIEW_DRAFT1.md` appeared in this folder during the session. I did not write them and did not open them.
- My helper imports `c2_maxofn` and `c3_activation`, which probably wrote the git-ignored caches `P/__pycache__/c2_maxofn.cpython-311.pyc` and `c3_activation.cpython-311.pyc` (`.gitignore` l.29).

**Abbreviations:**
- `P/` = `research/paper-20261027/`; c1, c2, c3, c6, c7, c32 = `P/c*_….json`; FD = `P/figures/figure-data.json`
- FRI = `eval/dev-loop/20261030-friday/README.md`; C7M = `eval/dev-loop/20261026-c32-7m/`
- FR = `research/r21-reset-20261026/FRONTIER_2026-10-26.md`; AN = `research/r21-reset-20261026/analysis.json`
- EXT = `research/r21-reset-20261026/EXTERNAL_2026-10-26.md`; ASM = `research/r21-reset-20261026/ASSESSMENT_AND_PLAN_2026-10-26.md`
- ES = `eval/dev-loop/20261031-v2-shell/edit-shape-pair1.json`; CG17 = `research/candidate-grades-20261017.md`
- HM = `research/strategy-reset-20261026/hosted-metadata-20261027T143627Z.json`; LS = `eval/dev-loop/20261030-lora-speed/README.md`
- r14 = `research/r14-v2-time-audit-20261021.md`; r20 = `research/r20-drawing-board-assessment-20261024.md`; STATUS = `STATUS.md` (repo root)
- L*n* = a line of the draft.

---

## Findings, ranked

**Totals: 5 MUST FIX, 13 SHOULD FIX, 16 COULD.**

### MUST FIX (wrong or unsupported number)

| # | Where | Finding | Evidence | Fix |
|---|---|---|---|---|
| M1 | §2 L44–45 | **"Most runs used Kaggle's 4×L4" is wrong.** Of the 18 main runs, 6 were on L4 (358 of 1,732 episodes) and 12 on A100 (1,374 episodes). Adding the four later runs (all L4) gives 10 of 22 runs and 604 of 1,978 episodes. The three adapter runs were A100. | H§1 (`hw` per run), H§2; r14 l.16–17 (RFT runs on Vertex); v5l-rft `summary.json` `env.gpus` = A100-SXM4-80GB | e.g. "Most runs used Colab or Vertex A100s with a time scale; ten used Kaggle's 4×L4, the scorer's hardware class." |
| M2 | §7 L228 | **"Our two fine-tuned adapters cut calls by about 12% … hit the time cap more often (82 against 66 episodes) and lost solves."** These figures belong to one adapter, v2-rft, over its two runs: calls 22.3 → 19.6 per task (−12.1%), time-outs 66 vs 82, solves 20 → 15. The other adapter, v5l-rft, *gained* one solve (12 vs 11, §6 L187), and its call and time-cap counts are not measured anywhere I could find. The source is also missing from the §7 sources row. | CG17 l.57–60; r14 l.16–17 (v2 arms: 36 + 30 time-outs = 66); H§3 | "Our v2 adapter cut calls by about 12% over two runs but … (82 against 66 episodes) and lost 5 solves." Add CG17 to the sources. |
| M3 | §6 L193 | **"A fifth paired full54 run came in at +1."** One of the four earlier c32 runs (c32_r4) was a 16-task screen, so F2 run 1 is the *fourth* full54 run and the fifth paired run. The values are right (−3, +8, +3, +3, +1; pooled +12; p = 0.034). FRI l.375 and STATUS have the same slip. | c32 `runs[3].tasks` = 16; FR l.59 ("c32 r4 (L4, swing16)") | "A fifth paired run (the fourth on full54) came in at +1 …" |
| M4 | §2 L56, §5 L128, §9 L246 | **The stated readout fields cannot produce the §5 numbers.** The draft lists "resolved flags, error categories, durations, call and token counts, tool names, and exit codes", and §9 says "tool names, exit codes and call positions". Several §5 numbers instead come from regex classification of the agent's own shell command strings: 1,089/1,098, 188/225, 212/225 (Fig 4), and all of the boundary case (33/43, 0/43, "one asserted"). That classification is `extract_runs.cmd_meta` (category, masked token skeleton, `timeout N`) plus `edit_shape.py`, which regex-searches the full command text. The readers also use: per-step timestamps; harness `status`/`error_type`; the `budget_warning` (used/max) number; argument and message character lengths; `patch_chars`; vLLM metric deltas; the `write_file` filepath (c3 part 1); the trace `author` field (two-phase); and the run_command `error_message` text (`obs_cmd_meta`). | `research/r21-reset-20261026/extract_runs.py` docstring and `cmd_meta`/`obs_cmd_meta`/`parse_trace`; `P/c3_activation.py` docstring l.4–8; `edit_shape.py` `WRITE`/`shape` | List the fields, including "command category and masked command skeleton; for the shell-only case, a regex over the command text". This also bears on the owner's data-sharing question. |
| M5 | Fig 5 caption L209 vs §4 L99 | **v2's hosted finishes are counted two ways.** The caption says "v2's five finishes are our anchor upload plus four draws on other accounts". §4 (and c2) count four draws in total from three accounts, ours included: ours 11, icfoer 9, cosmorin ≤ 8 twice, so three on other accounts. The fifth finish must be either the author's 0.22 (a selected best of 23, which §4 deliberately leaves out) or a third cosmorin draw (EXT l.89 says "≤0.13 on three submissions", EXT l.15 says "twice"). Either the caption or §4/c2 is wrong. | c2 `draws_of_exact_v2` (4 entries); FD `fig5[5].hosted_attempts` = 5; `P/figures.py` fig5 comment ("four draws on other accounts … counted as 5"); EXT l.15, l.45, l.89 | Decide which draws count. If the author's 0.22 is the fifth, say so ("plus the author's best-of-23 0.22"). If cosmorin had three exact-v2 draws, c2's `DRAWS` and §4 need the extra ≤ 8 draw (the hosted-mean fit would fall slightly). |

### SHOULD FIX (rounding, ambiguity, weak source)

| # | Where | Finding | Evidence |
|---|---|---|---|
| S1 | §1 L35 | "The private board is a fresh run on 62." The sources say the hidden run is "~120 tasks in one 12 h run, so ~62 private", and that "public and private tasks run in the same evaluation". Private is the other half of the *same* run (c2 models that with a shared τ), and 62 is approximate. | EXT l.102, l.15 ("a fresh draw on the other half of the same run"); ASM l.49; `P/c2_maxofn.py` docstring (τ "shared by the public and private halves of one run") |
| S2 | §5 L128 | "8,498 of 8,498" is exact but needs two caveats. (a) The counter includes a rule (successful `run_skill_script` calls count) that `c3_activation.py` added *after checking it against these same warnings*. With extract_runs' plain `cnt`, it matches 7,602 of 8,498 (896 mismatches). (b) Only calls that carry a warning are checked: v2's warnings start at call 18, so the check covers the cumulative count at warning-bearing calls only. | H§4; `P/c3_activation.py` `is_counted` docstring l.89–91; c3 `WARN_GROUPS` ("warning from call 18") |
| S3 | §5 table L137 | The column is headed "Same-run control without the line", but its 25/54 ("stating 32 instead") comes from v2-cproof32. That arm ran in a *different* run (cproof) and also carries the check-proof prompt section, so it is neither same-run nor a one-line difference. The 25/54 value itself is right. | H§5; `P/C3_ACTIVATION.md` l.40 |
| S4 | §2 L51 | "Thirteen task ids were excluded by policy before any analysis; their rows are dropped unread." The 13 ids (fastapi 5, requests 4, rich 4) never appear in any panel used here: there are 0 excluded rows in `runs_extract.json`, the four later runs, the full54 and info23 task lists, and the c3 part-1 runs. So nothing was dropped. The code is also not "unread": `extract_runs.py` has no exclusion filter; `runs.py` filters after `_load_new` has parsed every trace; `c32_pooled.py` likewise; `edit_shape.py` has no filter at all. Only c3 part 1's `local_rows`/`bench_rows` skip before opening traces. The outcome is harmless; the wording is not accurate. | H§1, H§2, H§10; `P/runs.py` `runs()`/`_load_new`; `edit_shape.py` `main` |
| S5 | §7 L222 vs §8 L240 | The same k1024 pair gets two agent-time numbers. §7 says "agent time fell only 1–3%" (c6: −0.9% and −2.7%); §8 says "it came in at −0.75%" (FRI readout's summed agent time). −0.75% lies outside "1–3%". They are two definitions of agent time. | c6 `[0].all_paired.change_pct.seconds` = −0.9; FRI l.84 |
| S6 | §8 L240 | "Before each run, three language-model forecasters locked predictions." Three forecasters locked only for some runs (26 Oct c32-7m screen; optA). The c32-7m5 screen, T1 and the F2 confirm have an Anthropic prediction only. The quoted example (−6/−8/−8.5% vs −0.75%) is right. | C7M `README.md` l.92–99; FRI l.99–106, l.170, l.286, l.343–350 |
| S7 | §6 L182 | "Two sub-agents … −6 (a second copy in the same run: −5)." Both copies solved 2 of 20. Each is −6 against v2's first arm and −5 against its copy, so the −6/−5 contrast comes from the choice of control, not from the copies. Say "−6 against v2 (−5 against the v2 copy)", or give both copies against both arms. | H§9; `research/strategy-reset-20261027/CANDIDATE_GRADES_2026-10-27.md` l.24 ("−6, −6") |
| S8 | §7 L211 | "A paired 54-task time difference has a 95% interval about ±6–7% wide": ambiguous (half-width or width?) and uncited. The full54 per-run CIs have half-widths of about 4.0, 4.8 and 6.8 pp; the trajectory-noise model's paired SD of 3.2% gives ±6.3. | FR l.56–58, l.68; AN `A.c32_r1..r3.dur.ci` |
| S9 | Fig 4 caption L145 | The caption says "share of applicable episodes", but the bottom (shell-only) group's denominator is 43 file *writes*, not episodes. The figure's own group label says "(writes)". | FD `fig4["Shell-only variant, one pair (writes)"]` |
| S10 | Sources row §3 | The copy-against-copy runs are cited to "ASSESSMENT_AND_PLAN_2026-10-26.md §2.5". That file has no §2.5, and its §2 item 5 is about the leaderboard; −3, −1, −2 do not appear there. Use c1 `identical_arm_pairs` (or AN `A.null_repeats[*].agent.solves`: [9, 6], [8, 7], [11, 9]). | ASM l.38–56; c1 `identical_arm_pairs` |
| S11 | Sources row §7 | Hosted outcomes are cited to "hosted-metadata-*.json and the queue receipts under eval/packages/", but those files hold no outcome for 57671612 (anchor, 11/58), 57711443 and 57749966 (c32-7m, 0.15 each), or 57787070, 57821241 and 57890111 (c32 time-outs). The receipts and `upload-queue-ledger.jsonl` record uploads only, and the latest hosted-metadata snapshot (27 Oct 14:52 UTC) shows 57671612 PENDING. These six outcomes exist only in STATUS.md (l.10, 20, 46, 58) and FRI (l.168, 176). | HM; `research/strategy-reset-20261027/hosted-metadata-20261027T145242Z.json`; `eval/packages/v2-c32-20261024/upload-receipt-repeat*.json` |
| S12 | §4 L99 | The external v2 draws are thinly sourced. EXT says cosmorin's exact-v2 draws were "≤0.13 twice (10-21, 10-22)" (l.15) and "≤0.13 on three submissions" of "byte-identical v2-lineage packages" (l.89). Both dates fall in the staff-admitted scorer-failure window, 10-21 to ~10-23 (EXT l.16). c2's fit rests on these. | EXT l.15, l.16, l.89; c2 `DRAWS` |
| S13 | Preamble L3 (affects the limit) | "About 2,950 words … (whitespace count without markers or image links)." A raw whitespace count of the body without markers or image links is **3,254**, over the limit. About 2,953 is obtained only after dropping table pipes, separator rows and bare bullets/symbols. The margin is 47 words, and the 7 markers (47 tokens) are still to be resolved. See item 5. | `review/word_count.py` |

### COULD

| # | Where | Finding | Evidence |
|---|---|---|---|
| C1 | §3 L94 | "+2/54 moves the expected private score by about 0.03" has no cited source. My recomputation under c2's main model: the private single-draw mean goes 0.146 → 0.177 and the better-of-two 0.165 → 0.197, i.e. +0.031. The text is right; cite it. | H§8; `P/MEASUREMENTS_2026-10-27.md` l.234 |
| C2 | §3 L68 | The v2 full54 counts stop at nine runs, but F2 run 1 adds a tenth (v2 10/54). With it: mean 12.0, SD 1.70. | H§7 |
| C3 | §5 L148 | The "536 attempted over-cap calls" are from the 1,246 traced episodes (356 of them), not the 1,732 in the same sentence. | c3 `part3_enforced` (`refused_calls_BudgetExceeded`, `episodes_with_refusal`) |
| C4 | §7 L224 | "Episodes that used every call ran 5–7% slower": the values are 4.7% and 7.1%. "The saving appears only on episodes that would have hit the clock": think2048's early-ending episodes were also 3.0% faster. | c6 `[0..1].seconds_by_v2_ending` |
| C5 | §8 L235 | "17–24% of episodes" and "8–17 s" quote the v2 and c32 rows and leave out c32-7m (10%, 2.7 s). | c7 `*.share_with_failed_edit`, `mean_seconds_on_failed_edits_all_episodes` |
| C6 | §6 table header L168; §1 L37 | The table is headed "one change to v2" (and §1 says "every experiment below is a single change"). But fast6 changes the cap to 6 min, thinking to 2048, output to 4096 and edits the prompt. cproof32, c32-lean and c32-7m are two changes each. | `P/c6_thinking.py` `PAIRS` note; table labels |
| C7 | §2 L50 | "20- and 23-task screens": the main set also has 15- and 16-task panels (lean_r1, 30 rows; c32_r4, 32 rows). The 23-task panel is swing20 plus 3 canaries, so not all were "chosen … where v2's outcome varies". | H§1; FRI l.321 (`--canaries`) |
| C8 | Summary L18 | "Over five weeks we ran more than 1,700": the counted episodes run from 16 to 31 Oct (`summary.json` `started` fields). Five weeks is the project span (first hosted upload 26 Sep, HM). In total, 1,732 + 570 = 2,302 episodes are counted. | H§1–§3; HM (56565036, 26 Sep) |
| C9 | Summary L22 | "Harness-enforced limits are never exceeded": the 80-turn limit was never reached (max 71), so it is untested, not shown to hold. | `P/C3_ACTIVATION.md` l.103 |
| C10 | Fig 3 title | The title says "The public board's top is what repeated draws of a v2-class bundle produce", but its own right panel shows the model predicting 119/41/11 teams against an observed 48/4/0. The text (L118) says the top is thinner than luck. | FD `fig3` |
| C11 | Fig 2 vs Summary L20 | For the same two-pair design, Fig 2 shows "detected 20% of the time" (5% FPR, net ≥ +8) and the Summary says 64% (27% FPR, net ≥ +3). Both are right; the caption could link them. | c1 `power[full54,2]`, `our_rules` |
| C12 | Fig 5, §7 table | One axis mixes metrics: c32-7m is total duration on a 20-task screen; budget-fit is agent time from a cross-run chain; c32's range spans duration (+0.0%) and agent time (+3.0%). The v5c low end, 1.267, uses the rounded factor 1.37; the exact value is 0.925 × 1.3676 = 1.265. | AN `A.chain`, `A.c32_dur_change_mean_sd`; C7M `readout.json` |
| C13 | §5 L139 | 990/990 for the graph-tool ban has no no-instruction baseline. The tools also got 0 calls when the prompt *recommended* them (bf-graph10, 8/8), so the 990/990 may show habit, not obedience. | `P/C3_ACTIVATION.md` l.63 |
| C14 | §4 L110, L122 | "About 0.1%" is 0.12%. The six c2 settings have log-likelihoods within 0.46 of each other (−5.438 to −5.892) on four draws, so the data do not single out the "main model" that gives the low end of 0.12%–13.2% (and 11%–58%). | c2 `models[*].loglik`, `leader_029_p_best_of_18_ge_17` |
| C15 | §6 L187, §7 L228 | Both v2-rft runs ran at a delivered hosted-equivalent time scale of 0.486–0.487, against the 0.61 calibration. That is about 20% tighter than the other runs, and it partly explains the time-outs. | r14 l.16–17; CG17 l.57 |
| C16 | §2 L43 | "Each experiment runs v2 and one variant": bf_l4 and bf_colab have no v2 arm (budget-fit vs v5l), and several sessions ran two variants plus a v2 copy (notes_think, cproof, locator). | H§1; c3 `part3_enforced` bundles |

---

## 1. Per-number table

Verdicts: MATCH; ROUNDING (my value rounds to the draft's with a small loss, or the draft rounds loosely); MISMATCH; NO SOURCE.

| ID | § (line) | Draft | Mine | Source | Verdict |
|---|---|---|---|---|---|
| 1 | Summary L16 | Gemma 4 31B (QAT, W4A16) | `gemma-4-31b-it-qat-w4a16-ct` | `eval/kaggle-heldout-bench/out-v5/z/working/full54/summary.json` `config.model_handle` | MATCH |
| 2 | Summary L16; §1 L34 | 12-hour wall | 12 h | EXT l.102; HM `error_description` | MATCH |
| 3 | Summary L18 | five weeks | counted runs 16–31 Oct; project 26 Sep–31 Oct | run `summary.json` `started`; HM | NO SOURCE (C8) |
| 4 | Summary L18 | more than 1,700 episodes | 1,732 (+570 = 2,302) | c3 `part3_enforced`; H§1–§3 | MATCH |
| 5 | Summary L18 | 54 development tasks | 54 | c1 `tasks` | MATCH |
| 6 | Summary L20 | up to 3 tasks on a 20-task panel | max \|net\| 3 | c1 `identical_arm_pairs` | MATCH |
| 7 | Summary L20 | +2/54, 80%, 5%: about 14 runs | 14 | c1 `full54_pairs_for_80pct_power_at_5pct_fpr.E+2` | MATCH |
| 8 | Summary L20 | two pairs: 64% power at 27% FPR | 0.642, 0.27 | c1 `our_rules["confirm …"]` | MATCH |
| 9 | Summary L21 | hosted mean about 0.15 | 0.146 | c2 `models[0].mean_score` | MATCH |
| 10 | Summary L21 | best of 23 about 0.21 | 12.37/58 = 0.213 | c2 `models[0].best_of_n.23.expected_best` | MATCH |
| 11 | Summary L23 | about twenty variants | 15 + 4 later = 19 | c1 `variants_vs_v2`; §6 L185–187 | MATCH |
| 12 | Summary L23 | timed out on every hosted attempt | 0 of 4 finished (5th pending) | HM (57605562); STATUS l.10, 20, 46 | MATCH (weak source, S11) |
| 13 | §1 L35 | 58 public tasks | 58 | EXT l.35 | MATCH |
| 14 | §1 L35 | private: fresh run on 62 | ~62, same run | EXT l.102; ASM l.49 | MISMATCH (S1) |
| 15 | §1 L37 | public 0.22 | 0.22 | FR l.37; EXT l.45 | MATCH |
| 16 | §1 L37 | 28 calls / 8 min / 4,096 thinking | 28 / 8 / 4096 | `submissions/ext-budgetaware-v2/eval_config.yaml` l.3–4; `configs/sampling.yaml` l.5 | MATCH |
| 17 | §1 L39 | about 30 GPU-hours a week | 30 quota-h | STATUS l.14 | MATCH |
| 18 | §2 L44 | most runs on 4×L4 | 6/18 runs; 358/1,732 episodes | H§1 | MISMATCH (M1) |
| 19 | §2 L46 | time scale mostly 0.55–0.85 | 0.549–0.85 (bf runs 1.0) | H§1 | MATCH |
| 20 | §2 L46 | A100 0.61 so that v2 = public 0.22 | 0.61; 12/54 = 0.22 | `eval/dev-loop/prepare_screen.py` docstring l.26 | MATCH |
| 21 | §2 L46 | L4: 0.75 | 0.61 × 1.237 = 0.755 | `eval/dev-loop/20261024-c32/READOUT_2026-10-24.md` l.83–85 | MATCH |
| 22 | §2 L49 | 54 tasks, four repositories | 54; marshmallow/pvlib/pydicom/sqlfluff | H§10 | MATCH |
| 23 | §2 L50 | 20- and 23-task screens | also 15, 16 | H§1 | MATCH (C7) |
| 24 | §2 L51 | thirteen excluded ids | 13 | `experiments/process-v1/policy.json` `excluded_task_ids` | MATCH (S4 wording) |
| 25 | §2 L58 | 1,732 episodes in 18 runs | 1,732; 18 | H§1 | MATCH |
| 26 | §2 L58 | 1,246 with full traces | 1,246 | H§1 | MATCH |
| 27 | §2 L58 | four later runs, 246 traced | 108 + 46 + 46 + 46, all traced | H§2 | MATCH |
| 28 | §2 L58 | three adapter runs add 324 | 108 local (untraced) + 2 × 108 private | H§3; r14 l.16–17; CG17 l.57 | MATCH (216 not verifiable locally) |
| 29 | §3 L62 | v2 at least nine times on 54 | 9 (10 with F2 run 1) | c1 `v2_full54_counts.runs`; H§7 | MATCH |
| 30 | Fig 1 L65 | 677 episodes | 677 | c1 `episodes`; FD `fig1.episodes` | MATCH |
| 31 | Fig 1 L65; §3 L67 | 17 middle tasks | 17 | FD `fig1.coin_flips` | MATCH |
| 32 | §3 L67 | never solved 33 | 33 | FD `fig1.never` | MATCH |
| 33 | §3 L67 | always solved 4 | 4 | FD `fig1.always` | MATCH |
| 34 | §3 L67 | 7% to 84% | 6.7%–84.2% | FD `fig1.coin_flip_raw_range` | MATCH |
| 35 | §3 L68 | 13, 10, 10, 12, 11, 14, 14, 14, 12 | same | c1 `v2_full54_counts.runs[].solved` | MATCH |
| 36 | §3 L68 | mean 12.2, SD 1.6 | 12.22, 1.64 | c1 `v2_full54_counts.mean`, `.sd` | MATCH |
| 37 | §3 L69 | three copies on 20 tasks: −3, −1, −2 | −3 (notes_think), −1 (twophase), −2 (v2act_screen) | c1 `identical_arm_pairs` | MATCH (cited source wrong, S10) |
| 38 | §3 L74 | paired full54 SD 2.9 | 2.89 | c1 `power[full54,1].null_sd` | MATCH |
| 39 | §3 L74 | 2.0 vs 1.6 | 2.04 vs 1.64 | c1 `v2_full54_counts.model_single_arm_sd`, `.sd` | MATCH |
| 40 | §3 L78 | 20×1: 2.6 / +5 / 12% / 26% | 2.57 / 5 / 0.120 / 0.260 | c1 `power[swing20,1]` | MATCH |
| 41 | §3 L79 | full54×1: 2.9 / +6 / 12% / 31% | 2.89 / 6 / 0.115 / 0.305 | c1 `power[full54,1]` | ROUNDING (half-up on .5) |
| 42 | §3 L80 | ×2: 4.1 / +8 / 20% / 55% | 4.08 / 8 / 0.198 / 0.548 | c1 `power[full54,2]` | MATCH |
| 43 | §3 L81 | ×4: 5.8 / +10 / 40% / 86% | 5.77 / 10 / 0.399 / 0.864 | c1 `power[full54,4]` | MATCH |
| 44 | §3 L82 | ×8: 8.2 / +14 / 62% / 99% | 8.16 / 14 / 0.619 / 0.986 | c1 `power[full54,8]` | MATCH |
| 45 | §3 L88–90 | +4 → 4; +2 → 14; +1 → 54 | 4; 14; 54 | c1 `full54_pairs_for_80pct_power_at_5pct_fpr` | MATCH |
| 46 | §3 L92 | ≥ +3 rule: 27% / 64% | 0.27 / 0.642 | c1 `our_rules` | MATCH |
| 47 | §3 L94 | +2/54 → about 0.03 private | +0.031 | H§8 | ROUNDING / no cited source (C1) |
| 48 | §4 L99 | four draws, three accounts: 11, 9, ≤ 8, ≤ 8 | same | c2 `draws_of_exact_v2`; EXT l.15 | MATCH (weak source, S12) |
| 49 | §4 L108 | 8.5/58 (0.146) | 8.47 (0.146) | c2 `models[0].mean_solves_of_58`, `mean_score` | MATCH |
| 50 | §4 L108 | 95% 0.11–0.18 | 6.44–10.59 → 0.111–0.183 | c2 `models[0].mean_95pct_interval` | MATCH |
| 51 | §4 L108 | about 2 tasks SD | 1.96 | c2 `models[0].sd_solves` | MATCH |
| 52 | §4 L109 | best of 23: 12.4/58 (0.21) | 12.37 | c2 `models[0].best_of_n.23` | MATCH |
| 53 | §4 L109 | author's 23 entries, top 0.22 | 23, 0.22 | EXT l.45 | MATCH |
| 54 | §4 L110 | 0.24 = 14/58 | 14/58 = 0.241 | EXT l.28 | MATCH |
| 55 | §4 L110 | about 11% with 17 entries | 0.111 | c2 `models[0].best_of_n.17["P(best>=14)"]` | MATCH |
| 56 | §4 L110 | sensitivity 11–58% | 0.111–0.576 | c2 `models[*]` same field | MATCH |
| 57 | §4 L112 | 246 teams at ≥ 0.20 | 4 + 44 + 198 | c2 `board_26_oct` | MATCH |
| 58 | §4 L112 | about 119 at ≥ 13; about 41 at ≥ 14 | 118.9; 40.6 | c2 `models[0].board_check.17` | MATCH |
| 59 | §4 L112 | board 48 and 4 | 48; 4 | FD `fig3.teams_at_or_above_observed_26oct` | MATCH |
| 60 | §4 L120 | private about 0.165 (better of two on 62) | 0.165 | c2 `models[0].private_better_of_2` | MATCH |
| 61 | §4 L122 | 29 Oct, 0.29 (17/58) | 17/58, 29 Oct 08:07 UTC | `research/leaderboard-20261030/FINDINGS_2026-10-30.md` l.11 | MATCH |
| 62 | §4 L122 | three tasks above 0.24 | 17 − 14 = 3 | same l.11–13 | MATCH |
| 63 | §4 L122 | 18 entries, about 0.1% | 18; 0.119% | same l.11; c2 `models[0].leader_029_p_best_of_18_ge_17` | ROUNDING |
| 64 | §4 L122 | most generous 13% | 13.2% | c2 `models[5]` same field | MATCH |
| 65 | §4 L122 | no team at 15 or 16 | 0 | FINDINGS l.12 | MATCH |
| 66 | §5 L128 | 8,498 of 8,498 | 8,498/8,498 (plain counter 7,602) | c3 `budget_counter_check …`; H§4 | MATCH (S2) |
| 67 | §5 L133 | 301/1,061 (28%) | 301/1,061 (0.284) | c3 `part2_instructions.edit_by_call_12.arms_total` | MATCH |
| 68 | §5 L134 | scout ≤ 10 calls: 3/40 | 1 + 2 of 40 | c3 `part2_twophase.*.scout_le_10_calls` | MATCH |
| 69 | §5 L135 | 0/52; control 0/26 | 0/52; 0/26 | c3 `cproof_edit_after_first_warning` `arms_total`, `baseline_same_run_v2_total` | MATCH |
| 70 | §5 L136 | 8/53; control 6/55 | 8/53; 6/55 | c3 `act_edit_when_4_left` | MATCH |
| 71 | §5 L137 | 57/105 at ≤ 28 | 57/105 | c3 `prompt_says_28_calls_cap_is_higher.arms_total` | MATCH |
| 72 | §5 L137 | stating 32: 25/54 | 25/54 (cproof run) | H§5 | MATCH (label wrong, S3) |
| 73 | §5 L139 | graph tools 990/990 | 990/990 | c3 `never_graph_tools.arms_total` | MATCH (C13) |
| 74 | §5 L140 | full suite 1,089/1,098 | 1,089/1,098 | c3 `no_full_suite.arms_total` | MATCH |
| 75 | §5 L141 | timeout prefix 188/225 | 188/225 | c3 `use_timeout_150.arms_total` | MATCH |
| 76 | §5 L142 | named first call 33–81%, four prompts | 18/54, 3/8, 43/54, 44/54 | c3 `locator_first_call`, `part1_reverify.bf_graphfirst_mandatory_first_call`, `probe_first_call`, `v5l_first_call` | MATCH |
| 77 | Fig 4 L145 | one 23-task pair | 23 tasks | H§2; ES | MATCH (caption unit, S9) |
| 78 | §5 L148 | 0 of 1,732 over the call cap | 0 | c3 `part3_enforced[*].calls.episodes_over_cap` | MATCH |
| 79 | §5 L148 | 536 over-cap calls all refused | 536 (in 356 traced episodes), 0 counted | c3 `part3_enforced[*].calls` | MATCH (C3) |
| 80 | §5 L149 | 0 of 1,246 after the time cap | 0 | c3 `part3_enforced[*].time["tool_calls_emitted_after_cap (from t0)"]` | MATCH |
| 81 | §5 L150 | 277 episodes; 5%; 50% | 277; 14 (5.1%); 139 (50.2%) | c3 `part2_warning_to_edit["v2 (cap 28 …)"]` | MATCH |
| 82 | §5 L152 | three tools | 3 | FRI l.319 | MATCH |
| 83 | §5 L153 | 33 of 43 writes `python -c` | 2 + 10 + 21 = 33 of 43 | ES `v2-shell` (re-run identical) | MATCH |
| 84 | §5 L154 | none heredoc; one asserted | 0; 1 | ES `by_shape_and_outcome`, `run_command_writes_asserting_a_count` | MATCH (regex proxy) |
| 85 | §5 L155 | never called a removed tool | 0 | `eval/dev-loop/20261030-friday/readout-info23-v2-shell.json` `mechanism[0].v2-shell.undeclared_tool_calls` | MATCH |
| 86 | §6 L170 | c32: 4 / +11 / 0.03 | 4 / +11 / 0.03 | c1 `variants_vs_v2.v2-c32` | MATCH |
| 87 | §6 L171 | trimmed: 1 / +1 / 0.42 | +1 / 0.418 | `…v2-c32-lean` | MATCH |
| 88 | §6 L172 | 7-min: 1 / 0 / 0.58 | 0 / 0.577 | `…v2-c32-7m` | MATCH |
| 89 | §6 L173 | temp 1.0 / 0.4: 0 / −3; 0.57 / 0.89 | 0 (0.569) / −3 (0.888) | `…v2-t10`, `…v2-t04` | MATCH |
| 90 | §6 L174 | check-proof: −1 / 0.70 | −1 / 0.699 | `…v2-cproof` | MATCH |
| 91 | §6 L175 | thinking 1,024 / 2,048: −1 / −2; 0.72 / 0.84 | −1 (0.72) / −2 (0.837) | `…v2-k1024`, `…v2-think2048` | MATCH |
| 92 | §6 L176 | locator: −2 / 0.81 | −2 / 0.808 | `…v2-locator` | MATCH |
| 93 | §6 L177 | notes: −4 / 0.96 | −4 / 0.962 | `…v2-notes` | MATCH |
| 94 | §6 L178 | cproof32: −5 / 0.97 | −5 / 0.972 | `…v2-cproof32` | MATCH |
| 95 | §6 L179 | 6-min + 2,048: −5 / 0.97 | −5 / 0.972 | `…v2-fast6` | MATCH (C6) |
| 96 | §6 L180 | action rules: 3 / −6 / 0.91 | 3 / −6 / 0.912 | `…v2-act` | MATCH |
| 97 | §6 L181 | skill probe: −6 / 0.99 | −6 / 0.988 | `…v2-skillprobe` | MATCH |
| 98 | §6 L182 | sub-agents: −6 / 0.995; copy −5 | −6 / 0.995; copy −6 vs v2, −5 vs v2-rep | `…v2-2phase`; H§9 | MATCH (S7) |
| 99 | §6 L185 | 7.5-min cap: −3 over two pairs | −1, −2 | FRI l.281, l.301; H§2 | MATCH |
| 100 | §6 L186 | shell-only: 0, first pair | 0 | readout-info23-v2-shell.json `pooled_net` | MATCH |
| 101 | §6 L187 | RFT on v2: −5 over two full54 | +1, −6 (3W/8L) | CG17 l.59–60; r20 l.28 | MATCH |
| 102 | §6 L187 | RFT on older base: +1 over one | 12 vs 11 (4W/3L) | H§3 | MATCH |
| 103 | §6 L190 | p = 0.03 among fifteen tests | 15 variants | c1 `variants_vs_v2` | MATCH |
| 104 | §6 L190 | positive in 3 of 4 runs | −3, +8, +3, +3 | c1 `variants_vs_v2.v2-c32.runs` | MATCH |
| 105 | §6 L193 | "fifth paired full54 run" | 4th full54 run, 5th paired run | c32 `runs[3].tasks` = 16 | MISMATCH (M3) |
| 106 | §6 L193 | −3, +8, +3, +3, +1; +12; p 0.034 | same | c32 `runs`, `pooled_net`, `p_null_net_ge_obs` | MATCH |
| 107 | §7 L201 | budget-fit 0.925, finished twice | 1 − 0.0749 = 0.925; 56967114 (0.15), 57312769 (0.12) | AN `A.chain.c32_r3_raw.bf_vs_v2`; HM | MATCH |
| 108 | §7 L202 | v2 1.00, anchor 11/58 | public 0.18 = 11/58 | FRI l.168 | MATCH (S11) |
| 109 | §7 L203 | skills ≈ 0.96–0.98, timed out | 0.925 × 1.0355–1.0603 = 0.958–0.981; 57278072 | AN `A.chain.v5l_vs_bf_L4_cap408`, `_L4_dur`, `_colab_dur`; HM | MATCH |
| 110 | §7 L204 | c32 ≈ 1.00–1.03, timed out ×4 | +0.01% duration, +2.98% agent time; 4 time-outs | AN `A.c32_dur_change_mean_sd[0]`, `B.pooled_traced["c\|K32\|T8.0\|A"].time_change`; HM; STATUS l.10, 20, 46 | MATCH |
| 111 | §7 L205 | trimmed ≈ 0.98–1.01, timed out | 0.979; 1.010; 57639992 | AN `A.lean_r1.dur.change`, `.dur_excl.change`; HM | MATCH |
| 112 | §7 L206 | 7-min 0.915 (total duration, 20-task screen); finished twice (0.15, 0.15) | 0.9146; 57711443 0.15, 57749966 0.15 | C7M `readout.json` `all.duration_change_pct` = −8.54; FRI l.176; STATUS l.58 | MATCH |
| 113 | Fig 5 L209 | v2: five finishes = anchor + four other-account draws | three other-account draws in §4/c2 | c2 `draws_of_exact_v2`; FD `fig5[5]` | MISMATCH (M5) |
| 114 | §7 L211 | 95% interval about ±6–7% | ±4.0 to ±6.8 per run; ±6.3 model | FR l.56–58, l.68 | ROUNDING / ambiguous (S8) |
| 115 | §7 L211 | 5 of 10 traced wins after 7.5/8 | 3/4 (r3) + 2/6 (r4) | H§6; FR l.17 | MATCH |
| 116 | §7 L214 | 7-min cap: 0 on 20-task screen | net 0 | C7M `README.md` l.77 | MATCH |
| 117 | §7 L215 | 7.5-min cap: −3 over two pairs | −3 | as ID 99 | MATCH |
| 118 | §7 L219 | tokens per turn −7–8% | −7.2%, −7.9% | c6 `[0..1].all_paired.tokens_per_step` | MATCH |
| 119 | §7 L220 | turns +3–8% | +7.8%, +3.0% | c6 `all_paired.change_pct.steps` | MATCH |
| 120 | §7 L221 | completion tokens −5% to +0% | +0.1%, −5.1% | c6 `all_paired.change_pct.tokens` | MATCH |
| 121 | §7 L222 | agent time −1–3% | −0.9%, −2.7% | c6 `all_paired.change_pct.seconds` | ROUNDING (S5) |
| 122 | §7 L224 | all-call episodes 5–7% slower | +4.7%, +7.1% | c6 `seconds_by_v2_ending.all_calls` | ROUNDING (C4) |
| 123 | §7 L224 | thinking off: 23 vs 48 of 129 | 23 vs 48 | EXT l.18, l.61 | MATCH (VERIFY marker open) |
| 124 | §7 L226 | rank-8 decode +14.7% | 25.98 → 29.80 ms | LS l.88 | MATCH |
| 125 | §7 L226 | first token +3.5% | 0.990 → 1.025 s | LS l.90 | MATCH |
| 126 | §7 L226 | generation ~80%; episodes ~12% | ~80%; ≈ 12% | LS l.95 | MATCH |
| 127 | §7 L228 | adapter must cut tokens ~15% | ≥ ~15% | LS l.97 | MATCH |
| 128 | §7 L228 | two adapters cut calls ~12% | one adapter: 22.3 → 19.6 (−12.1%) | CG17 l.60 | MISMATCH (M2) |
| 129 | §7 L228 | 82 against 66 episodes | 82 vs 66, v2-rft only | CG17 l.60; r14 l.16–17 | MISMATCH in attribution (M2) |
| 130 | §8 L235 | rejected edits in 17–24% of episodes | 17.3%, 18.5%, 24.3% (c32-7m 10.0%) | c7 `*.share_with_failed_edit` | ROUNDING (C5) |
| 131 | §8 L235 | 8–17 s per episode | 8.3, 8.6, 16.8 (c32-7m 2.7) | c7 `*.mean_seconds_on_failed_edits_all_episodes` | MATCH (C5) |
| 132 | §8 L236 | −2 pp (−15 to +11), 35 tasks | −2.2, [−14.6, +10.7], 35 | c7 `["v2 (as 27 Oct: …)"].within_task` | MATCH |
| 133 | §8 L237 | 36% vs 31% | 0.361 vs 0.312 | same row | MATCH |
| 134 | §8 L238 | writes failed 10/38 vs 22/47 | 10/38; 22/47 | ES (BudgetExceeded rows excluded) | MATCH |
| 135 | §8 L238 | 16% more turns | 589 → 683 (+16.0%) | readout-info23-v2-shell.json `mechanism[0]` | MATCH |
| 136 | §8 L238 | solved the same | 10 vs 10 | FRI l.392; H§2 | MATCH |
| 137 | §8 L240 | three forecasters before each run | three only for some runs | FRI l.99–106, l.343–350; C7M `README.md` l.92–99 | MISMATCH in scope (S6) |
| 138 | §8 L240 | −6%, −8%, −8.5%; result −0.75% | Codex −6, Anthropic −8, Google −8.5; −0.75 | FRI l.84, l.103–106 | MATCH |
| 139 | §9 L244 | four repositories | 4 | H§10 | MATCH |
| 140 | §9 L245 | bench about 0.22; hosted about 0.15 | 12.01/54 = 0.222; 0.146 | c1 `expected_v2_solves_full54`; c2 | MATCH |
| 141 | §9 L245 | public 0.22 is a best of 23 | 23 | EXT l.45 | MATCH |
| 142 | §9 L252 | detect only ~4/54 or larger | +4 needs 4 pairs | c1 | MATCH |

---

## 2. Figures

**figure-data.json vs the text.** Every plotted number in FD equals its JSON source and the draft text:
- **fig1:** 54 tasks / 4 / 17 / 33, 677 episodes, range 0.067–0.842. `per_task_raw_rate` equals c1 `solved/n` for all 54 tasks.
- **fig2:** the full54 power rows of c1, and `pairs_for_80pct` 54/14/7/4.
- **fig3:** mean 8.47; best-of-N curve; observed 48/4/0; expected 118.9/40.6/10.7.
- **fig4:** every pair equals c3 (and ES for the shell-only group).
- **fig5:** see the trace below.

Text/figure tensions: S9 (Fig 4 units), C10 (Fig 3 title), C11 (Fig 2's 20% vs the Summary's 64%) and M5 (Fig 5 caption).

**Labels and annotations against the data.** I viewed all five PNGs; every printed value matches FD.
- **Fig 1:** "4 always solved", "17 coin flips (7%–84%)", "33 never solved", "677 episodes (9–19 per task)".
- **Fig 2:** "Two pairs: a true +2 is detected 20% of the time" (0.198); "A true +2 needs ≈ 14 pairs"; end labels.
- **Fig 3:** "v2's hosted mean 8.5/58"; "Best of 23: 12.4/58 (0.21)"; bars 119/48, 41/4, 11/0.
- **Fig 4:** all 14 bar labels, from 28% (301/1061) to 0% (0/43).
- **Fig 5:** "finished ×2" (c32-7m, budget-fit), "finished ×5" (v2), "timed out ×4" (c32), single "timed out" on the other four.

The figure-data JSON changed from 297e3242 to f992be9a only in c32's `hosted_attempts`, 2 → 4 (`git diff 297e3242 f992be9a -- P/figures/figure-data.json`).

**Figure 5 values typed by hand in `P/figures.py`, traced to primary sources:**

| Bundle | figures.py | Primary source | My value | Verdict |
|---|---|---|---|---|
| 32 calls, 7-min cap | 0.9146; finished, 2 | C7M `readout.json` `all.duration_change_pct` −8.54; FRI l.176 (57711443 0.15); STATUS l.58 (57749966 0.15) | 0.9146; 2 finishes | MATCH (outcomes only in STATUS/README, S11) |
| Budget-fit | 0.925; finished, 2 | AN `A.chain.c32_r3_raw.bf_vs_v2` −0.0749; HM 56967114 (0.15), 57312769 (0.12) | 0.9251; 2 | MATCH |
| 36 calls + verify skill | bf × 1.00–1.07; timed out, 1 | `research/r7-hosted-timing-model-20261017.md` l.121 ("~1.00-1.07"); HM 57054295 (runtime exceeded) | 0.925–0.990; 1 | MATCH |
| 28 calls + edit skills | bf × 1.036–1.060; timed out, 1 | AN `A.chain.v5l_vs_bf_L4_cap408` 0.0355, `_L4_dur` 0.0502, `_colab_dur` 0.0603; HM 57278072 | 0.958–0.981; 1 | MATCH |
| 32 calls, trimmed | 0.979–1.010; timed out, 1 | AN `A.lean_r1.dur.change` −0.0209, `.dur_excl.change` +0.0097; HM 57639992 | 0.979–1.010; 1 | MATCH |
| v2 | 1.0; finished, 5 | definition; FRI l.168 (anchor 0.18); EXT l.15, l.45, l.89 | 1.0; 4 draws in §4 (3 other-account), 5 only if the author's 0.22 or a third cosmorin draw counts | **differs from §4** (M5) |
| 32 calls (c32) | 1.00–1.03; timed out, 4 | AN `A.c32_dur_change_mean_sd[0]` 0.0001; `B.pooled_traced["c\|K32\|T8.0\|A"].time_change` 0.0298; HM 57605562; STATUS l.46 (57787070), l.20 (57821241), l.10 (57890111) | 1.000–1.030; 4 | MATCH |
| 36 calls, heredoc edits | bf × 1.37–1.42; timed out, 1 | AN `A.chain.v5c_vs_bf_colab_dur` [0.4193, 0.3676]; HM 57217483 | 1.265–1.313; 1 | ROUNDING (low end 1.267 vs 1.265, C12) |

---

## 3. Open items 4, 5, 6, 6a, 6b and the two closed source markers

I worked each out from the primary files first (columns 2–3), then compared with the recorded answer.

| Item | My answer from primary files | Recorded answer | Answer right? | Cited file right? |
|---|---|---|---|---|
| **4** §7 ratios | c32-7m = 1 − 0.0854 = 0.9146 (total duration, 26 Oct 20-task screen). The skills bundle is v5l = 0.925 × {1.0355, 1.0502, 1.0603} = 0.958–0.981 → 0.96–0.98. Figure 5's other values match FR §A1 l.33–39 and the AN keys (table above). | c32-7m 0.9146; skills 0.96–0.98; other Fig 5 values match §A1 | **Yes** | Yes (FR §A1; "26 Oct screen"). The exact primaries are C7M `readout.json` and the AN keys. |
| **5** later episodes | F2 run 1 108 + c32-7m5 pairs 46 + 46 + shell-only pair 1 46 = **246, all traced, 0 infra, 0 excluded** (H§2). Adapter runs: v5l-rft 108 (local summary, **0 traces found**, H§3) + v2-rft 2 × 108 (private datasets; r14 l.16–17, r2 "summaries only") = **324**. Total 570. | 246 (108/92/46), all traced; + 324 (2 × 108 + 108); 570 | **Yes** | Yes. Caveats: the adapter runs (16–21 Oct) are not "later" than the main runs, and "all traced" holds only for the 246. |
| **6** forecasts | optA table: Codex −1/−6%, Google 0/−8.5%, Anthropic −1/−8%; result −1/−0.75%/PARK; l.108 states the per-call-saving reading. | Codex −6%, Google −8.5%, Anthropic −8%; −0.75%; per-call reading stated | **Yes** for the example | Yes (FRI optA section, l.99–108). The body's "Before each run, three … forecasters" is still unsupported (S6). |
| **6a** two sub-agents | Twophase swing20: v2 8, v2-rep 7, 2phase 2, 2phase-rep 2 (H§9; CG17 l.37). 2phase vs v2 −6 (0W/6L), vs v2-rep −5; 2phase-rep vs v2 −6, vs v2-rep −5. CANDIDATE_GRADES_2026-10-27 l.24 lists "−6, −6" (both against the first arm). ASM l.78 says "two RFT attempts, −5 each", traceable to r20-reset ASSESSMENT 24 Oct l.57, l.146. | c1 −6; copy −5 against the second v2 arm (−6 against the first); ASSESSMENT's "−5 each" wrong | **Yes** | Yes. The body's parenthetical still mixes controls (S7). |
| **6b** 0.29 odds | c2 `leader_029_p_best_of_18_ge_17`: 0.00119 (models[0]), 0.03556 (models[3], homogeneous τ 0), 0.13156 (models[5], homogeneous τ 0.5). Earlier values unchanged: c2 at 3d9709f0, compared with the current file minus the new field, is equal. | 0.12% / 3.6% / 13.2%; earlier values unchanged | **Yes** | Yes |
| **Marker: §2 time scale** | `prepare_screen.py` l.26: 0.61 "calibrated on A100-40GB at N=2: ext-budgetaware-v2 12/54 = hosted 0.22". READOUT_2026-10-24 l.83–85: L4 per-call 1.237× → 0.75 = 0.61 × 1.237 (after c32_r3 ran at 0.85, which delivered 0.687, l.84). l.114: next run delivered 0.597. | A100 0.61 set so v2 bench = public 0.22 (a best of 23); L4 0.75 = 0.61 × 1.237 | **Yes** | Yes. Note that "the A100 factor, 0.61" is the N = 2 factor; the conc-3/4 A100 runs used 0.702–0.792 and A100-80 used 0.549 (H§1). The 0.61 calibration rests on one run's 12/54. |
| **Marker: §6 RFT sources** | CG17 l.57–60: r1 v2 8 / rft 9 (2W/1L); r2 v2 12 / rft 6 (1W/7L); pooled 20 vs 15, 3W/8L, **−5**; time-outs 66 vs 82; calls 22.3 vs 19.6. r14 l.16–17 has only the v2 arms (8, 12) and the private dataset ids. r20 l.28 has the pooled 15 vs 20, 3W/8L. v5l-rft: 12 vs 11, 4W/3L, **+1** (H§3). | v2-rft −5 pooled over two (r14 + r20; raw in private datasets); v5l-rft +1 over one (local summary) | **Yes** | Right but incomplete: r14 holds no RFT-arm numbers. The fullest source, CG17 l.57–60, is not cited, and it is also the uncited source of §7's 82/66 and "about 12%" (M2). |

---

## 4. Method claims in sections 2 and 5, against the code

**Readouts use only the listed metadata fields.** Not as stated (M4). What the code actually reads:
- **`extract_runs.parse_trace`:** step source and event type, timestamps, tool names, token counts, message and argument character lengths, and the harness `status`/`error_type`/`budget_warning` (used/max) fields.
- **`cmd_meta`:** the agent's own run_command string, reduced to a category label, a masked token skeleton (paths and strings replaced) and a `timeout N` value.
- **`obs_cmd_meta`:** the run_command observation's `exit_code`, plus a regex over the first 300 characters of its `error_message`.
- **`load_rows`:** `patch_chars`, vLLM deltas and the harness `error_message` category (`err_cat`).
- **c3 part 1:** the `write_file` filepath; the two-phase readout reads the trace `author` field.
- **`edit_shape.py`:** regex over the full command text.

None of this prints patch text, thoughts, test output or tool output, and the "metadata only" spirit holds. The *list* in L56 and L246 is still incomplete, and the §5 rows on test commands and shell writes need the command-text fields.

**Excluded task ids dropped before any analysis.** The effect holds; the mechanism differs (S4).
- **Data:** 0 rows with any of the 13 ids exist in `runs_extract.json` (H§1), the four later runs (H§2), the full54 and info23 panels, or the c3 part-1 runs (H§10). All 13 are fastapi, requests or rich; every panel is marshmallow, pvlib, pydicom and sqlfluff.
- **Code:** `extract_runs.py` never filters. `runs.runs()` filters after `_load_new` has parsed the traces. `c32_pooled.py` filters after `_load_new`. `edit_shape.py` does not filter. `c3_activation.local_rows`/`bench_rows` filter before opening traces. `c2` reads no rows.

**Episode counts.**
- 1,732 episodes in 18 runs, 0 infrastructure rows: confirmed (H§1; c3 `part3_enforced`).
- 1,246 traced: confirmed; untraced are c32_r1, c32_r2, temp_r1 and bf_colab, 486 rows.
- Later runs, 246 = 108 + 46 + 46 + 46, all traced: confirmed (H§2).
- 324 adapter episodes: 108 confirmed locally from `summary.json`, untraced (H§3). The 216 v2-rft episodes are confirmed only through r14's per-run table (l.16–17) and CG17 l.57. The raw evidence is in private datasets I did not access.

**"Our call counter matches the harness's own (used/max) warnings in 8,498 of 8,498 cases."** Confirmed as computed, with two caveats (S2).
- **What is computed:** for every traced tool step that carries a `budget_warning` with a parsable "(n/m used)", the running count of budget-counted calls equals n.
- **Recount (H§4):** 8,498 warnings in total, all of them on counted steps, 8,498 matches and 0 mismatches.
- **Caveat 1:** with extract_runs' own `cnt` (without c3's rule that counts successful `run_skill_script` calls), it is 7,602 matches and 896 mismatches. The rule was written to remove those mismatches (`is_counted` docstring), so the 8,498/8,498 confirms the calibrated counter, not an independent one.
- **Caveat 2:** warnings exist only from the warning onset (call 18 for v2/28, call 22 for c32), so earlier calls are checked only cumulatively.

---

## 5. Word count

Method (`review/word_count.py`, reading `git show f992be9a:…/PAPER_DRAFT.md`):
- **Body:** L12 (title) up to the closing `---` (L257), i.e. through "No amount of polish…".
- **Removed first:** image-link lines (`![…]`) and the 7 bracketed markers (47 tokens).
- **"Prose"** = title, headings, paragraphs and bullets. **"Tables"** = lines starting with `|`. **"Captions"** = lines starting with `*Figure`.
- **Two tokenisations:** raw whitespace tokens, and "words" (tokens containing a letter or digit, which drops `|`, `|---|`, bare bullets `-`, `—`, `×`, `≈`, `→`).

| Count | Whitespace tokens | Words (alphanumeric tokens) |
|---|---|---|
| Prose only | 2,544 | **2,463** |
| Tables | 574 | 354 |
| Figure captions | 136 | 136 |
| **Prose + tables + captions** | **3,254** | **2,953** |

- The draft's "about 2,950 with tables and figure captions" matches the alphanumeric count, not the "whitespace count" it names (S13).
- Kaggle's own counter is **unmeasured**. If it counts rendered words, the margin is 47.
- The 7 markers still have to become text, and draft 2 must also absorb the review fixes.

---

## 6. The three numbers I would least expect a careful reader to accept

1. **"8,498 of 8,498" (§5 L128).** Perfect agreement invites the question of how the counter was defined. The counter includes a rule added specifically to make these warnings match. Without it the figure is 7,602 of 8,498 (H§4; `P/c3_activation.py` `is_counted`), and it only checks calls that carry a warning. Reported as validation, it is circular; reported as "after one calibration rule, 0 mismatches", it is fine.
2. **"About 0.1%" for the 0.29 leader, and "about 11%" for 14/58 (§4 L110, L122).** Both come from the one model setting that gives the lowest odds. The six settings fit the four hosted draws almost equally well: log-likelihoods −5.438 to −5.892 (c2 `models[*].loglik`). The data therefore cannot choose between 0.12% and 13.2%, a factor of 110. One of the four draws is itself thinly sourced (S12).
3. **"Our two fine-tuned adapters cut calls by about 12% … (82 against 66 episodes) and lost solves" (§7 L228).** A reader who has just read §6 L187 ("+1 over one" for the second adapter) will see the contradiction. The figures belong to one adapter's two runs (CG17 l.60), and that source is not cited.

Honourable mention: "Most runs used Kaggle's 4×L4" (M1). It is wrong by a factor of two in runs and about four in episodes, but a reader cannot see that without the run list.
