# Brief: how do we get a time-starved coding agent to edit sooner? (9 Nov 2026)

Paste everything below the line to the other model. It contains only our own aggregate measurements and public framework concepts: no task text, no patches, no competition code.

---

I want proposals, not a review. Please read the whole brief first.

## The setting

- A Kaggle competition: configure a fixed open model (Gemma 4 31B, 4-bit, served by vLLM on 4×L4) as a coding agent. A hosted scorer runs about 120 hidden bug-fix tasks from Python repositories, SWE-bench style. Score = fraction of tasks whose hidden tests pass.
- **The whole run must finish in 12 hours,** sandbox setup included. That is about 6 minutes per task. A run that goes over scores nothing.
- **A submission is configuration only:** a YAML agent definition for Google's ADK, prompt files, sampling settings and per-task limits. No custom code and no custom tools.
- **What the configuration can set:**
  - Per-task limits, enforced by the harness: tool calls, minutes, model turns, per-command timeout.
  - Generation: temperature, top_p, top_k, max output tokens, stop sequences, penalties, seed, thinking on/off, thinking token budget, thinking level, and whether earlier thoughts are re-sent each turn (they can be dropped from the history while thinking stays on).
  - Tools: any subset of nine fixed tools (run a shell command, read a file with optional line range, exact-string edit, write file, status, submit patch, and three code-graph tools that return little).
  - Agent structure: ADK LlmAgent, SequentialAgent, ParallelAgent, LoopAgent, sub-agents, agents as tools, `include_contents: none`, `output_key`, skills (SKILL.md folders), and callbacks from a closed registry.
  - A LoRA adapter (costs 15–18% decode speed at the scorer's settings).
- **The baseline, "v2",** is the best public configuration: one agent, a long procedural prompt, 28 tool calls, 8 minutes per task, thinking budget 4,096 tokens with thoughts kept in context, temperature 0.2. Nearly the whole leaderboard runs it or something equivalent. Its hosted mean is about 8.5 of 58 public tasks; scores of 0.22–0.24 are the best of about 20 lucky runs. One team sits at 0.29 and has not said how.

## What we measured (about 2,500 episodes of our own)

**How it fails** (142 failed v2 runs under hosted-equivalent limits):
- 54% never edit a source file. 131 of 142 hit a limit (80 the time limit, 51 the call limit).
- It is not lost: the first file it opens is usually the right one.
- No-edit runs are mostly grep-and-read loops up to the call limit (53 of 77), or repeated `python -c` experiments up to the time limit (24 of 77).
- After the framework compacts the context (it keeps text, drops tool outputs), the agent often re-reads what it already read: 20% of failures.
- Within tasks it sometimes solves, a run that edits before call 12 resolves 69% of the time, against 40% otherwise (a correlation).
- Solved runs: median 22 calls, first edit at call 11.5 (about 160 s), 6.7k completion tokens.
- **With 2.6× more time per call, the same agent almost never fails by not editing** (6 of 285) and solves about 16 of 54 development tasks where v2 averages about 12. So this is a clock problem, not a competence ceiling.

**Where the clock goes:**
- About 75% of decode tokens are thinking. Thoughts are re-sent on every turn (31% of context growth); tool output is 57%, and `read_file` is 73% of that.
- Compaction takes 8–13% of agent time, about 28 s per event.
- The model never emits two tool calls in one turn (0 of 12,925 steps).
- Time-capped episodes never resolve (0 of 548).

**What it obeys:**
- Harness limits: always.
- Static rules about a tool argument: partly. "Every `read_file` call must give a line range" halved open-ended reads (22% to 11%).
- Behavioural requests: no. v2's prompt already says "You MUST have edited a source file by call 12". "Never prototype with `python -c`" changed nothing (70% against 72%). An in-prompt budget warning was followed by no change in behaviour.

## What we already tried (each against v2, paired runs)

| Change | Result (net solves) |
|---|---|
| Identical copy of v2 (noise) | −3, −1, −2 on 20 tasks |
| 32 calls (from 28) | **+16 over six runs**, but it finishes the 12-hour wall only 1 time in 10 |
| 32 calls with a 7-minute cap | 0; finishes the wall |
| Line-range reads rule | **+6 over two 23-task screens**, time unchanged |
| Thinking budget 1,024 or 2,048, calls unchanged | −1, −2; saved only 1–3% of time because turns rose |
| 6-minute cap with thinking 2,048 | −5 |
| Temperature 0.4 / 1.0 | −3 / 0 |
| "Act, don't prototype" prompt rules | −2, −3, −1 |
| Notes to survive compaction | −4 |
| Self-check before submitting | −1, −5 |
| Locator skill; probe skill | −2; −6 |
| Two sub-agents in sequence (locate, then fix) | −6, −6, and 10–14% slower |
| Parallel second attempt (ParallelAgent) | Crashes when the framework compacts context; about 15% slower per stream |
| Shell-only tool set | −5 |
| 12B model in place of 31B | 3 of 20 against 7.5 |
| LoRA trained on our own solved runs | −5 |

One 23-task paired run cannot separate anything under about ±3. Confirming +2 per 54 takes about 14 paired full runs, and we can afford about six small runs a week.

## What we are about to run

A grid on v2 plus the line-range rule, at the same 8-minute cap:
- thinking (off, 512, 1,024, 2,048 tokens) × call limit (28, 44, 60), to trade thinking tokens for calls. Shorter thinking was never tested together with more calls.
- full thinking (4,096) with earlier thoughts not re-sent × call limit (28, 32, 44). We have not knowingly tested this before.

## What I want from you

1. **Up to eight mechanisms that would make this agent commit to an edit sooner, or do more useful work per second, using only the configuration surface above.** For each:
   - exactly what to set or write;
   - whether it is enforced by the harness or only requested of the model (we have learned to distrust requests);
   - what it costs in time per task;
   - your expected effect in solves per 54, with a range;
   - the one-run result that would make you drop it.
2. **Your forecast for the grid:** which cell wins, and by how much against the 4,096 × 28 baseline. Name any cell you would add or drop, and why.
3. **Agent structures we may have dismissed too early.** For example: a loop of short, context-light turns (`include_contents: none` with state in `output_key`) so that thoughts are not re-sent and compaction never fires; or a first agent that is forced to end after N calls with a second that can only edit and test. Say how the hand-off would avoid the slowdown our two-agent test showed.
4. **How might a team reach 0.29** (about 14 of 58 as a true mean, roughly 6 per 54 better than v2) within these rules? Rank your guesses.
5. **The small-model prize.** The same contest has a $10k prize for the best score with a 4B-class model (Gemma 4 E4B). It is several times faster, so the 12-hour wall stops binding. What would you change for it: limits, thinking, prompt style, structure?

Please do not suggest: custom tools or code, longer per-task time for the 31B model (the wall forbids it), more prompt exhortations, or anything in the "already tried" table unless you say what you would do differently and why that changes the outcome. Answer as a ranked table followed by short notes.
