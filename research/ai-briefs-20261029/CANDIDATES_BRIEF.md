# Brief: propose solve-side candidates that beat v2 (29 Oct 2026)

You are helping a Kaggle team in the Gemma 4 Developer Agent competition. We need better candidates more than better process. Propose **up to five config-only changes to our v2 bundle** that could each add at least **+2 solves per 54 tasks** on paired bench runs, without pushing the hosted run past the 12 h wall.

## Rules for this task

- Read only. Write exactly one file: `research/ai-briefs-20261029/REPLY_<your name>_CANDIDATES.md` (for example `REPLY_GEMINI_CANDIDATES.md`). Change nothing else, and don't commit or push.
- No uploads, no Kaggle kernels or API calls that change anything, no model inference, no downloads, no Docker.
- `AGENTS.md` applies. In particular, never open `fastapi_14482` material, reference or test patches, hidden tests or holdout content. Task IDs and our own traces of public training tasks are fine.
- Don't open `research/second-pick-20261029/`; it is about upload strategy, not candidates.

## What a bundle can change

The model is fixed (`gemma-4-31b-it-qat-w4a16-ct`), and so are the organiser's tools, sandbox and verifier. A bundle is config only: `agent.yaml` (instructions, which official tools, sampling and thinking), `eval_config.yaml`, prompts, and optional skill scripts. The base is v2, `submissions/ext-budgetaware-v2/`: 28 tool calls, 8 min, 4096 thinking, 240 s command timeout, 80 turns.

## The constraints

- **The wall.** In units of v2's bench time, bundles at 0.925 finished hosted, v2 at 1.00 finished, and bundles at about 0.96–1.03 timed out. A candidate must stay at or under about 0.95 × v2, or say exactly what it gives up to buy the time back. Details: `research/r21-reset-20261026/FRONTIER_2026-10-26.md` §A.
- **The noise.** Identical v2 runs move by up to ±3 on 20 tasks. Only an effect of several tasks per 54 can be seen in two paired full54 runs (`research/paper-20261027/MEASUREMENTS_2026-10-27.md` §C1).
- **What has failed already.** `research/strategy-reset-20261027/CANDIDATE_GRADES_2026-10-27.md` §1 lists every v2 variant tested. Prompt rules, skills, sub-agents, sampling, thinking caps, a smaller model and LoRA all came out level or negative. Only v2-c32 (32 calls instead of 28) is positive: +11 over four runs, but it costs about 3% time and timed out hosted. Don't re-propose a tried idea without a concrete reason it would work differently this time.

## What to read

- Failure analysis: `research/r11-v2-failure-taxonomy-20261018.md`, `research/r15-corrective-recovery-20261023.md`, `eval/dev-loop/20261024-measurement/NO_EDIT_SHAPE_2026-10-24.md`.
- Where the time goes: `research/r14-v2-time-audit-20261021.md`, FRONTIER §B–D.
- What changes model behaviour and what doesn't: MEASUREMENTS §C3, §C6, §C7.
- The 0.24 author's bundle and practice runs: `submissions/ext-idris-v24/`, `research/external/20261027/`, mined in `research/strategy-reset-20261027/idris_runs_mining.json` (see MEASUREMENTS, "Mining the 0.24 author's practice runs").
- Per-task traces: `research/r21-reset-20261026/runs_extract.json` and the run roots listed at the top of FRONTIER.

## For each candidate, give

1. **The exact change** against `submissions/ext-budgetaware-v2/`: file, and the text or value before and after.
2. **The mechanism:** which failure class it targets, and why the model would actually behave differently. Note C3: the model often ignores instructions that nothing enforces.
3. **Target tasks:** the public training task IDs where v2 fails and this change plausibly flips the result, with the trace evidence. Also name the tasks v2 solves that it could break.
4. **The time cost** as a fraction of v2's bench time, with the reasoning, and how it stays under the wall.
5. **A falsifiable prediction** for two paired full54 runs (net solves and duration).
6. **A grade** from A to D, using the method at the top of CANDIDATE_GRADES (evidence × size of the failure class × hosted relevance × cost to a decision).

Also propose, separately, **one time-saving change** that cuts at least 8% of v2's bench time without losing solves. Freed time could let a change like c32's extra calls fit under the wall.

Rank the candidates, best first. Keep the reply under about 2,000 words.
