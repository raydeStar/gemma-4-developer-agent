# Small-model prize, sized 20 Nov 2026 (Claude Fable 5.2)

Owner, 20 Nov: "Yes, size it up" (asked: "Size up the small-model prize now that the main-agent search is closed?"). No GPU time, nothing uploaded.

**Verdict: the gap cannot be closed by engineering in ten days, but the prize is a lottery and our untuned baseline is a fair ticket: about 1% to win, 5% on generous assumptions.**

## Rules (forum 751104, host post, read 20 Nov)
- $10,000 to the highest-ranking submission using E2B or E4B, on the private test set. Winner takes all.
- The entry must be one of the team's two final picks. LoRA is allowed. Same tie-break: the earlier entry wins.

## Board (host's daily notebook `ryanholbrook/gemma-4-developer-agent-small-model-leaderboard`, version 33, read 20 Nov)
1,255 teams, best public score each:

| Score | Solved of 58 | Teams |
|---|---|---|
| 0.12 | 7 | 2 |
| 0.10 | 6 | 30 |
| 0.08 | 5 | 147 |
| 0.06 | 4 | 356 |
| 0.05 | 3 | 357 |
| 0.03 or less | 0-2 | 363 |

Mean 3.2. The top has been 7 of 58 since 8 Nov (0.08 on 22 Oct, 0.10 on 30 Oct). A board that only creeps up as entries accumulate is what best-of-many luck looks like.

## Us
E4B baseline, 11 Nov, one draw per arm on the 23-task panel: `e4b-v2r-c28` 7, `e4b-v2r-c60` 4. At v2-reads60's ratio of hosted to panel solves (9.2 of 58 over 13.0 of 23) that is about 5.0 and 2.8 of 58: an ordinary small-model team, on two draws.

## Odds ([`sizing.py`](sizing.py), [`sizing.json`](sizing.json))
Field: every team draws once from the public distribution; a tie loses (we would be the latest entrant).

| Our true mean, of 58 | P(win), spread 1.4 | P(win), binomial spread |
|---|---|---|
| 3 | 0.2% | 1% |
| 4 | 1% | 5% |
| 5 | 5% | 14% |
| 6 | 17% | 27% |
| 7 | 40% | 42% |

The model flatters us: it has no team that is really better than the pack. Each +1 of true mean is worth far more here than on the main board.

## What a ticket costs
One daily slot per hosted run (it replaces an identical v2-reads60 repeat) and, on 2 Dec, one of the two final picks. The second 31B pick is a second run of the same agent.

## Correction, 21 Nov 2026 (Claude Fable 5.2): the odds above are too high, and no better setup is published

Owner, 21 Nov: "Yes, go" (asked: "Spend this weekend's free GPU hours looking for a better small-model setup?"). Reading only, plus our own trace metadata; no GPU time used on new tests.

**Odds.** The table above gave our entry a spread of 1.4 tasks or more. Hosted small-model runs are tighter: a public write-up scored six E4B runs at 3, 3, 4, 5, 3, 4 of 58 (the same files twice: 5, then 4), our 31B agent's five hosted runs have an sd of 0.84, and the board's own top (7, with 30 teams at 6) is what a few thousand runs at about 3.7 +- 0.9 produce. With sd 0.95 for everyone ([`sizing_v2.py`](sizing_v2.py), [`sizing_v2.json`](sizing_v2.json)):

| Our true mean, of 58 | P(win), field of 600-1,255 teams at 3.2-3.7 |
|---|---|
| 4 (where we are) | 0.1% to 0.4% |
| 5 | 1% to 5% |
| 6 | 9% to 27% |

The earlier "about 1%, 5% on generous assumptions" should read **about 0.1% to 0.4%**. The check it failed: an average entrant among 1,255 like entrants wins about once in 1,255.

**Our level, now on six draws.** `e4b-v2r-c28` 7, 4, 5 and `e4b-v2r-c60` 4, 8, 5 of 23: mean 5.5, no difference between the arms, about 3.9 of 58 hosted.

**What is published (Kaggle Code tab, searched "e4b", "e2b", "small model", 21 Nov).**
- Every published E4B bundle is the Budget-Aware v2 setup with the model swapped (kawh1111 "G4 e4b v4", 0.08 for its v3; spiritofvishwakarma "gemma4-small-agents"; dheerajpiduru). That is our entry.
- dheerajpiduru, "Gemma 4 E4B: what moved the score and what didn't" (18 Nov), is the one careful account: six hosted runs between 3 and 5 of 58; prompt edits, a verify-loop prompt and dropping tools moved nothing beyond the one-task run-to-run spread; a public E4B LoRA adapter solved one fewer and ran 48% slower; a LoRA distilled from 31B's solved runs solved 3 of 87 against plain E4B's 6 (it explored until the budget ran out and stopped submitting).
- nooktablet's "oracle SFT" scripts build training data from the tasks' gold patches. Reference patches are off limits in this workspace, and no hosted score is reported.

**How our E4B runs end (138 episodes, trace metadata):** 72% edit and then fail the tests, 24% solve, 4% never edit. It uses 12 tool calls of 28 or 60 and a third of the time, and in 66% of episodes it runs a test after its last edit and then submits. The fix is wrong, not unfinished. No budget, tool or prompt setting we know acts on that, and the public attempts agree.

**Conclusion.** There is no better small-model setup to copy, and nothing we could test this weekend has a mechanism behind it. The queued upload stays (it costs one daily slot); spending a final pick on it is worth about a 0.1% to 0.4% chance at $10,000.
