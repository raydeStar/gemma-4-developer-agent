# Codex and Google on the 0.29: summary, checks, and the updated plan (30 Oct 2026, Claude)

Owner: "ok answers have been put in, can you summarize, ingest, and take a look?" Replies: [REPLY_CODEX.md](REPLY_CODEX.md), [REPLY_GOOGLE.md](REPLY_GOOGLE.md). Briefs: [BRIEF_CODEX.md](BRIEF_CODEX.md), [BRIEF_GOOGLE.md](BRIEF_GOOGLE.md). This replaces §5 of [FINDINGS_2026-10-30.md](../leaderboard-20261030/FINDINGS_2026-10-30.md), which stays as written.

## 1. Where all three of us agree

- **Nothing public explains the 0.29.** Google searched the forum, the Code tab, GitHub, X and blogs and found nothing. It is probably a real configuration change, not luck. Its size is unknown.
- **c32-7m5 goes first.** It is the cheapest continuation of the one lever with a positive paired record.
- **No recipe for 15+ of 58 is in hand.** Codex: "No A-grade breakthrough is hiding in the silverware."

## 2. What changed my mind

| Point | Who | Checked | Effect |
|---|---|---|---|
| **The 20% LoRA slowdown was measured with the wrong flags.** The hosted 0.2.13 wheel starts vLLM with `--max-loras` = the number of adapters (1) and `--max-lora-rank` = the adapter's rank rounded up. Our 10-10 probe and our bench kernels hard-coded `max_loras=8, max_lora_rank=128`. | Codex | **Confirmed:** `adk_submission/server.py` 0.2.13 lines ~780–790 compute `effective_max_loras = len(modules_to_mount)` and round `max(detected_ranks)`. Our probe and bench use `max_loras=8, max_lora_rank=128` (`dev/kaggle-bench/dataset/bench_main_gemma.py:173`, `lora_probe_gemma.py:65`). | The premise that shelved 31B LoRA (`research/r1-lora-feasibility-20261015.md`) is not established for the scorer's real flags. The cost at 1 slot and rank 8–32 is unmeasured. This does not undo the RFT adapter's −5. |
| **Thinking is present in every v2 solve.** Of 112 solved v2 episodes, 0 had ≤25% of tokens in thought and 7 had ≤50%. Thought is 69% of completion tokens and ~55% of agent-loop time in solves. | Codex (computed from `runs_extract.json`) | Not recomputed. Codex's numbers have checked out every time so far. | Weakens "thinking is waste". |
| **Thinking off already had plenty of calls and still lost half.** In the 129-task comparison, the thinking-off arm had 50 calls and a 60-minute cap: 23 solved vs 48 with thinking on. | Google | **Matches our 26 Oct notes** (`research/r21-reset-20261026/EXTERNAL_2026-10-26.md` §3: 50 calls, 60-min cap, on 48 / off 23; `include_thoughts: false` 35 vs 51). | "More calls make up for no thinking" has effectively been tested, and failed. Act-first drops from C+ to **C−**. |
| **E4B costs a final pick for a small chance.** The bonus is winner-take-all. 33 teams already sit at 5–6 of 58, and they win ties because they entered earlier. v2 on 12B scored 3/20 vs 7.5/20 on our bench. | Google (Codex rates E4B C+ as information only and predicts 5/54 on our bench) | Rules and board **match** what I read this morning. The pick cost (~$1.0–1.8k of main-board expected prize) is Google's estimate, and plausible. | E4B is negative expected value unless a baseline came near 31B, which neither reviewer expects. **Keep the owner's 24 Oct call (E4B off).** |

## 3. Locked predictions received (before any run)

| Run | Codex | Google |
|---|---|---|
| Act-first vs v2, two 23-task pairs, pooled net | −4 (80%: −12 to +4); P(≥ +3) 15% | −6 (−12 to 0); PARK 82% / HOLD 10% / ADVANCE 8%; stops after pair 1 58% |
| Act-first duration vs v2 | 0.75 (0.50–1.05) | 0.62 (0.52–0.74) |
| E4B baseline, one full54 run | 5/54 (1–10) | — |

## 4. Points I'm not adopting, and why

- **Google's "c32-nothoughtcarry"** (`include_thoughts: false`, thinking 2048, 40 calls, 7.5 min, no graph schemas). Its key ingredient is the one Google's own source measured at −16/129 (35 vs 51), and it stacks four changes, so a result could not be attributed. **C−.**
- **Google's grade of Codex T1 as B−.** Codex grades its own idea C and forecasts flat solves at ~0.96 time. It stays C, next in line if LoRA closes.
- **Google's new literature** (four arXiv papers and one blog). It is consistent with what we know, but not verified here, and Google's numbers were unreliable last time. Nothing in the plan depends on it.
- **Google's background research on the leader as a person** is not needed for any decision, and I have not repeated it.
- **A small factual slip:** Google dates Yurnero's 0.24 from 18 Oct. Our records show it by 10 Oct (`research/leader-gap-2026-10-10.md`).

## 5. Points worth the owner's attention

- **Merger cap** (Google, standard Kaggle rule, not yet checked on our Team tab). Two teams can merge only if their combined submissions are within what one team could have made by that date (one a day).
  - We have 15. Teams that upload daily (Idris 19, SAVE 21, Alberth 20) are probably already out of reach.
  - Low-count 0.24 teams are still feasible: **pluris (0.24 on 2 entries)**, chizhu (6), Yike Xu (7). A 0.24 on two entries is a modest but real signal of a strong configuration.
  - Our daily uploads don't eat our own headroom, but every daily upload by a partner eats theirs.
  - Outreach and the decision are the owner's.
- **Paper track:** Google says start now. I agree; the hold condition has been met.

## 6. Updated recommendation for this weekend (30 quota-h; needs the owner's word, since it changes the approved F2 plan)

| Order | Run | Expected | Why |
|---|---|---|---|
| 1 | c32-7m5 pair 1 (staged), 18:07 MDT | ~5 h | All agree. Decides whether the daily uploads can finish twice as often |
| 2 | c32-7m5 pair 2, unless pair 1 nets ≤ −3 | ~5 h | Gets the archive-switch answer by Saturday, not 7 Nov |
| 3 | **LoRA speed probe at the scorer's real flags** (to build and CPU-check today) | ~1 h | Decode tok/s: no adapter vs one adapter at rank 8 and rank 32, through the scorer's own `VllmServer` flag code. It reopens or closes the one family that can change the model's habits |
| 4 | F2 (c32 vs v2) run 1 | ~11.5 h (cap ~13.8) | Keeps the confirmation moving (Codex's dissent) and feeds the paper's call-budget claim (C5). Run 2 follows the 7 Nov reset |
| — | Shelved: act-first (C−), E4B (off), the no-thought-carry stack | — | Above |

Expected total ≈ 22.5 quota-h; caps ≈ 27 h.

**Rule for the LoRA probe, fixed now:**
- Overhead ≤ 5% at rank 8 → LoRA is viable on the 31B. Next comes a training plan. Training needs Colab or Vertex spend, which needs the owner's word.
- ≥ 15% → LoRA on the 31B stays closed.
- In between → it is viable only for an adapter expected to cut tokens by at least the overhead.

**Next week (from 7 Nov):** F2 run 2. Then either a LoRA plan (if the probe opens it) or the Codex T1 screen.

**Paper:** start drafting this weekend.
