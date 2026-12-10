# v5c / v5d audit, 54-task held-out panel (2026-10-15)

This is a CPU-only, read-only analysis. I ran no inference, services or new tasks. I read run
summaries (resolved flag, the agent's own patch, durations, error_message) and agent traces.
The script drops `test_output_tail` (evaluator output) on load. I did not open reference patches,
hidden tests or `fastapi_14482` material.

- Script: `audit_v5c.py`. Run it with `python -I audit_v5c.py`.
- Outputs: `metrics.json` (aggregates, per-run rows, stability) and `tables.md` (the full
  54-task stability table and one row per run-B run).
- Runs used:
  - **A**: `full54b-return-v25`, v5c 19/54 vs editguard 14/54. Summaries only.
  - **B**: `full54-v5d-return-v27`, v5c 16 vs v5d 16. Traces included.
  - **S**: `sanity12-v5c-return-v23`, v5c and v5a on 12 tasks. Traces included.
- Infrastructure rows in A: v5c sqlfluff_5074 (exit -1, timeout), editguard pvlib_1832 (exit -1)
  and pydicom_901 (exit 2). All three are unsolved and do not change any class.
- The marshmallow/sqlfluff import failure from the 10-14 audit is gone. Both repos have solves
  in A and in B.

**Measured** means counted from traces or summaries. **Inferred** means my reading or a heuristic.
The run-B denominator is 54 tasks per arm. One run of a 54-task panel moves about ±3, so treat
any single-digit difference below as a suggestion, not a verdict.

## 1. Stability (measured)

The core runs are v5c A, v5c B and v5d B.

| class | tasks | which |
|---|---|---|
| always solved (3/3) | **12** | marshmallow_1810, pvlib_1154/1224/1349/1589/1738, pydicom_1000/800, sqlfluff_2419/2573/4753/5206 |
| flaky (1–2 of 3) | **10** | marshmallow_1524/1702, pvlib_1160/1165/1193/1606, pydicom_1050/965, sqlfluff_4151/4834 |
| never solved | **32** | every remaining task |
| **reachable** (solved by any arm in any run: A incl. editguard, B, S incl. v5a) | **22** | the 12 always-solved plus the 10 flaky; editguard and v5a add no new task |

- **Ceiling.** The union of the two run-B arms is 19. Any v5c run is 21 (with S). The realistic
  ceiling for prompt and skill work on this panel is therefore about 22. The other 32 tasks have
  never been solved by any 31B bundle.
- **Same-bytes repeat.** v5c went 19 → 16 between A and B. Over 54 tasks that is 5 flips.
- **Pair in B.** v5c and v5d each had 3 wins over the other, a wash.

## 2. Run-B failures (76 failing runs; v5c 38, v5d 38)

### How the failing runs ended (measured)

| | v5c | v5d |
|---|---|---|
| hit the 36-call budget | 23 | 19 |
| 8-minute timeout | 4 | 5 |
| submitted | 11 | 14 |

- **The call budget binds, not the clock.** Runs that hit the budget averaged 4.95 min (v5c)
  and 5.38 min (v5d), about 3 minutes short of the time cap.

### Mechanisms (measured, mutually exclusive, in priority order)

| mechanism | v5c | v5d | total |
|---|---|---|---|
| **M1 no/late edit**: no `.py` source change, or first successful edit at call ≥27 | 22 (17 none + 5 late) | 21 (7 + 14) | **43** |
| **M2 false PASS**: edited, last verify-fix verdict PASS, task fails | 9 | 10 | **19** |
| **M3 verify-fix not PASS at the end**: FAIL / WEAK / REGRESSION / UNVERIFIED | 7 | 7 | **14** |

**First-edit position against solve rate (measured, correlational):**

| first successful edit | v5c | v5d |
|---|---|---|
| call ≤10 | 7/14 | 10/16 |
| call 11–26 | 8/17 | 2/13 |
| call ≥27 | 1/6 | 4/18 |
| never | 0/17 | 0/7 |

### Other measured observations

- **Verification use.**
  - Failing runs that ran verify-fix: v5c 19/38, v5d 25/38.
  - Failing runs that ran the repo's tests with their own pytest: 11 and 9. diffcheck also runs
    nearby existing tests on every verdict.
  - Failing runs that ran `g4edit --check`: 14 and 17.
- **The PASS verdict is a coin flip at run level.**
  - Runs with any PASS: 20 for v5c (9 solved) and 19 for v5d (9 solved).
  - At call level: 21 false PASS against 19 true PASS.
  - REGRESSION appeared in 7 solved runs. For example, pvlib_1154 v5d was REGRESSION three
    times and still solved.
- **Malformed verify-fix calls.** v5c 7, v5d 3. The argument arrives as
  ``file_path='scripts/diffcheck.py`,skill_name:'``. The g4-edit install call, which the prompt
  phrases as "skill_name = g4-edit … (plain values)", was malformed 0 times in 97 calls.
  *Inferred:* the backticked `key="value"` phrasing in the verify-fix instruction causes it.
- **Editor.**
  - NOT_APPLIED: v5c 42 / 115 attempts, v5d 22 / 100. v5d's fallback works.
  - Loops of 3 or more consecutive NOT_APPLIED: v5c marshmallow_1524 (16 failures, streak 12;
    v5d solved it in 12 calls), v5c sqlfluff_2625, v5d pydicom_958, v5d sqlfluff_4834.
- **Install order.** 9 v5c runs never installed g4-edit. 11 runs tried an edit before
  installing it.
- **Compaction and re-reading.**
  - Prompt-token drops of ≥1500 (compaction): 109 in v5c and 108 in v5d, about 2 per run.
    Failing runs average 2.15, solved runs 1.65.
  - About half of all `read_file` calls re-read a range already seen: 336 of 658 (v5c) and
    277 of 634 (v5d).
  - 77% of those re-reads came after the first compaction. pvlib_1140 v5c is typical: it
    re-greps and re-reads `prepare_inputs` after each summary and runs out of calls before
    editing.
- **Whole-file reads.**
  - 137 (v5c) and 129 (v5d). 236 of 254 were truncated by the tool, so the agent mostly got the
    top of the file.
  - Each one added about 1.7k prompt tokens, against about 0.6k for a ranged read.
  - The first prompt is already about 5.9k tokens (median), so the 14,336-token compaction
    threshold leaves about 8.5k tokens of working room.
- **Call mix before the first edit (per run, measured).**
  - No-edit runs: 14.5 ranged reads, 11.8 searches and 3.5 whole-file reads.
  - Runs with a first edit before call 11: 1.9 ranged reads, 1.3 searches and 0.9 whole-file reads.
  - No-edit runs also wrote 2.0 check/repro scripts before editing, which the prompt forbids.

## 3. Flaky tasks: what differed (B traces, A/S patches)

**Localization was mostly the same in solving and failing runs** (same file and same hunk
function, from the agent's own patches). The differences were in execution:

| task | failing run(s) | what differed |
|---|---|---|
| marshmallow_1524 | v5c A, B, S | v5c B looped in the editor (16 NOT_APPLIED) and edited at call 32. S/B fixed `Email` only; the v5d solve changed `URL` and `Email` (A's v5c patch did too) |
| marshmallow_1702 | v5d B | edit at call 31, then REGRESSION. v5c B also edited at call 31 and solved on the graded tree |
| pvlib_1160 | v5c A, B | no edit. v5d B solved with its only edit at call 36, same file as S's solve |
| pvlib_1165 | v5c B | no edit (36 calls, 3.5 min). v5d edited at call 34 in the same hunk and solved |
| pvlib_1193 | v5c B, v5d B | no edit / edit at call 27, both timed out. A solved in the same hunk |
| pvlib_1606 | v5c A | timed out at 15 calls. Both B arms edited by call 8 and passed |
| pydicom_1050 | v5c B, v5d B | same hunk as the solves. v5c edited at call 30 and never verified; v5d got a false PASS |
| pydicom_965 | v5c B, v5d B | no edit in either (repro-script loop, 3 compactions). A solved |
| sqlfluff_4151 | v5d B | same hunk, one hunk where the solves had two, false PASS |
| sqlfluff_4834 | v5d B | edited at call 30 in a different file (LT01) from the solves (sequence.py) |

- **The pattern (measured).** 8 of the 12 failing flaky runs in B are M1: no edit, or a first
  edit at call ≥27. 2 are false PASS.
- **Time.** Solving runs were not systematically slower or faster. The budget, not the clock,
  ended most failing runs.

## 4. Timing (v5c)

- **Minutes per task (measured).**
  - Run A: mean 5.26, p50 5.21, p90 8.17.
  - Run B: mean 5.07, p50 4.72, p90 8.04.
  - About 254–263 min per 50 tasks.
- **Where the time goes (measured).**
  - Model 82% and tools 12%. The other 5% is unattributed, *inferred* to be compaction summary
    calls and harness overhead.
  - Model steps ≥20 s are about 10% of steps but carry 48% of model time.
  - Completion tokens per step: p50 101, p90 700, max 3,425.
  - 33 of 1,695 steps (2%) reached ≥2,048 completion tokens. No step reached 4,000, so the
    output cap never binds.
  - The fitted cost is about 0.0216 s per completion token (about 46 tok/s) plus 1.9 s per step.
- **Time after the first PASS** is 4.9% of the total; after submit, 7.5% (from the summary).
  In the trace, post-submit work averages about 9 s per run. It is mostly a ~265-token
  closing summary.
- **Cheap savings (estimates, inferred).**
  - A one-line closing message saves about 4–6 s per run, about 1.5%.
  - A thinking budget of 1536 saves at most about 11 min per 274 (≤4%). Completion tokens also
    include tool-argument text, so this is an upper bound. 1024 saves at most about 25 min
    (≤9%), with an unknown quality cost.
- **Do not raise the call budget.** Budget-ended runs would buy about 1.5 min each from
  roughly 25 runs, about +0.6 min per task. That pushes 120 tasks to about 11.4 h against the
  12-h wall.

## 5. Ranked mechanisms and changes (prompt/skill/limits only; no list-shaped tool-argument examples)

### 1. M1 no/late edit: 43 of 76 failing runs (v5c 22, v5d 21)

- **Proposed change: a context-economy plus commit block.**
  - (a) Make the g4-edit install the **first** call.
  - (b) Never call `read_file` without `start_line`/`end_line`. Read at most about 80 lines
    around a `git grep -n` hit.
  - (c) Add: "If earlier turns have been replaced by a summary, do not re-read files or rerun
    searches to re-check; act on the summary and make your edit now."
  - (d) No check or repro scripts before the first edit. This rule exists already; restate it
    next to the 12-call rule.
  - (e) Cut the system prompt by about 500 tokens by dropping the per-verdict list, which
    duplicates diffcheck's own `advice` field. That delays compaction.
- **Recoverable (inferred).** In B, 10 M1 failures are on reachable tasks where another run
  solved the same hunk (v5c 6, v5d 4). Converting half gives about **+2 to +3 per 54-task run**,
  plus perhaps 0–1 from the 33 M1 runs on never-solved tasks.
- **Time.** Roughly neutral: it removes about 1.7k-token reads and about 7 re-reads per failing
  run.

### 2. M2 false PASS: 19 runs; 7 tasks false-PASS in both arms

- **Proposed change: tighten what `check_issue.py` must assert.**
  - Assert each concrete requirement the issue names: function or parameter names, exact
    message or exception type, return type.
  - Cover every variant the issue mentions. marshmallow_1524 needed both `URL` and `Email`.
  - Go through the public API from the issue's own example.
  - In SKILL.md, say plainly that PASS means "your check passed", not "the issue is solved".
- **Recoverable (inferred).** About **0–2**. Most of these are never-solved tasks where both arms
  misread the specification the same way.

### 3. M3 verify-fix not PASS at the end: 14 runs (plus 4 editor-loop runs)

- **Proposed changes.**
  - Phrase the verify-fix call like the install call: "call run_skill_script with skill_name =
    verify-fix and file_path = scripts/diffcheck.py (plain values)". This removes the 10
    malformed calls (measured).
  - Make FAIL with `same_error` mean "fix the check first".
  - Allow two verify-fix runs instead of three, so a stuck run reaches submit before the cap.
  - Keep v5d's editor fallback.
- **Recoverable (inferred).** About **0–1** tasks, plus about 1 call saved in the 9 affected runs.

### Cheap time trims (bundle with any of the above)

- Change "Output a short summary" to "end with one sentence" (about −1.5%).
- Thinking budget 1536 is an optional, separate lever (≤ −4%).

## Recommendation

**Build v5e = v5d + change #1, folding in the verify-fix phrasing fix and the one-line ending.**
Screen it as a paired full54 against v5d.

- The expected lift (+2–3) is about the size of run noise (±3). Do not judge it on one panel's
  total.
- Instead, check the measured mechanism counts first:
  - fewer no-edit runs (24 in B);
  - first-edit median below call 12;
  - re-reads below 25% of reads;
  - whole-file reads near 0.
- Only then look at solves.
