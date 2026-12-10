# Contrastive lessons from flipped full54 tasks (Harness²-style Compose, by hand), 2026-10-18

CPU-only and read-only. No inference, no uploads, no new task runs. Inputs were run summaries (resolved flag,
agent patch, minutes, tool calls, error message) and agent traces. I did not read `test_output_tail`, reference or
test patches, holdout content or fastapi_14482, which is not in this panel anyway. Scripts in this folder:
`contrast_pairs.py` → `contrast_metrics.json` and `contrast_hops.py` → `contrast_hops.json`; run each with `python -I`.

**The idea.** Harness² composes harness edits from behavioral contrasts between paired executions of the
same task. Here a pair is a resolved run and an unresolved run on the same task, either from two arms or
from repeats of one arm. Comparing runs within one task controls for task difficulty, which the earlier
cross-run averages did not.

## What the evidence covers

| Set | Runs | Flipped tasks | Notes |
|---|---|---|---|
| v5 family + budget-fit, summaries | 702 runs, 13 arm-runs (v5c ×2, v5d ×5, v5e, v5g, v5i, v5j, v5l, ext-budgetfit-v5) | **19/54** (30 never solved, 5 always) | Summary-level contrasts only |
| v5 family, **traced** | 216 runs (r27 v5c+v5d, r5e v5d+v5e) | **13/54** with a traced pass and a traced fail | Main trace contrast. v5g/i/j/l and budget-fit traces are not on disk (summaries only) |
| budgetaware-v2 family, traced | 188 runs (v2 ×3, v2-fast6, v2-notes, v2-think2048) | 13/54 | Supplementary only. Hosted-cap time emulation (time_scale 0.61–0.79), so timeouts are not comparable with the v5 runs |

Task counts are distinct tasks. A repeat on the same task counts once. Run noise is about ±3 solves per 54,
so a lesson backed by 1–2 tasks is an anecdote with a table.

## Contrast summary (measured)

1. **Unresolved runs fail with the right file and the wrong fix, or with no edit at all. Localization almost
   never decides the outcome.** Of 104 failed runs on the 19 flipped tasks (v5 + budget-fit summaries), 58 runs
   on 15 tasks changed a file that some resolved run also changed. Another 33 runs on 7 tasks left no
   source change in the patch, and 12 runs on 7 tasks timed out. Only 1 run on 1 task edited a different file.
2. **No-edit failures had already read the right spot, early.** On flipped tasks, every v5 no-edit failure
   (10 runs, 6 tasks) had read a line range that a resolved run later edited. The median first read was at
   call 2.5. In v2 it was 50 of 51 runs, on 17 tasks, at median call 2. ("Read" means the read range overlaps
   the passing hunk, so it is a loose test.)
3. **No-edit failures run out of calls, not minutes.** v5 traced runs had 43 no-edit failures on 22 tasks.
   39 of them hit the 36-call cap, and 34 of those still had at least 2 of the 8 minutes left at Colab parity.
   They all received the harness `budget_warning` on every tool result for their last 10 calls and still
   did not edit. Examples: pvlib_1160 (v5c), whose final call was an edit before the editor was installed,
   and pydicom_965 (v5d r27), which read `empty_value_for_VR` at call 20 and explored for 16 more calls.
4. **A late edit beats no edit.** Runs whose first edit came at call 27 or later (after the warning)
   resolved 9/48, on 6 tasks. pvlib_1160's only pass edited at call 36 of 36. No-edit runs resolve 0%.
5. **Passes commit earlier, within the same task.** The pass median first-edit minute was earlier on 10/13
   flipped tasks for v5 and 11/13 for v2. Pre-edit greps were fewer in passes on 8/13 (v5) and 10/13 (v2).
   **Search-and-read hops do not separate passes from fails.** A hop is a grep for `def`/`class` followed
   by a read. Passes made more hops on 7/13 tasks and fewer on 4/13.
6. **A first-try PASS is not suspicious.** A first verdict of PASS resolved 27/55 (49%). PASS after a
   non-PASS verdict resolved 10/29 (34%). Early submits after a first PASS failed on only 3 flipped tasks
   (pvlib_1707, pydicom_1050, sqlfluff_4151).
7. **Fixes that miss a companion site.** Two tasks: sqlfluff_4151 and marshmallow_1524.
   - sqlfluff_4151: the pass mirrored the whole `lint` pattern, `DeprecatedOption` plus
     `cls=DeprecatedOptionsCommand`. The v5d fail copied only the option and got a first-try PASS on its own
     check. It submitted at call 20 with 16 calls left.
   - marshmallow_1524: the v5e fail fixed 2 of 4 regexes.
8. **Editor waste.** In v5, 85 `NOT_APPLIED: SEARCH text not found` results on 29 tasks, plus 24
   usage/heredoc/multi-match errors. Fails had more editor failures within a task on 6/13 tasks, passes on
   2/13. In v2 (`edit_file`), 16 runs on 12 tasks lost **102 calls** (about 6 per run) to
   `mandatory input parameters` errors. The vLLM parser mangled argument keys when `new_string` held
   regex/backslash text. 7 of those 16 runs still resolved.
9. **Debugging by editing print statements into source never resolved.** 10 runs on 8 tasks across both
   families resolved 0. Five patches shipped with the debug prints. Within a task this separates passes from
   fails on only 2 tasks.

## Candidate harness edits (graded per the STATUS.md convention: hosted size of failure × plausibility × cost)

| # | Grade | Edit | Contrast behind it | Distinct tasks supporting (denominator) | Time per task (gate ≤4.0 min; v5l is 3.93) | Ledger check |
|---|---|---|---|---|---|---|
| 1 | **B** | **Warning-keyed commit rule.** One prompt line keyed to a string the harness puts on every result: "If a tool result contains `budget_warning` and you have made no source edit, your next call is your best edit at the spot you already read; refine it afterwards." In v5l (28 calls) the warning starts at call 18. | Points 2–4. No-edit failures had already seen the spot, hit the call cap with time left, and ignored the warning. A late edit resolves about 1 in 5. Rough upside: if half of the about 10 no-edit-at-cap runs per arm-run converted at 19%, that is +1 solve per 54. It does not clear the noise on one run. | 6/13 traced flipped tasks have a no-edit failure (10 runs). 22/54 tasks have one somewhere (43/216 runs) | **Neutral to slightly lower.** It adds no calls, and these runs already end at the cap. | **Edit earlier** was tried as self-counting (ignored), a 22-call cap (the warning worked, but the cap cut passes) and v5e's summary-keyed "edit now" (not achieved, 3/37). New delivery: the trigger is the harness's own repeated string, not self-counting or a one-time summary, and the cap stays. Mechanism check first: share of no-edit-at-cap runs and first-edit call after the warning. |
| 2 | **C+** | **Companion-site scan in `g4edit.py --check`** (the call already made before submit). For each replaced line, list other occurrences of the removed token that are still unchanged. For each newly used symbol, list its existing uses elsewhere, e.g. `cls=DeprecatedOptionsCommand` at the sibling command. | Point 7: the fail fixed part of a pattern and the pass fixed all of it. | 2/13 (sqlfluff_4151, marshmallow_1524) | About 0. It rides an existing call and adds 1–2 calls only when it fires. | E10 (sibling *localization* scaffold) was rejected. This is fix completeness after the edit, which nothing has tried. v4-cov (check every case) was null, but it was a prompt rule about the check, not a mechanical scan of the patch. |
| 3 | **C+** (v2 lane only) | **Port the heredoc `g4-edit` editor to the budgetaware-v2 fallback**, replacing `edit_file` | Point 8: vLLM argument-key corruption cost about 6 calls per affected v2 run | 12/54 tasks hit it (16/188 runs). Within-task: passes had more of these failures on 4/13 flipped tasks, because they edited more. | **Lower** (saves calls) | v5 already uses the heredoc editor. "Fix malformed edits" was shelved when failures looked like a llama.cpp artifact. This is the hosted vLLM parser, which is a different cause. Matters only if v2 is the fallback we keep. |
| 4 | **C** | **Near-miss auto-apply in `g4edit.py`**: when SEARCH is not found but exactly one window matches after whitespace and escape normalization, apply it and say so | Point 8: `not found` is the main editor failure, and fails have more of them within a task | 6/13 (fails higher) vs 2/13 (passes higher) | **Lower** (about 0.4 calls/run saved) | v5d's unescape fallback is a narrower form of this. Sample the 85 misses first: if they are invented text rather than drift, this does nothing. |
| 5 | **C** | **Debug-print guard in `--check`**: flag `print(`/`DEBUG` lines added to non-test source and offer to strip them | Point 9 | 2/13 within-task. 8/54 tasks hit it (10/404 runs, 0 resolved) | 0 | Not tried. Cheap hygiene, little lift expected. |

Five, not eight. The remaining contrasts were already tried, or the within-task evidence goes against them:

| Contrast considered | Why not a candidate |
|---|---|
| A lookup/"show definition" skill to cut grep→read hops | Within-task, hops do not separate passes from fails (passes made more hops on 7/13 tasks). bf-lookup2 was null (13 vs 14). |
| Treat a first-try PASS as suspect and spend leftover budget on a review | A first PASS resolves *more* often (49% vs 34%). Supported by only 3 tasks. v4-cov and the pre-submit self-check were null or dropped. |
| Trust the compaction summary and stop re-reading | Fails re-read more after compaction on 8/13 tasks in v5 (passes on 5/13). v2 is split: fails 7/13, passes 6/13. v5e cut re-reads 214 → 122 with no solve gain, and its summary rule cost pvlib_1154. |
| No repro scripts before the first edit | Within-task the contrast is real (fails ran more pre-edit scratch scripts on 8/13 tasks, passes on 2/13), but v5i/v5l already state the rule and v5e showed the model ignores it. Reopen only with a mechanical delivery. |
| On REGRESSION, keep a fix when the old test encodes the bug (pvlib_1154). Prefer a backward-compatible fix (marshmallow_1702, warn vs raise) | Two tasks. Already delivered in v5i/v5l (exemption text plus read-the-failing-test on REGRESSION). |
| Notes with every call / thinking 2048 / 6-min cap (v2 screen) | Tried on 2026-10-17: v2-notes 5/20 and think2048 7/20 vs the v2 pair 9/20 and 6/20. fast6 7/54 vs 12/54, with 37 timeouts. |

## Caveats

- 13 traced flipped tasks per family is the whole denominator. The trace contrasts come from v5c/v5d/v5e only,
  older than v5l (28 calls, which puts the warning at call 18, not 26). Candidate 1's numbers will shift
  under v5l.
- "Saw the spot" counts any read whose range overlaps a passing hunk. Reads are 20–100 lines, so this
  overstates how precisely the spot was found.
- The v2 runs use hosted-cap time emulation. Their timeouts show that on hosted speed the clock, not the
  call cap, ends many no-edit runs: 49 of 80 v2 no-edit failures timed out, at a median of 21 calls. That
  is one more reason for candidate 1 to add no calls.
- No test has been run on any candidate. Next rung for #1 is a mechanism check on traces (does the first
  edit land within 2 calls of the first warning?), then a paired full54 against v5l. The LoRA RFT lane is
  untouched.
