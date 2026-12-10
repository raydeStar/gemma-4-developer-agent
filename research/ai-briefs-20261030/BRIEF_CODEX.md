# Brief for Codex: find the levers we haven't pulled (30 Oct 2026)

You are helping a Kaggle team in the Gemma 4 Developer Agent competition. On 29 Oct one team jumped to **0.29 public (17 of 58 tasks)**. For three weeks the top had been 0.24 (14), no team has ever shown 15 or 16, and v2-class bundles like ours average about 8.4 of 58. If that gain is real, small edits to v2 cannot catch it. Our best measured lever, 32 tool calls (c32), is worth about +2 per 54 tasks. We want your independent view on where a bigger gain could come from, grounded in the scorer's code and our traces.

## Rules for this task

- Read only. Write exactly one file: `research/ai-briefs-20261030/REPLY_CODEX.md`. Change nothing else, and don't commit or push.
- No uploads, no Kaggle kernels or API calls that change anything, no model inference, no downloads, no Docker.
- `AGENTS.md` applies. Never open `fastapi_14482` material, reference or test patches, hidden tests or holdout content. Task IDs and our traces of public training tasks are fine.
- Give your own view first. `research/leaderboard-20261030/FINDINGS_2026-10-30.md` has the facts (§1–3) and our current recommendation (§4–5). Read §4–5 last and say where you disagree.

## What we know

- **Where time goes.** v2 finds the right file within about two calls; localization is not the problem. Failures run out of calls or out of time. About 75% of decode tokens are thinking, and decode is about 98% of task time. The hosted wall leaves v2 about 1% margin.
  - Sources: `eval/dev-loop/20261024-measurement/NO_EDIT_SHAPE_2026-10-24.md`, `research/r14-v2-time-audit-20261021.md`, `research/r21-reset-20261026/FRONTIER_2026-10-26.md`.
- **What failed.** Every v2 variant tested is listed in `research/strategy-reset-20261027/CANDIDATE_GRADES_2026-10-27.md` §1. Thinking caps lose because the model spends the saved time on extra turns (`research/paper-20261027/MEASUREMENTS_2026-10-27.md` §C6).
- **LoRA on the 31B.** It slows decode by about 20% on the scorer's flags, at any rank (`research/r1-lora-feasibility-20261015.md`). Our adapter, trained on v2's fastest solves, lost 5.
- **ParallelAgent.** Concurrency costs 1.15× per stream at two streams, and ParallelAgent with tools crashes in the pinned ADK (`eval/dev-loop/20261024-sprint0/READOUT_2026-10-24.md`).
- **Models.** Submissions may use the 31B, 12B, E4B or E2B, one variant per submission. E4B/E2B entries compete for a separate $10k small-model bonus, whose public board tops at 6 of 58.

## Questions

1. **Scorer-surface audit.** From the pinned wheels in `official/hosted-wheels-0.2.13/` (`adk_submission` 0.2.13, `swegemma` 0.2.10), list every setting a bundle controls:
   - agent.yaml schema fields;
   - `eval_config.yaml` fields and their allowed ranges (`SubmissionLimits`, `GenerationConstraints`);
   - compaction and context-cache settings;
   - adapters;
   - workflow agents;
   - tool-output limits;
   - anything else.

   Mark each as tested by us (cite the file), untested, or not bundle-controllable. Flag any untested one that could plausibly move total time or solves by 5% or more, with the code path that makes you think so.
2. **The thinking question, from our traces.** Using `research/r21-reset-20261026/runs_extract.json` (415 traced v2 episodes) and the run roots it lists:
   - Of v2's solved episodes, how much of their time went to thinking?
   - How many solves had little thinking?
   - What does that imply for an "act-first" bundle (`thinking_budget: 0` with many more tool calls, the same 8-minute cap)?
   - Give your best prior: net solves per 54 against v2, total duration, and the probability of at least +3.
3. **Exact specs for two staged candidates**, against `submissions/ext-budgetaware-v2/`:
   - **(a) act-first.** Propose the call count and any prompt changes. Check that the `thinking_budget: 0` path is accepted end to end, and say what else breaks when thinking is off: the reasoning parser, carried thoughts, prompts that refer to thinking.
   - **(b) E4B baseline:** v2's config on `gemma-4-e4b-it-qat-w4a16-ct`. Cover what must change, the vLLM/parser risks (the gemma4 tool parser can loop forever on an array tool argument, forum 753973, and we avoid JSON or backticked list examples for array arguments for that reason; the E4B copying-tensor bug, forum 753277), and whether the call count should rise because E4B is fast.
4. **Anything bigger.** If you were trying to reach 15+ of 58 with this scorer, what would you test first, and why? An idea we already tried needs a concrete reason it would behave differently now.
5. **Locked predictions,** before any run, for:
   - (a) act-first vs v2 over two 23-task screen pairs (`eval/dev-loop/PIPELINE_2026-10-29.md`): net solves and duration ratio;
   - (b) E4B baseline: solves out of 54 on one full54 run.

Keep the reply under about 2,500 words. Rank your ideas best first, grade them A–D by evidence × size of the failure class × hosted relevance × cost, and cite a file or code line for every factual claim. Codex has been accurate and refuses to pad; please keep doing both.
