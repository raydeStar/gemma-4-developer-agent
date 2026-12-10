# Brief: how should we spend the last five weeks? (29 Oct 2026)

You are reviewing strategy for a Kaggle team in the Gemma 4 Developer Agent competition. We want an independent view, so **do not open `research/second-pick-20261029/`** (Claude's own answer to this question) until your reply file is written. Everything else in the repo is open to you.

## Rules for this task

- Read only. Write exactly one file: `research/ai-briefs-20261029/REPLY_<your name>_CRITIQUE.md` (for example `REPLY_CODEX_CRITIQUE.md`). Change nothing else, and don't commit or push.
- No uploads, no Kaggle kernels or API calls that change anything, no model inference, no downloads, no Docker.
- `AGENTS.md` applies. In particular, never open `fastapi_14482` material, reference or test patches, hidden tests or holdout content.
- Plain language. Say how sure you are, and name the fact each conclusion leans on.

## The facts

**How scoring works** (`COMPETITION_RECON.md` §2; check the live rules page if you can browse):
- Score = fraction of hidden tasks resolved. About 120 hidden tasks are split into public (58 tasks; the board shows k/58 truncated to two decimals) and private (about 62).
- Each hosted run processes every hidden task, public and private, one after another inside a 12 h wall that includes sandbox setup. A run over the wall ends as "Notebook Timeout" and has no score.
- One upload per UTC day and one pending at a time. A run takes 24–27 h from upload to score (the latest took 26.7 h).
- Teams select up to two submissions for the final. We believe the final score is the better private score of the two, as usual on Kaggle; we have not confirmed that on the rules page.
- Deadlines: team mergers 25 Nov; final selection 2 Dec 23:59 UTC. The paper track (12 Nov) has separate prizes that ignore score.
- The top public score is 0.24. Ours is 0.18.

**Our hosted runs** (`research/r21-reset-20261026/FRONTIER_2026-10-26.md` §A1, plus later results in `STATUS.md`):

| Bundle | Limits (calls / min per task) | Hosted outcomes |
|---|---|---|
| B00 family (4-min cap) | — / 4 | finished: 0.12, 0.06, 0.05, 0.06 |
| budget-fit | 28 / 8 | finished: 0.15, 0.12 |
| bf-verifyskill4, v5c, v5l | 28–36 / 8, with skills | all three timed out |
| **v2** (`submissions/ext-budgetaware-v2`) | 28 / 8 | finished: 0.18 (ours, 57671612); 0.22 on its author's account |
| v2-c32 (v2 with 32 calls) | 32 / 8 | timed out (57605562) |
| v2-c32-lean | 32 / 8 | timed out (57639992) |
| v2-c32-7m | 32 / 7 | finished: 0.15 (57711443); exact repeat 57749966 pending |

**Bench evidence** (`research/strategy-reset-20261027/CANDIDATE_GRADES_2026-10-27.md` §1, `eval/dev-loop/20261024-c32/READOUT_2026-10-24.md`):
- "full54" = paired runs of a variant against v2 on 54 public training tasks, at a time scale that reproduces hosted pressure (hosted-equivalent ≈ 0.61; v2 scores 12/54 there, matching its 0.22).
- Byte-identical v2 repeats move by up to ±3 on 20 tasks.
- **v2-c32:** net +11 over four paired runs (−3, +8, +3, +3; 20 wins, 9 losses), at hosted-equivalent scales 0.61, 0.61, 0.69 and 0.60. Summed duration vs v2: +3.0, −2.7, +6.0, −6.4%. Agent time from traces: +3.0% [−2.5, +8.9].
- **v2-c32-7m:** one 20-task screen, net 0 (5 wins, 5 losses), duration −8.5%. Truncating c32's traces at 7 min suggests −4 to −1 over two runs.
- Every other v2 variant tried (prompt rules, skills, sub-agents, sampling, thinking caps, a smaller model, LoRA) came out level or negative.

**The wall:** in units of v2's bench time, bundles at 0.925 finished (twice), v2 at 1.00 finished on both accounts, and bundles at about 0.96–1.03 timed out. The cliff is stochastic and somewhere in (0.925, about 1.0].

**A private-score model** (`research/paper-20261027/MEASUREMENTS_2026-10-27.md` §C2, `c2_maxofn.py`): a v2-class bundle averages about 8.5/58 hosted with about 2 tasks of SD per run, so the public top can be reached by luck over many uploads. A v2-class team's expected private score is about 0.165. Check this model; don't just accept it.

**Resources:**
- About 30 hosted uploads remain (one completes about every 26 h; the last useful upload is about 29 Nov).
- Kaggle GPU quota: 30 h a week on 4×L4, resetting Sat 00:00 UTC. One full54 paired run costs about 11 quota-h.
- Off Kaggle: Colab and Vertex within the owner's budget. One candidate test (two full54 pairs) costs about $30 on Vertex or 70–80 Colab units.

**Owner rules:** a solve-side candidate gets two full54 pairs or no test; 20-task screens answer only time or wall questions; one solve candidate a week; every daily upload slot is used (an exact repeat of the leader when nothing else is approved); the upload queue holds any candidate whose measured duration is over 0.95 × v2.

**Current plan:** `research/strategy-reset-20261027/PLAN_TO_FINAL_2026-10-27.md`. This Friday's quota is staged for two full54 runs of v2-c32-7m vs v2 (`eval/dev-loop/20261030-friday/README.md`).

## Questions

1. **Allocation.** To maximise our chance of ranking first on the private leaderboard, how should we use the ~30 uploads, the weekly quota and the off-Kaggle budget between now and 2 Dec? Give a concrete week-by-week allocation and the result that would change it.
2. **The next seven days.** What would you upload each day, and what would you run with Friday's 30 quota-h? Compare your answer with the staged plan.
3. **The model.** List the assumptions in the scoring facts and the C2 model that you think are wrong or untested, and the cheapest check for each (CPU-only work or reading public pages).
4. **Final selection.** How should we pick our two final submissions, and does that change what we should upload now?
5. **Blind spots.** What are we not considering at all (teaming, the paper track, anything else)?

Keep the reply under about 1,500 words. Lead with your answer to question 1.
