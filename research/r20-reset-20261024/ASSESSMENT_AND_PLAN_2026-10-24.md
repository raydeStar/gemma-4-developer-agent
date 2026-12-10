# R20: drawing-board reset, research and sprint plan (2026-10-24, Claude)

Written as I went, so other advisers (Google, OpenAI, Anthropic models) can be compared against it section by
section. CPU-only reading, web research and planning. No inference, GPU, Docker, training or upload was launched.
I did not open hidden tests, gold or reference patches, `fastapi_14482`, or holdout content.

Sections:
1. Where we stand (numbers only)
2. What the last two weeks actually established
3. What the target really requires
4. External research (forum, leaderboard, literature)
5. Candidate levers, graded together
6. Recommendation
7. Sprint plan (to 2 Dec)
8. Questions for the other advisers (for the consensus check)

---

## 1. Where we stand

| Item | Value | Source |
|---|---|---|
| Baseline | `ext-budgetaware-v2` (Igor Zharov, Apache 2.0), public **0.22** on the author's account | `submissions/ext-budgetaware-v2/SOURCE.md` |
| Our own best hosted score | 0.15 (budget-fit, 56967114); its byte-identical repeat scored 0.12 (57312769) | `DAY_PLAN_2026-10-22.md` |
| Leaderboard | top 0.24 (14/58), four teams there as of 10-22; about 27 teams on the 0.22 plateau (13/58) | `research/r10-leaderboard-20261018.md`, `DAY_PLAN_2026-10-22.md` |
| Public / private split | 58 public tasks (1 task ≈ 0.017), ~62 private tasks decide | R10 |
| v2 on our scorer-pressure bench | 11, 14, 14, 12, 8, 12, 10 solved out of 54 (mean ≈ 11.6, ≈ 0.21) | advisor brief 10-21, tidy readout 10-22 |
| Noise | Byte-identical v2 repeat on swing20: 1W/4L. Identical hosted zips move ±2 tasks (0.15 → 0.12) | `candidate-grades-20261017.md` |
| Deadline | 2 Dec 2026 23:59 UTC; one submission a day; **two final selections** | `COMPETITION_RECON.md` |
| Days left | 39 | |

**Compute on hand (verify before use):**
- Kaggle GPU quota (30 h a week) resets today (Saturday 00:00 UTC). The offline 4×L4 bench, which runs on the scorer's hardware, works.
- Local RTX 4090 for bounded diagnostics.
- Colab: about 187 CU on 10-22; about 1,000 more around 10 Nov.
- Vertex: about $38 of the $175 working cap left on 10-22, before this week's runs.

## 2. What the last two weeks actually established

### Things that are now solid (multiple runs, mechanism seen in traces)
1. **Under hosted pressure the time budget is saturated.**
   - Three of our bundles timed out the 12 h wall: two at 36 calls / 8 min, and one at 28 calls / 8 min that ran only 6% slower than budget-fit.
   - The only one that finished is plain budget-fit.
   - v2 also sits near the wall. That is reported, not measured on our account.
   - Anything slower is a cliff (score 0), not a slope.
2. **Wall time is model generation.** 98% of the wall is LLM calls and ~82% of that is decode (~26 ms/token). Tools take 1.4%. Compaction takes ~10%, and post-compaction re-reads ~7% (R14).
3. **Only one request is ever in flight.** The scorer runs tasks sequentially, and ADK makes one call at a time. The 4×L4 GPUs therefore decode at batch size 1, the least efficient point for a bandwidth-bound 31B INT4 model. This is the one large resource nobody in our ledger has tried to use (section 5, lever P).
4. **Every "be smarter" change on v2 lost or tied:**
   - prompt rules: −5 over 2 runs;
   - two-phase scout→fixer: much worse;
   - locator skill: −2;
   - verification skills: too slow;
   - notes: −4;
   - thinking 2048: −2;
   - temperature: tie or −3;
   - 12B: much worse;
   - LoRA RFT, twice: −5, because of the decode tax.

   The mechanism is the same each time: extra calls or tokens cost more solves under the cap than the smarter behaviour buys.
5. **The model does not obey budget text.** Scouts ignore "≤10 calls", self-counting is ignored, and mandatory first calls are followed half the time. Any lever that relies on the model rationing itself is weak by construction.
6. **Cap-timeout runs never resolve** (0 of 167). They make up 39% of runs and, at 8 minutes each, about two thirds of total wall.
7. **Time elasticity is real but modest.** v2 solved about 10/54 at a 0.49 delivered scale and about 12.8 at 0.62, roughly 0.1 solve per 1% of time. The lavish-time pool (12.8 min, a v5l-lineage bundle) solved about 29%: there the failure shifts from "no edit" to "edited, wrong, on never-solved tasks".

### Things this week did NOT establish (R15–R19, all parked)
- Independent patch review: +1 catch on one repo; the gate needed +2/2. Verify-fix comparison and behavioural coverage were design or CPU only. The 10-22 tidy prompt was 5% faster at 9 vs 10 (3W/4L), with two flagged rows.
- The wrong-fix-detection line consumed most of the week. Its best case is small: the "right file, wrong fix" bucket is about 9% of v2 failures (R11). It cannot produce +3 on its own.

### The honest summary
v2 is close to the ceiling of **one sequential attempt by this model under this wall**. More cleverness per attempt costs time we don't have. The edge has to come from **more useful compute inside the same wall**, or from **less waste so the wall can be respent**. Both are mechanical levers, not prompt wording.

## 3. What the target really requires

- "+0.03 over 0.22" means 0.25 public, about 14.5/58: **+1.5 to +2 tasks** on the public split. That is inside the ±2 hosted noise of one submission. One lucky upload could show it, and it would mean nothing for the private split.
- What wins is the **true mean on the ~62 private tasks**. If the 0.24 teams are v2-class bundles with a lucky draw, then a **true +2/54 (≈ +0.035) improvement in expectation** likely puts us at or near the top of the private board. A true +3/54 probably wins.
- Detecting a true +2/54 against ±3 run noise needs either about 4–6 paired full54 runs, or a sharper design. The sharper design is repeated sampling on the ~20 swing tasks plus one full54 check for regressions on always-solved and never-solved tasks.
- Two final selections let us pair a **safe pick** (v2, which has finished hosted) with **one higher-upside pick**. Without a measured hosted runtime margin, the upside pick carries a wall-timeout risk. **Hosted runtime margin is therefore a first-class research item, not an afterthought.**

## 4. Research findings (10-24)

### 4a. Kaggle: leaderboard, forum and code (read in the browser 10-24)

| Finding | Why it matters | Source |
|---|---|---|
| **Private score = the better of the two selected submissions.** The host answered 10-23: "There's no downside to selecting a second submission." | Pick 2 can be a high-variance bet. Two equal draws are worth about +1.2 tasks over one (σ ≈ 2.1 tasks per run on ~62 tasks; E[max] = μ + σ/√π). Everyone gets this, because Kaggle auto-picks two. Our edge comes from making pick 2 a different and possibly better bundle. | [752220](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752220) |
| Leaderboard 10-24: 4 teams at 0.24, about 36 at 0.22 (ranks 5–40). The plateau keeps growing. No public notebook scores above v2's 0.22; "Gemma 4 Baseline \| LB 0.24" scores 0.18. | The 0.24 teams have published nothing. The plateau is v2 copies. A true +2/54 would likely place top-3 on private. | live leaderboard and Code tab |
| Contestants' displayed scoring runs take **8.9–11.9 h**. One team's "+5% locally" verification step hit Notebook Timeout with no partial score. | The wall is a cliff, and test-running costs more on hidden repos than locally. Consistent with R7, which puts v2-class bundles at about 1% margin. | [752017](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752017) |
| One team: "our local screen never ranked our hidden scores". Configs tied locally scored 0.17 and 0.10 hidden. | Wording-level effects don't transfer. Prefer mechanical levers that should transfer (compute, time) over prompt phrasing. | [751973](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751973) |
| Teacher comparison (25 min / 50 calls): Gemma 31B 54 and 53 of 124 across two passes; DeepSeek V4 Pro 58; Qwen3.6-27B 59. 15% of tasks flip between identical Gemma passes. The union of 4 runs is 73/123. | The ceiling is the harness and budget, not model strength. **Diversity across attempts is where the unclaimed solves are.** | [747168](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747168) |
| Staff (Ryan Holbrook, about a month ago) on concurrent ParallelAgent calls: "we don't support parallel calls." | Ambiguous: "not supported" is not "blocked". The code says concurrency is physically possible (4c). Treat it as **unsupported, so test it ourselves; no help if it breaks.** | [743964](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743964) |
| New $10,000 bonus for the best **E2B/E4B** submission. It must be one of the two final selections. A forum user reports E2B/E4B baselines at 0.03. | A separate prize, but it would spend one of our two picks. This is an owner decision (section 6). | [751104](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751104) |
| Kaggle's submission API shows status and score but **no runtime**. | We cannot read our own hosted wall time. Only finish or timeout is observable. | our submissions page and network response |

### 4b. Our own data, new computations today (CPU only, 6 v2 full54 runs at scorer pressure)

| Measure | Value |
|---|---|
| v2 single-run mean | **12.83 / 54** |
| **Union of two v2 runs (oracle pass@2), mean over 15 run pairs** | **16.20 / 54** (range 15–18), so **+3.4** |
| **Trivial selector**: take run A's patch, unless A's patch is empty, then take run B's | **15.07 / 54, so +2.2**, capturing 66% of the oracle gap with no judgement at all |
| Discordant task-pairs where the losing run had an **empty patch** | 65 of 101 (**64%**) |
| Empty-patch tasks per v2 run | 11–15 of 54 |
| Per run, failures on the 20 ever-solved tasks | **4.67 with an empty patch** vs **2.50 with a non-empty wrong patch**. The pool a verifier could reach is about half the pool a second attempt could reach. |
| Tasks ever solved by v2 in 6 runs / solved every run | 20 / 5. The 15 "swing" tasks carry all the variance. |
| Model responses with more than one tool call (330 v2 traces, 8,923 agent steps) | **0**. Gemma never emits parallel calls here. |
| Bench's own 3-concurrent-arm latency correction (A100-40, one GPU) | ×1.15 per call, i.e. three sequences cost ~15% each |

Scripts: `union.py`, `union2.py` in the session scratchpad. No hidden tests, gold patches or holdout content used; `resolved` flags and patch sizes only.

**This is the most important number in the document.** Two independent attempts, combined by the dumbest possible rule, are worth about +2.2/54 (≈ +0.04) at full speed. The rule needs no judge, only "is the tree empty". The open question is whether a second attempt can be paid for without wall time.

### 4c. Harness and ADK facts verified in code today (pinned wheels: google_adk 1.36.1, swegemma 0.2.11)

- ADK runs all function calls from one model response concurrently (`asyncio.create_task` + `gather` in `flows/llm_flows/functions.py`). That doesn't help us, because the model never emits two.
- **`ParallelAgent` runs sub-agents concurrently** (`asyncio.TaskGroup`), each in its own branch of conversation history. Session state is shared. The harness has **no lock or semaphore around model calls**, so concurrent branches reach vLLM concurrently and get batched. The scorer never sets `--max-num-seqs`.
- swegemma tools are **synchronous** and briefly block the event loop. Tool time is 1.4% of wall, so this is harmless unless a branch runs a long command; never `sleep`.
- **Tools are per agent.** A branch without `submit_patch` cannot end the task.
- **Termination.** The harness leaves its event loop when an agent emits final text after `submit_patch`, or when the tool budget is exhausted at the end of an invocation. At the time cap it grades the `/workspace` diff. The tool-call budget is **shared** across all branches.
- Compaction is fixed by the scorer (threshold 14,336 tokens, interval 5, retention 5). Its summary is an LLM call (~22 s, ~10% of wall; R14).

### 4d. Literature (research agent, 10-24; links in the agent report, summarised)

- **Batch cost.** Decode for a 31B INT4 model is weight-bandwidth bound. On 4×L4 PCIe, the all-reduce is a fixed per-layer latency. Batch 2–3 should cost about +5–20% per token. No published L4/TP=4 table exists, so **measure it.** [moderate]
- **Best-of-N without hidden tests:**
  - Agentless: majority vote ≈ greedy; self-written reproduction tests +5 pts.
  - SWE-Gym, R2E-Gym and CodeMonkeys: trained verifiers or tests recover ~50% of the oracle gap.
  - At N=2, voting can't break ties, so a cascade is needed: non-empty → applies → passes own repro → judge. [strong at larger N, thin at N=2]

  Our "empty → take the other" rule already captures 66% at N=2, because empty patches dominate our failures.
- **Context.** Observation masking matches LLM summarisation at half the cost (Complexity Trap 2025). Summarised search beats iterative search (SWE-agent ACI). [strong for cost, weak for solve rate]
- **Edit format.** Search/replace is already the best-supported format. Low priority.
- **Gemma 4.** The model card recommends preserving earlier thinking on tool turns. No official SWE-bench scaffold or number exists.

## 5. Candidate levers, graded together (owner rule: grade everything, test the highest first)

Grade = evidence × size of the targeted pool × hosted transfer × cost to first decision.

| # | Lever | Headroom (per 54) | Evidence | Cost to first go/no-go | Grade |
|---|---|---|---|---|---|
| **1** | **Concurrent second attempt (ParallelAgent), combined by "primary unless empty"** | oracle +3.4; trivial rule +2.2 at full speed; realistic **+0.5 to +2** after slowdown | 4b (our 6 runs), 4c (code), bench ×1.15 at 3 arms, literature | M1 batch-cost probe (~1 Kaggle 4×L4 quota-hour) + M2 harness behaviour check (local 4090, a few hours) | **B+ (gated)**. The only lever whose headroom is bigger than noise without needing wall time. |
| 2 | Two-slot strategy: pick 1 safe, pick 2 upside and decorrelated | about +1.2 private vs one pick (everyone gets this); edge only if pick 2 is better or more variable | host confirmation, arithmetic | zero | **A, adopt as policy** |
| 3 | Wall margin from waste removal (stop calls after budget exhausted, edit-argument rule) | 3–6% wall; about 0 solves | R14; tidy 9 vs 10 (3W/4L) | 1 paired run | **B as safety** (required by #1, which adds wall), C as a score lever |
| 4 | Respend margin into cap or calls (e.g. 8.5 min / 30 calls) | +0.5–1 if margin ≥ 5% | elasticity ~0.1 solve per 1% time (R14); R7 margin ~1% | after #3 | C+ |
| 5 | `include_thoughts: false` (fewer carried tokens, so fewer compactions) | ≤ 5% wall; quality ± | R4 (thoughts carried), model card warns against it | CPU estimate from traces, then a swing pair | C+ |
| 6 | Wrong-fix detection (R15–R19 lane) | bucket ≈ 9% of failures | +1 catch on one repo this week | — | C. **Park.** |
| 7 | Prompt, sampling and thinking tweaks on v2 | inside noise | 10+ tests flat or worse | — | D |
| 8 | LoRA | negative under the ~20% decode tax | two RFT tests, −5 each | — | D. Park until something removes the tax. |
| 9 | Several tool calls per turn | small | 0 of 8,923 steps; parser risk | — | D |
| 10 | E4B small-model bonus ($10k) | separate prize | forum baselines 0.03 | — | **Owner decision.** It costs pick 2's upside on the main board. |

Why #1 beats #4: the wall is saturated (R7 ~1% margin, contestants' 8.9–11.9 h), so time can't be bought, only freed or overlapped. Freeing it (#3–#5) yields ~3–6% each, worth fractions of a solve. Overlapping it (#1) reuses decode capacity the scorer already pays for and leaves idle at batch 1.

## 6. Recommendation

**One bet, gated hard, with a safe lane beside it.**

1. **Adopt now (no test):**
   - Two-slot policy: pick 1 is the safest completed v2-class submission, pick 2 the best upside candidate.
   - Park the wrong-fix lane (R15–R19), prompt tweaks and LoRA.
   - Stop opening new R-series design docs until #1's gates resolve.
2. **The bet: "v2 + concurrent second attempt" (lever #1).**
   - Design to test first, chosen because it needs no judge:
     - Root agent: `ParallelAgent[primary, second]`.
     - **primary** is v2 unchanged: `/workspace`, all its tools, the only branch with `submit_patch`.
     - **second** works in a private copy (`git worktree` or `cp -a` to `/tmp/b`) using only `run_command`. It never runs tests (the editable install points at `/workspace`). As its last step, it copies its patch into `/workspace` **only if `/workspace` is still unedited** (`git diff --quiet`).
   - Termination should stay wall-neutral (expected from the code, **not yet observed**; M2 checks it, including leaked branch tasks after the harness breaks out of `run_async`):
     - if the primary submits, the task ends and the second branch is cancelled;
     - if the primary never edits, the cap grades whatever the second branch left;
     - `max_tool_calls` rises (e.g. 50) because the budget is shared, while the primary's prompt keeps planning for 28.
   - Variant B gives the second branch a fast "draft" prompt (edit by call ~8). If its draft lands before the primary's first edit, the primary is told to review it rather than start over. This is the cooperative version, possibly stronger and certainly messier.
3. **Kill criteria, set now so nobody re-litigates them later:**
   - **M1 (scorer hardware):** per-sequence decode slowdown at 2 concurrent sequences > 10% → close lever #1. The wall can't absorb it. ≤ 10% → proceed.
   - **M2 (harness behaviour):** close if any of these fails and cannot be fixed in YAML or prompt:
     - branches really run concurrently;
     - submit ends the task and cancels the other branch without a hang;
     - the budget is shared as expected;
     - the time-cap fallback grades the second branch's copied patch;
     - traces and patches are intact.
   - **Screen:** fewer than +2 net over 3 paired swing20 runs, or a rise in mean task time > 3%, → park.
4. **Safe lane, in parallel and cheap.** Build `v2-lean`: v2 plus R14's two waste-removal lines only (stop after the 28th call; edit-argument formatting). It is lever #1's wall insurance and a pick-1 candidate. One paired run, then one hosted upload for the finish/timeout bit, with owner OK.
5. **Owner decision needed by ~15 Nov:** does pick 2 go to the E4B bonus prize or to the main-board upside candidate? Not both.

## 7. Sprint plan (today is Sat 24 Oct; final 2 Dec 23:59 UTC; idea freeze 20 Nov)

| Sprint | Dates | Goal | Work | Compute (estimate) | Exit |
|---|---|---|---|---|---|
| **0: Retire the cheap unknowns** | Sat 24 – Mon 26 Oct | go/no-go on lever #1 | **M1:** offline Kaggle 4×L4 kernel replays real v2 prompts from traces at 1, 2 and 3 concurrent sequences, measuring ms/token and ms/call. **M2:** compile and run the ParallelAgent design on the local 4090 against 1 synthetic repo + 2 real tasks, and check the five M2 behaviours. **M3 (CPU):** share of thought tokens in carried history (sizes lever #5). Formally park R15–R19. | ~1–2 Kaggle quota-h (quota reset today), local GPU ~3 h, $0 Vertex | M1 + M2 verdicts written down; lever #1 open or closed |
| **1: One upside build, one safe build** | Tue 27 Oct – Sun 1 Nov | first real signal | If #1 is open: build `v2-pair`, run a mechanism check on 4–6 tasks locally (second branch writes a patch; selector rule fires), then **swing20 × 3 paired** on Kaggle 4×L4 (scorer hardware). Safe lane: `v2-lean` paired screen. If #1 is closed: lane B becomes #4/#5 single-change screens. | ~12–24 Kaggle quota-h, ≤ 40 Colab CU, ≤ $15 Vertex | swing result vs kill criteria |
| **2: Confirm or kill** | Mon 2 – Sun 15 Nov | evidence a true +2 exists | Survivor: **4 paired full54 runs** (Colab units renew ~10 Nov) plus 2–3 hosted uploads (wall + public). Upload exact v2 from our account by 15 Nov as the fallback pick (existing owner rule). E4B decision. | ~150 Colab CU, ~24 Kaggle quota-h, 3–5 upload slots | survivor with ≥ +6 over 4 runs and no wall failures, or an honest "no survivor" |
| **3: Lock** | Mon 16 Nov – Wed 2 Dec | two completed, selected submissions | Idea freeze 20 Nov. Reliability uploads only. Final selection by 30 Nov: pick 1 safe, pick 2 upside (or E4B). | uploads only | both picks completed and selected |

**Testing discipline.**
- Screens use the **swing20 panel × 3 repeats paired**, because those tasks carry all the variance. Each screen still gets one full54 run to catch regressions on always-solved tasks and any newly unlocked task.
- One change per candidate.
- A hosted upload yields the wall bit and a ±2-task public reading, nothing more. A timeout costs a slot, not the final score, since we choose among completed runs. With 39 slots, wall-risky candidates can afford an upload; they can't afford to be selected blind.

## 8. Questions for the other advisers (for the consensus check)

Please answer against the facts in sections 1–4, not general advice:
1. With the 12 h wall saturated and the scorer decoding at batch 1, is there any lever **other than concurrent attempts** with a credible true +2/54 that we have not already tested (section 2, item 4)?
2. Given the ADK facts in 4c, what is the simplest **wall-neutral** way to run a second attempt and choose between them? Is "primary unless its tree is empty" the right first selector, or is something that also catches wrong (non-empty) primaries worth its time?
3. What should **pick 2** be under "best of two selections": the highest mean, or the highest variance at a similar mean?
4. Is **swing20 × 3 paired + one full54** a sound screen for a true +2/54 effect, given the ±3 per-run noise and the poor local-to-hidden transfer others report?
5. Is anything in the harness facts misread? In particular: compaction is fixed by the scorer, thoughts are carried, tools are synchronous, and the tool budget is shared across branches.
6. Is the **E4B bonus** worth a final pick for a team at the main-board plateau?

## 9. Where this differs from the Codex reset written the same morning

The Codex reset is [`research/strategy-reset-20261024/`](../strategy-reset-20261024/ASSESSMENT_AND_SPRINTS.md). I found it after writing sections 1–8, and I added my row and five shared facts to its `CONSENSUS.md`.

| | Codex | This assessment |
|---|---|---|
| Next question | Can valid public-behaviour evidence cause a bounded source repair? Finish R19, then evidence acquisition. | Can a second concurrent attempt be paid for with idle decode capacity? M1 and M2 first. |
| Targeted pool | non-empty wrong patches | empty patches (no edit by the cap) |
| Pool size per v2 run (20 ever-solved tasks) | 2.50 tasks | 4.67 tasks |
| Headroom shown on our data | not yet estimated (its q·a·r formula is unfilled) | +2.2/54 for a no-judge rule at full speed; the oracle is +3.4 |
| Main risk | reach too small; feedback may be wrong | staff don't support it; batch slowdown against a ~1% wall margin |
| Cost of first decisive test | ≤ 16 generations, ~10 min GPU | ~1 Kaggle quota-hour + a few local GPU hours |

**Agreement:**
- park prompt tweaks, LoRA and the scout pipeline;
- one mechanism at a time into expensive tests;
- preserve flags;
- prefer a cheap discriminating test.

**Crux to settle first:** which failure pool is bigger and more reachable within the unchanged budget. The numbers above say empty patches, by about 2:1. If an adviser disputes that, the check is a CPU recount on the same six runs, not another debate.

The two first tests do not compete for the same resource: R19 needs ~10 minutes of local GPU, M1 a Kaggle kernel. Both can run before anyone commits to a build.

## 10. Amendment, 2026-10-24 ~09:15 MDT: Sprint 0 closed lever #1. Response to Google's proposal.

Sections 5–7 are kept unchanged as written. This section supersedes the recommendation in section 6.

**Sprint 0 result** (`eval/dev-loop/20261024-sprint0/READOUT_2026-10-24.md`). Both gates failed independently.
- **M1, 4×L4:** two concurrent sequences cost **1.15×** per token (the kill threshold was 1.10). A decode running while the other branch prefills a tool output costs **2.46×**. The "idle GPU" premise is false on this hardware.
- **M2, real harness:**
  - Mechanics work.
  - **ADK's compaction crashes ParallelAgent**: interleaved branch events break its timestamp-range cut. It crashed 1 of 2 real tasks and is not fixable in YAML.
  - Gemma's second branch read for 20 and 26 calls and never edited.
  - Google's assessment had flagged the shared-session compaction hazard in advance. Credit where due.

**What remains of this plan:**
- The two-slot policy (adopt).
- Lever #3, waste removal for wall margin.
- Lever #4, respend into calls or time.
- Lever #5, `include_thoughts: false`.

These are C+/B-grade levers, each worth fractions of a solve on current evidence. Their combination is the realistic next candidate.

**Google's proposal** (`research/r20-drawing-board-assessment-20261024.md`): 28 → 32 tool calls, plus one read allowed after `budget_warning`, plus `/tmp` repro hygiene.
- **Agree:**
  - target the no-edit pool;
  - the call cap binds: 30% of v2 runs end at the 28-call cap before the time cap, 66 of them solved;
  - this is my lever #4, now the strongest remaining one.
- **Factual correction:** it cites `compaction_interval=15`, but the official README §7.2 says 5. Compaction is token-triggered (14,336), not tied to step 15. The "warning at call 18 meets step-15 compaction" story should be re-derived from traces, not from the interval.
- **Wall cost, computed today from v2 traces:**
  - 32 calls add **≈ +3.0% mean task time**, about 20 minutes on a 12 h run.
  - With a ~1% margin (R7), it needs a wall-time offset: v2-tidy's stop-after-budget plus edit-argument lines, ≈ −5%.
  - Under best-of-two final picks, a hosted timeout costs a slot, not the final score.
- **Test design:**
  - Keep the config change (32 calls) separate from the prompt change (the post-warning read). Prompt rules on v2 have lost before (v2-act, −5).
  - An 8-task screen is too small: an identical v2 repeat swung 1W/4L on 20 tasks. Use paired full54 ×2 at scorer pressure, or swing20 ×3.

**Revised next candidate:** `v2-c32` = v2 with `max_tool_calls: 32` and nothing else.
- Screen it against v2 with 2 paired full54 runs at scorer pressure.
- If it holds solves, add the tidy wall offset and make one hosted upload for the finish/timeout bit (owner OK).
- R19 (Codex) can run alongside at ~10 GPU minutes. It targets the smaller wrong-patch pool.

## 11. E4B bonus: small-model leaderboard snapshot (read 2026-10-24; notebook last updated 2026-10-22 23:58 UTC)

Source: https://www.kaggle.com/code/ryanholbrook/gemma-4-developer-agent-small-model-leaderboard (Kaggle staff, updated daily). The full list is the `leaderboard.csv` in its Output.

| Public score | Teams |
|---|---|
| 0.08 | 2 (SIDHAARTH SHREE, Cam-Mark) |
| 0.06 | 25 |
| 0.05 | 24 |
| 0.03 | 29 |
| ≤ 0.01 | the rest of the top 100 |

- The top score of 0.08 is about 5 of 58 tasks.
- Main-board contenders are entering too: Cam-Mark (main 0.22), Deepest Mind (0.22) and MUHAMMED IDRIS BIN YACOOB (main 0.24).
- Inside ±2-task noise this race is near-lottery among ~50 teams at 0.05–0.08 unless someone finds a real edge.
- It costs one of our two final picks. Decide by ~15 Nov.

**Owner decision (2026-10-24):** not worth it if it lowers main-board chances. Both final picks stay on the main board (31B). Revisit only if we are clearly leading the main board, which the owner considers unlikely. No E4B probe is scheduled.
