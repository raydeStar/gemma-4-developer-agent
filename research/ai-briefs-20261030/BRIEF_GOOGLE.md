# Brief for Google: what does the outside world know about beating v2? (30 Oct 2026)

You are helping a Kaggle team in the Gemma 4 Developer Agent competition (`gemma-4-developer-agent`). On 29 Oct the team **Yurnero** (user `samson8`) moved to **0.29 public (17 of 58 tasks)**. For three weeks the top had been 0.24 (14), no team has ever shown 15 or 16, and v2-class bundles like ours average about 8.4 of 58. We want outside evidence, from the web and the literature, on how bigger gains are being made and whether our plan is right.

## Rules for this task

- Write exactly one file: `research/ai-briefs-20261030/REPLY_GOOGLE.md`. Change nothing else in the repo, and don't commit or push.
- **Read only on the web:** no posting, commenting, voting, messaging or contacting anyone; no downloads; no Kaggle submissions or kernels.
- `AGENTS.md` applies. Never open `fastapi_14482` material, reference or test patches, hidden tests or holdout content.
- **Cite every claim** with a URL, the date you read it, and whether it is *measured* (someone ran it and reports numbers) or *inferred/claimed*.
- **Task IDs:** last time 8 of the task IDs you cited were not in our set. Our 54 tasks are listed in `eval/dev-loop/20261030-friday/confirm-full54-c32-vs-v2/dataset/queue.json` (`configs.full54.tasks`). Name a task ID only if it is on that list, or say clearly that it is not.
- Give your own view first. `research/leaderboard-20261030/FINDINGS_2026-10-30.md` has what we found this morning (§1–3) and our current recommendation (§4–5). Read §4–5 last and say where you disagree.

## Questions

1. **The 0.29.** Look for anything public that explains it or points to a method:
   - the competition forum (all pages and comment threads since ~20 Oct, not just titles);
   - the Code tab, sorted by score and by recent;
   - the competition Discord, if readable without an account action;
   - GitHub;
   - X/Twitter;
   - blogs;
   - Kaggle Writeups on the paper track (`gemma-4-developer-agent-paper`), if any are visible.

   Also check what else Yurnero / `samson8` has published on Kaggle or GitHub. If nothing explains it, say so plainly; that is a useful answer.
2. **Thinking off vs on for Gemma 4 31B agents under tight time.** Find every measured comparison you can, with task counts, limits and solve numbers: forum threads 746250 and 752671, and others. Then:
   - We know of one report of 23 vs 48 solved of 129 at a 60-minute cap, and one of no difference at n = 12 under budget-fit limits. What else exists?
   - Does anything show thinking off with **many more tool calls** under an ~8-minute cap?
3. **Small models.** For the $10k E2B/E4B bonus (forum 751104; board in Ryan Holbrook's "Small Model Leaderboard" notebook):
   - What configurations reach 0.08–0.10?
   - Is anyone reporting E4B LoRA gains?
   - Does the copying-tensor fix (forum 753277) help agent scores?
4. **Literature 2025–2026** on coding agents under a fixed time or token budget: when does acting beat thinking, and how do you allocate a budget across many tasks? Our earlier review is §4 of `research/r21-reset-20261026/EXTERNAL_2026-10-26.md`; add only what is new or that contradicts it. Note the strength of each source.
5. **Your recommendation.** Given §1–3 of FINDINGS, where would you spend roughly 30 GPU-hours a week for the next four weeks?
   - Consider: the main board, the small-model bonus, the paper track, and teaming before the 25 Nov merger deadline.
   - What would you stop doing?
   - Give a locked prediction for one "act-first" screen: `thinking_budget: 0` plus about 60 tool calls, against v2 on our 23-task panel; net solves over two pairs.

Keep the reply under about 2,500 words. Separate measured facts from inference throughout. If a number cannot be traced to a source, leave it out.
