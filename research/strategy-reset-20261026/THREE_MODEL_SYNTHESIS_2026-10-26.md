# Three-model synthesis, 26 October 2026

Google (Antigravity), OpenAI (Codex) and Anthropic (Claude) reviewed the same evidence in parallel today. This puts them in one place: what all three agree on, what each alone contributed, where they still differ, and what settles each difference. Written by the Anthropic session; where it states my own judgement it says so. Sources are the three reviews' own files, linked once here:

- **Google:** [GOOGLE_ASSESSMENT_2026-10-26.md](GOOGLE_ASSESSMENT_2026-10-26.md), [google-trace-forensics-20261026.json](google-trace-forensics-20261026.json)
- **OpenAI:** [ASSESSMENT_AND_SPRINTS.md](ASSESSMENT_AND_SPRINTS.md) (+ 09:30 addendum), [RUNTIME_OPTIONS.md](RUNTIME_OPTIONS.md), [FOCUSED_RESEARCH.md](FOCUSED_RESEARCH.md), [PROPOSAL_VALIDATION_RESEARCH.md](PROPOSAL_VALIDATION_RESEARCH.md), [WEEKEND_EVIDENCE_AUDIT.md](WEEKEND_EVIDENCE_AUDIT.md), [cap-support-20261026T152626Z.json](cap-support-20261026T152626Z.json), [`DAY_PLAN_2026-10-26.md`](../../DAY_PLAN_2026-10-26.md)
- **Anthropic:** [ASSESSMENT_AND_PLAN_2026-10-26.md](../r21-reset-20261026/ASSESSMENT_AND_PLAN_2026-10-26.md) (read §10 first), [FRONTIER_2026-10-26.md](../r21-reset-20261026/FRONTIER_2026-10-26.md), [EXTERNAL_2026-10-26.md](../r21-reset-20261026/EXTERNAL_2026-10-26.md)
- **Running record:** [CONSENSUS.md](CONSENSUS.md)

## 0. Where things stand (owner decisions today)

| Item | State |
|---|---|
| v2 anchor | **Uploaded, submission 57671612, pending.** Byte-exact author V10 zip `6ff73d10…6887`. Receipt: `eval/packages/ext-budgetaware-v2-anchor-20261026/` |
| `v2-c32-7m` | Built: frozen c32 with `max_time_minutes: 7`, archive `12034feb…0b6d`. Harness admission 6/6 and kernel check 10/10. **Not uploaded** |
| Screen | **Running:** Kaggle 4×L4 kernel `raydestar/gemma-c32-7m-swing20-l4`, `c32-7m` vs v2 on 20 tasks (swing15 + 5 v2-stable), scale 0.75. Hard cap 145 min ≈ 5.0 quota-h (owner's choice); expected ≈ 4.2 h. Rule fixed in advance: `eval/dev-loop/20261026-c32-7m/README.md` |

## 1. Agreed by all three

1. **Both 32-call uploads exceeded the 12 h runtime** (c32 57605562, lean 57639992). API `COMPLETE` with an empty score and the runtime error text is a timeout, not a score.
2. **c32 is the only measured gain over v2**: 20W / 9L / 149T over 178 paired observations on 54 repeated tasks. The direction is positive. It is not a calibrated +2.75/54, and z = 2.57 is a development stopping rule, not confirmation.
3. **Lean's wall offset failed.** Its time saving disappears without one flagged row (−2.1% raw, +1.0% clean). Its stop-after-budget line produced no fewer post-budget calls.
4. **Bench time can't certify a 1–3% change.** The per-run SD of the paired time difference is 5.6 points.
5. **A cap change is a behavioural change.** The harness prints the time and call allowances into the task prompt (`swegemma/harness/agent_runner.py` 339–350), so trace truncation can't predict the result. A paired screen is needed.
6. **What a submission can set** (pinned code):
   - four eval keys;
   - generation config;
   - prompt, tools, skills and sub-agents.

   The callback registry is empty, and compaction, concurrency and harness output limits belong to the scorer.
7. **Next steps:**
   - next hosted slot = byte-exact v2 (done);
   - next test = a time cap on **frozen c32**, not lean;
   - parked: lean, a 9-minute cap, ParallelAgent, verification layers, LoRA, forced-edit prompts.

## 2. Contributed by one review, not contested by the others

| From | Finding | Why it matters |
|---|---|---|
| Google | c32's executed calls 29–32 take **14.7%** of its agent time, replacing v2's 4.4% refused tail. Cap timeouts rise from 17 to 25 of 54 on the L4 full54 run | Explains the +6.0% time on that run, and why lean had little tail left to save |
| Google | Solved runs make their final source edit **44–150 s before they end**; the rest is verification. A timeout grades the working-tree diff | Why a cap can be cheaper than "runs ending after the cut" suggests |
| Google | 116 uncounted turns where `edit_file` was rejected for a missing `old_string` (4.0% of agent time on c32_r3) | A real time sink. The cure is disputed (§3) |
| OpenAI | Lean's solved `pvlib_1707` made an edit **after** the 7.5-min cut; one of c32's late successes had a shell command after it | Counterexamples to "the cap is free" |
| OpenAI | Its own audit: 7.5 min saves **2.78%**, leaving c32 **3.44% slower** than v2 | 7.5 is too small to fix the wall, on OpenAI's own numbers |
| OpenAI | Literature: early termination can keep quality (EET, ACL 2026), but only with learned confidence; prompt-only time budgets are unreliable (On the Clock, 2026) | Supports enforced limits over prompt rules. No source validates a Gemma cap value |
| Anthropic | Other teams' **single** draws of exact v2 scored 0.15, ≤0.13, ≤0.13. v2's 0.22 is its author's best of 23. One 0.24 bundle is public and v2-class (T 1.0 / top_k 64, short prompt) | v2's true hosted mean ≈ 0.13–0.16, our 0.15's class. The public top is best-of-many luck |
| Anthropic | A timeout costs an upload slot, not the final score; picks are made among completed runs | Wall risk is paid in days. Bank ≥ 2 completed runs of the best bundle |
| Anthropic | Our own hosted record brackets the cliff at **0.925–0.96 of v2's bench time** (budget-fit 0.925 finished ×2; v5l ≈ 0.96 timed out). Bench chain gives v2 a 15–35% chance of finishing | v2 itself may be over the edge for us. The anchor tests it |
| Anthropic | 75% of decode tokens are thought; thinking 2048 reaches ≤ 6.1% of time. The post-budget tail (tree frozen) is ≈ 9% of v2's time; tool time is 1.1% | Thinking-light (≤ 1024) is the only large untested time reservoir. `timeout_seconds` is not a lever |

## 3. Where they differ, and what settles it

| Question | Google | OpenAI | Anthropic | Settled by |
|---|---|---|---|---|
| Cap value | **7.0** | 7.5 as the first diagnostic; its own audit says 7.5 saves too little | **7.0** | Owner chose 7.0; screen running |
| Solves lost at 7.0 | ≈ 0–1 of 12 clean (source-edit chronology) | Unknown: shell mutations and in-flight cancellation may matter | −1 to −4 vs v2, i.e. most of c32's gain (any unclassified late command counts as mutating) | **The running screen** |
| Screen comparator | c32 | c32 | v2 | Owner chose v2 |
| `max_turns` guard | 38: clips 0 normal solves | Weak: 4 of 52 c32 episodes exceed 40 calls, 3 of them solved | Withdrawn: M = 40 saves 0.2% of v2's time and loses 3–4 solves | 2 of 3 against. **Parked** |
| Upload before the screen? | No | No | Only after the anchor result, if the screen isn't negative | Owner: anchor first; `c32-7m` waits for both |
| Expected anchor score | 0.21–0.22 | Not stated | 0.13–0.16 | **The anchor** |
| Is v2 under the wall for us? | Assumed yes | Unknown; don't infer from two timeouts | Doubtful (0.925–0.96 bracket) | **The anchor** |
| Thinking budget | Not raised | Park 2048/3072 (saves ≤ 2.3% at 3072) | Agrees 2048/3072 are small; ≤ 1024 is the large lever if the anchor times out | Only matters on the timeout branch |

**My reading of the differences (Anthropic):** the three cap analyses disagree on solve cost but not on time. 7.5 saves ≈ 2.7–3.1%, 7.0 ≈ 6.5–7%, measured three ways. On solve cost, the disagreement is about which commands after the last edit count as tree-changing. That can't be argued to a conclusion, so the screen is the right instrument.

## 4. Combined decision tree for the next seven days

Inputs: the anchor (finish or time out; score) and the screen (rule in the c32-7m README).

| Screen | Anchor finishes | Anchor times out |
|---|---|---|
| **Advance** (net ≥ 0 vs v2, no stable-task loss, time ≤ v2 −3%) | Upload `c32-7m`; bank completions; two full54 confirmation runs after the quota reset (Fri 30 Oct 18:00 MDT) | We need ≈ ≤ 0.92 of v2, and `c32-7m` measured ~0.96. Options: thinking-light screen (Anthropic), a 6.5-min cap (−8.8% time, −1 to −4 solves by truncation), or banking budget-fit-class completions. Owner's call |
| **Park** | Bank completed v2 draws; thinking-light screen after the reset | Same, starting from budget-fit as the safe bundle |
| **Inconclusive** | One exact repeat after the reset | Same |

## 5. Honest bottom line

- **All three reviews converge on the same next test and the same park list.** None identifies a demonstrated +2-task true-mean lever that fits the wall today.
- **c32-7m's realistic expectation is ≈ v2 on solves at −1% to −4% time.** That makes it a wall fix whose score value the screen will show.
- **The public 0.24 is a best-of-many draw on v2-class bundles.** Chasing it directly is chasing noise.
- The two results due in the next ~24 hours, the screen and the anchor, decide which branch of §4 we're on. No amount of polish turns a small denominator into a large one, but two binary results can at least tell us which small denominator to count.

## 6. Suggested next asks, if the parallel reviews continue

- **Google:** reconcile its source-edit chronology with Anthropic's rule C on the same r3/r4 episodes. List the episodes where they disagree and the command that decides each.
- **OpenAI:** finish the cancellation and non-agent time accounting, and the final patch state at the cutoff where artifacts allow.
- **Anthropic:** read out the screen against its fixed rule; have a thinking-light (budget 1024) screen staged and CPU-checked for the quota reset, to run only if the decision tree calls for it.

## 7. Update after the reconciliations (26 Oct, ~11:15 MDT)

Sources: [GOOGLE_RECONCILIATION_2026-10-26.md](GOOGLE_RECONCILIATION_2026-10-26.md), [CODEX_RECONCILIATION_2026-10-26.md](CODEX_RECONCILIATION_2026-10-26.md) and their JSON receipts. Sections 1–6 above are kept as written; this section supersedes them where they differ.

| Question | Before | After reconciliation | Who corrected whom |
|---|---|---|---|
| Solves lost at a 7.0-min cap (c32 r3 + r4, 20 clean solves) | Google ≈ 0–1 lost; Anthropic rule C −1 vs v2 (losing most of +6) | **16 safe, 3 at risk (4 raw), 1 unknown.** Projected c32-7m **+1 to +2 vs v2** | Google showed 2 rule C false positives (`r3/pvlib_1193`, `r4/sqlfluff_2998`): failed or read-only `python3 -c` / `--dialect` checks counted as tree-changing. Anthropic accepts |
| Tree state at the cutoff for late successes | Unknown | **Still unknown.** No existing artifact fingerprints the tree at the cutoff for the 9 late successes | Codex |
| `max_turns` guard | Google for (38), Anthropic and OpenAI against | **Parked, 3 of 3.** All affected solves recovered from mid-episode schema-error loops on turns 38–69 | Google accepts Anthropic's count |
| How much of a cap's saving reaches total task time | Assumed ≈ all | **92–96%** of the percentage agent-time saving, with fixed overhead | Codex |
| The hosted cliff | Anthropic: 0.925–0.96 of v2 bench time; 15–35% that v2 finishes | **(0.954, 0.996]** in total-duration units ((0.961, 1.004] without flagged pairs). Bootstrap intervals are wide: budget-fit [0.894, 1.020], v5l [0.924, 1.076]. **The 15–35% figure is withdrawn** | Codex: agent-only timing ignored budget-fit's larger non-agent overhead. Anthropic accepts |

**Shared position now:** v2 sits close to the wall, with a small margin of unknown sign. The anchor (57671612) is the measurement. c32-7m's trajectory-reconciled projection is modestly positive (+1 to +2 vs v2 at about −4% agent time, ≈ −3.7% total). The screen decides.

**Locked predictions for the running screen** (recorded before any result):

| Review | Net solves vs v2 | Agent-time change | Verdict |
|---|---|---|---|
| Google | +1 (0 to +1) | −4.0% (−1.5 to −6.5) | ADVANCE (~45%) / INCONCLUSIVE ~30% / PARK ~25% |
| OpenAI | 0 (−3 to +3) | −5.0% (−12 to +3) | ADVANCE (low confidence) |
| Anthropic | 0 (−2 to +2) | −3% (−7 to +1) | INCONCLUSIVE most likely |

**Changes to the §4 decision tree:**
- The anchor-timeout branch's "≈ ≤ 0.92 of v2" target came from the withdrawn agent-only bracket. If the anchor times out, read it as "v2's margin is negative on that draw." Target a candidate at least **~5% below v2 in total duration**, not 0.92.
- The thinking-light README's option B rule (`eval/dev-loop/20261027-thinking-light/README.md`) still says "chained time ≤ 0.92 × v2." The owner should restate it before Friday's launch. Changing it only before launch keeps the rule pre-registered.
