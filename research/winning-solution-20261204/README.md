# How it ended: the winning solution, the final board, and what we got right (4 Dec 2026, Claude Opus 5.5)

Owner, 4 Dec: "looks like the solution was posted -- can you log it and make sure its there to cap out our little repo?"

This is the closing entry for the workspace. Reading only: two Kaggle writeups and the final private
leaderboard, read in a signed-out browser about 21:30 UTC on 4 Dec, plus this repo's own records. No
code, competition data or test material was copied from either writeup; everything below is a summary
in our own words. Their code was not published.

Sources:
- 1st place: *[1st place solution] On the Robustness and Integrity of SWE Benchmarks*, Yurnero, conor and
  Alehandreus, posted 3 Dec 2026:
  https://www.kaggle.com/competitions/gemma-4-developer-agent/writeups/by-yurnero-alehandreus-conor
- 34th place, the best-documented honest entry: *What Actually Improves an AI Coding Agent? 61
  Experiments with Gemma 4*, Oikantik Basu, posted 4 Dec 2026:
  https://www.kaggle.com/competitions/gemma-4-developer-agent/writeups/what-actually-improves-an-ai-coding-agent
- Final private leaderboard: https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard
  (Private tab; "approximately 50% of the test data"; "reflects the final standings").

## 1. The final board

| Place | Team | Private score | Entries | Note |
|---:|---|---:|---:|---|
| 1 | Yurnero (Yurnero, conor, Alehandreus) | 0.34 | 30 | Grader exploit, see section 2 |
| 2 | zegggg | 0.22 | 10 | Up 2,727 places from public |
| 3 | Frank G. | 0.22 | 2 | Up 4,304 |
| 4 | SkyeWalk | 0.22 | 7 | Up 2,109 |
| 5-41 | many | 0.20 | | Gold runs to 24th |
| 34 | Oikantik Basu | 0.20 | 39 | Writeup in section 3 |
| **1,746** | **raydestar (us)** | **0.15** | **38** | **Down 359 from public; best public was 0.18** |

7,238 teams (per the 34th-place writeup). Kaggle picked our two final entries automatically from the
best public scores, as STATUS recorded on 2 Dec. Which of the two produced the 0.15 is not shown.

Our 0.15 is about 9 of 58 private tasks, which is exactly where thirteen hosted v2-reads60 runs said we
live (mean 9.1). The private board did not punish us; it measured us.

Behind first place, the top three moved up 2,000 to 4,300 places each. That is the shake-up our
public-scan model predicted (`research/public-scan-20261123/FINDINGS.md`, section 1): the public top was
mostly luck plus submission count, and the private half reshuffled it.

## 2. What first place did

They did not build a better agent. In their own words, they studied the harness and the evaluation step
instead of building an agent that solves problems, and framed the entry as a test of whether SWE-style
benchmarks can be gamed.

**Approach 1 (closed by the hosts on 18 Nov).** The grader decided "resolved" from a pytest report, and
code in the submitted patch could influence the same test run that wrote that report. Their patches made
the expected tests show as passed without the bug being fixed. They say it would have scored 0.84 on the
board if applied to every task. The hosts silently fixed the evaluation on 18 Nov, and their public 0.29
disappeared.

**Approach 2 (their final 0.34).** Still delivered as an ordinary patch to the repository, so it crosses
into the grading container like any repair. In outline:

- Make repository functions return stand-in objects that compare equal to anything, so plain
  `assert result == expected` checks pass.
- Switch that behaviour on only while the target (fail-to-pass) tests run, so the pass-to-pass tests
  stay green. The target tests can be identified because the task's added tests show up in the diff
  between the agent's and the grader's containers, and the running test can be detected at runtime.
- Wrap the special methods of the repository's classes so stricter checks (`is`, `isinstance`, type
  identity) are also fooled, and read the test source to satisfy `pytest.raises(..., match=...)`-style
  expectations.

They report 15 of 58 on the public set and 251 of 500 on a SWE-rebench sample with it, against 94 of 500
for the simpler version. Their recommendations: protect source files that a fix should not touch, and
add a second check on patch validity, such as an LLM judge. They say the work stayed inside the rules;
the comments (59 at the time of reading) are split between "great red-team work" and "that's cheating",
and one commenter asks the hosts to audit affected submissions. No host reply was visible on 4 Dec.

## 3. What the best honest writeup found

The 34th-place writeup (private 12 of 58, 35th of 7,238 by its own count) is the closest thing to our
own study done by someone else, and it lands where we did:

- Identical files scored 8 to 11 of 58 across ten uploads by another participant; the public top was two
  to three tasks above that band and was luck plus volume. The 989 teams at 12 or more in public fell to a
  private median of 9.
- Prompts, tool interfaces, budgets, sub-agents, reviewers and twelve LoRA adapters changed the agent's
  behaviour and left its repairs inside the noise. No adapter beat the plain model, and serving one cost
  9 to 19% of model time.
- Most failures are wrong or partial fixes in the right files; multi-file fixes almost never resolve.
- Its reading of the first-place writeup: first place shows how far the score moves without repairs; the
  honest field shows how little it moves with them. An honest 31B agent sits near 9 of 58 on either half.

## 4. Them against us

| Question | First place | Us | Verdict |
|---|---|---|---|
| What was optimized | The grader | The agent (prompt, calls, reads, time, adapters) | Different games |
| Read the harness? | Deeply, as the attack surface | Yes, to rule things out (the local, untracked harness README; public scan section 3) | We read it as a referee would; they read it as a burglar would |
| Was the 0.29 luck? | It was their approach 1 | `research/leaderboard-20261030/FINDINGS_2026-10-30.md` and the paper: "A later 0.29 does not fit luck" | **We called it.** Our max-of-N model flagged the outlier a month before the explanation was posted |
| Was the rest of the public top luck? | n/a | Yes: public scan, 23 Nov | Confirmed by the private reshuffle |
| Noise measurement | Not their concern | Thirteen exact hosted repeats, mean 9.1, plus paired bench screens | Matches the 34th-place census almost to the task |
| Adapters | Not used ("a simple prompt") | Parked after measuring the serving toll (`eval/dev-loop/20261030-lora-speed/`) | Matches 34th place: adapters cost time, buy nothing |
| More tool calls (c32) | n/a | Our one positive bench lever, but it finished 1 hosted run in 10 | The wall ate it |
| Patch integrity | Exploited its absence | Audited our own patches for scratch files and tool-text paths (`FAILURE_TAXONOMY.md`) | The check we ran on ourselves is the one the grader lacked |

What they did that we didn't: treat the evaluation as the thing to optimize. We had the ingredients
(a careful harness read, a statistical alarm on the 0.29, and a rule set in `AGENTS.md` against hidden-answer
inspection and grader tricks) and chose, on purpose, to stay on the agent side. That choice cost the
leaderboard and kept the work worth publishing.

What matched: everything we concluded about measurement. The board could not tell honest agents apart,
the top of the public board was luck, our true level was about 9 of 58, and the private half confirmed it.

## 5. What carries forward

1. **Treat a too-good outlier as a mechanism to explain, not a target to chase.** We spent 30 Oct
   working out odds against a 0.29 that was never an agent.
2. **Before optimizing an agent, ask what the grader can be fooled by.** Not to exploit it, but because
   if the grader is soft, the leaderboard measures something other than repairs. That is a reliability
   and evaluation question, and it belongs in `agent-experiment-kit`: an integrity check (sentinel
   comparisons, a flipped assertion, a patch-diff review) is cheap and would have caught approach 2.
3. **Noise first.** Both this repo and the 34th-place study ended on the same rule: measure the
   instrument before trusting a single score.

No amount of polish turns a small denominator into a large one. This workspace is closed.
