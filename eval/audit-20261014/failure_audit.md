# Failure audit: 31B v4-editguard, exact engine, 54-task held-out panel

Date: 2026-10-14. CPU-only, read-only analysis: no inference, no services, no new tasks.
I used agent traces, result summaries, and the agent's own submitted patches. I did not open
reference patches, hidden tests, or `fastapi_14482`. From the evaluator's `test_output_tail`
the script extracts one boolean (pytest `ConftestImportFailure`) and prints no test text.

- Script: `audit_failures.py`. It reuses `read_arm()`/`trace_counts()` from
  `eval/day-20261013/d-12b/read_results.py`.
- Outputs: `metrics.json` (per-task rows plus aggregates for every arm), `table.md` (generated
  per-task table), and `localization_judgments.json` (my hand labels, with a reason for each).
- Arms read:
  - **31B editguard** (subject): `day-20261013/colab-attempt2-return-v12` + `colab-completion-evidence-v13`
  - **12B editguard**: `evening-20261013/initial-return-v14` + `completion-return-v15` (46 of 54 tasks)
  - **31B repeat screen**: `evening-20261013/repeat-return-v16`, editguard vs repeatguard (12 tasks)

## 0. Headline: 21 of the 54 tasks could not be scored

All 21 marshmallow and sqlfluff rows in the 31B run failed the same way. The evaluator exited
with code 4 because of a `ConftestImportFailure`: the package itself could not be imported
(`No module named 'sqlfluff'` / `'marshmallow'`). This happened even to patches that were
otherwise sensible. The same pattern shows up in **every** exact-engine arm: 12B, repeat-screen
editguard, repeat-screen repeatguard, and locate-guard. No marshmallow or sqlfluff row has ever
passed on the Colab runtime.

The local `eval/heldout/validation-env-v2` gold controls for these same tasks pass (exit 0, two
of two). That environment needed a src-layout fix (`workspace_sitecustomize.py` plus SQLFluff
metadata environments; see `eval/heldout/README.md`). My inference is that the Colab heldout
runtime lacks that fix. Inside the agent's own sandbox, 17 of the 21 tasks also hit
`No module named <pkg>`, so self-checks in those repos ran on a broken import path as well.

**What this does to the scores.** Only 33 tasks are scoreable (pvlib 18, pydicom 15):

| Run | Score on scoreable tasks |
|---|---|
| 31B editguard | 9/33 |
| 12B | 6/33 on the same 33 |
| Repeat screen | 3/6 for each arm |

Every earlier comparison on this panel was therefore made on a 33-task denominator wearing a
54-task coat. It is also a candidate explanation for the "local misled twice" gap: the local
calibration run passed 5 marshmallow/sqlfluff tasks.

## 1. Aggregate counts (31B editguard)

**Measured** means counted directly from the traces and summaries. **Inferred** means my
judgement or a heuristic.

| | Pass (9) | Scoreable non-pass (24) | Unscoreable non-pass (21) |
|---|---|---|---|
| **Ending** | | | |
| Timeout (8 min) | 0 | **12** | 1 |
| Submitted after the 36-call budget was used up | 2 | 4 | 7 |
| Submitted normally | 5 | 8 | 13 |
| Budget exhausted / stopped, no submit (patch auto-extracted) | 2 | 0 | 0 |
| **Localization (inferred, file level)** | | | |
| No source file in patch (measured) | 0 | **6** | 5 |
| Edited plausible area, wrong or incomplete fix | n/a | 18 (8 timed out mid-fix, 10 submitted) | 16 (not scoreable) |
| Edited wrong area | n/a | 0 | 0 |
| **Verification (measured)** | | | |
| Wrote a repro/check script | 8 | 17 | 21 |
| Used verify-fix (all after an edit) | 8 | 13 | 15 |
| Final verify-fix verdict PASS | 5 | **7** | 10 |
| Ran pytest/unittest itself | 0 | 1 (before any edit) | 1 |
| **Efficiency (measured)** | | | |
| Mean calls / mean wall minutes | 24.8 / 6.1 | 27.8 / 7.0 | 32.2 / 4.9 |
| Identical repeated calls | 27 | 92 | 97 |
| Schema-invalid calls (tasks affected) | 16 (2) | 40 (2) | 32 (4) |
| Failed edit_file/write_file calls (tasks affected) | 16 (2) | 55 (10) | 41 (9) |
| Mean largest single observation, chars | 5,774 | 5,813 | 5,571 |
| Mean total observation chars per task | 28.9k | 39.0k | 46.8k |
| Tasks with a prompt above 14,336 tokens | 7 | 23 | 19 |
| Inferred compactions | 14 | 46 | 45 |
| Mean completion tokens per task | 7,553 | 8,826 | 8,958 |
| Model-side seconds vs tool-execution seconds | 2,832 / 132 | 8,856 / 126 | 5,625 / 81 |
| Share of model time in steps with ≥2,000 completion tokens | 7.6% | 23.3% | n/a |

Notes:

- **Compaction (inferred).** A compaction is counted when `prompt_tokens` drops by ≥1,500
  between consecutive LLM calls. Under that rule, 50 of 54 tasks compact at least once, at a
  median of call 12. Of the 216 identical repeats, 178 (82%) come after the first compaction,
  while only 57% of all calls do. The agent re-reads and re-greps what it lost.
- **Time (measured timestamps).** Tool execution is about 2% of wall time; model turns are
  about 98%. A linear fit over 31B steps gives about 2–3 s per call plus about 30–37 s per
  1,000 completion tokens. The engine ran tasks concurrently, so this includes queueing. Prompt
  caching reports 0 cached tokens on every call.
- **Comparison arms, scoreable tasks only:**
  - **12B (35 scoreable):** 15 of 29 non-passes never put a source file in the patch; 12 hit
    the call budget; 11 timed out. It had 0 schema-invalid calls but about 17.4k completion
    tokens per task, and 52% of model time went to steps with ≥2,000 tokens.
  - **Repeat screen (6 scoreable per arm):** 3/6 for both editguard and repeatguard, too small
    to rank. Repeats on scoreable tasks were 11 (editguard) vs 21 (repeatguard).

## 2. Per-task table (31B editguard)

Column key:

- **repro:** a scratch/check file was written.
- **verify-fix verdicts:** in order; P=PASS, F=FAIL, W=WEAK, R=REGRESSION, U=unparsed.
- **rep:** identical repeated calls. **inval:** schema-invalid calls.
- **heavy-think s:** seconds spent in steps with ≥2,000 completion tokens.
- **localization:** my inferred label. Reasons are in `localization_judgments.json`.

| task | outcome | scored? | ending | localization (inferred) | repro | verify-fix verdicts | tests run | calls | min | rep | inval | fail edit | max obs | compactions | heavy-think s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pvlib_1213 | FAIL_TIMEOUT | yes | timeout | plausible_area | Y | W | - | 14 | 8.19 | 2 | 0 | 2 | 5527 | 1 | 69 |
| pvlib_1218 | FAIL_TIMEOUT | yes | timeout | plausible_area | - | - | - | 33 | 8.28 | 2 | 0 | 1 | 6714 | 2 | 197 |
| pvlib_1606 | FAIL_TIMEOUT | yes | timeout | plausible_area | Y | - | - | 11 | 8.19 | 1 | 0 | 0 | 5261 | 1 | 257 |
| pvlib_1707 | FAIL_TIMEOUT | yes | timeout | never_edited | - | - | - | 13 | 8.1 | 1 | 0 | 0 | 3420 | 1 | 147 |
| pvlib_1737 | FAIL_TIMEOUT | yes | timeout | plausible_area | Y | U | - | 19 | 8.22 | 1 | 0 | 0 | 10196 | 3 | 209 |
| pvlib_1738 | FAIL_TIMEOUT | yes | timeout | never_edited | - | - | - | 14 | 8.09 | 0 | 0 | 0 | 6714 | 2 | 260 |
| pvlib_1782 | FAIL_TIMEOUT | yes | timeout | plausible_area | Y | - | - | 52 | 8.22 | 29 | 28 | 28 | 6111 | 2 | 0 |
| pydicom_816 | FAIL_TIMEOUT | yes | timeout | plausible_area | Y | F | - | 35 | 8.15 | 1 | 0 | 0 | 3470 | 2 | 164 |
| pydicom_933 | FAIL_TIMEOUT | yes | timeout | never_edited | - | - | - | 42 | 8.07 | 13 | 12 | 12 | 5482 | 2 | 100 |
| pydicom_938 | FAIL_TIMEOUT | yes | timeout | never_edited | Y | - | Y | 38 | 8.15 | 2 | 0 | 1 | 10301 | 2 | 0 |
| pydicom_958 | FAIL_TIMEOUT | yes | timeout | plausible_area | Y | F | - | 23 | 8.15 | 0 | 0 | 0 | 6642 | 3 | 72 |
| pydicom_996 | FAIL_TIMEOUT | yes | timeout | plausible_area | - | - | - | 32 | 8.16 | 3 | 0 | 0 | 5352 | 2 | 225 |
| pvlib_1140 | FAIL | yes | submitted_after_call_budget_exhausted | plausible_area | Y | F,F | - | 37 | 7.29 | 4 | 0 | 0 | 6109 | 3 | 0 |
| pvlib_1160 | FAIL | yes | submitted_after_call_budget_exhausted | never_edited | Y | - | - | 38 | 6.14 | 1 | 0 | 0 | 4298 | 2 | 0 |
| pvlib_1653 | FAIL | yes | submitted | plausible_area | Y | P | - | 7 | 5.19 | 0 | 0 | 0 | 4364 | 1 | 158 |
| pvlib_1832 | FAIL | yes | submitted_after_call_budget_exhausted | plausible_area | - | - | - | 38 | 7.49 | 6 | 0 | 7 | 5795 | 2 | 102 |
| pvlib_1852 | FAIL | yes | submitted | plausible_area | Y | P | - | 29 | 5.56 | 0 | 0 | 0 | 6969 | 3 | 0 |
| pydicom_1033 | FAIL | yes | submitted | plausible_area | Y | F | - | 38 | 8.2 | 5 | 0 | 1 | 5856 | 2 | 0 |
| pydicom_1050 | FAIL | yes | submitted | plausible_area | Y | W,P | - | 27 | 5.69 | 6 | 0 | 0 | 6289 | 3 | 0 |
| pydicom_1139 | FAIL | yes | submitted | plausible_area | Y | W,W,W,P | - | 29 | 5.73 | 8 | 0 | 0 | 5471 | 2 | 0 |
| pydicom_793 | FAIL | yes | submitted | plausible_area | Y | R,P | - | 30 | 7.24 | 3 | 0 | 0 | 6097 | 2 | 99 |
| pydicom_900 | FAIL | yes | submitted | plausible_area | Y | P | - | 19 | 4.3 | 1 | 0 | 1 | 1992 | 1 | 0 |
| pydicom_901 | FAIL | yes | submitted | plausible_area | Y | P | - | 12 | 2.92 | 1 | 0 | 1 | 4655 | 0 | 0 |
| pydicom_965 | FAIL | yes | submitted_after_call_budget_exhausted | never_edited | - | - | - | 38 | 4.61 | 2 | 0 | 1 | 6429 | 2 | 0 |
| pvlib_1154 | PASS | yes | call_budget_exhausted | n/a (pass) | Y | F,R | - | 36 | 8.31 | 14 | 15 | 15 | 6259 | 1 | 0 |
| pvlib_1165 | PASS | yes | submitted_after_call_budget_exhausted | n/a (pass) | Y | F | - | 37 | 6.85 | 1 | 0 | 0 | 7548 | 2 | 0 |
| pvlib_1193 | PASS | yes | stopped_without_submit | n/a (pass) | Y | F,F | - | 18 | 8.23 | 1 | 0 | 0 | 5664 | 2 | 0 |
| pvlib_1224 | PASS | yes | submitted | n/a (pass) | Y | P | - | 7 | 1.81 | 0 | 0 | 0 | 5732 | 0 | 0 |
| pvlib_1349 | PASS | yes | submitted | n/a (pass) | Y | W,P | - | 19 | 5.35 | 3 | 0 | 0 | 8285 | 3 | 0 |
| pvlib_1589 | PASS | yes | submitted | n/a (pass) | Y | P | - | 19 | 5.19 | 1 | 0 | 0 | 1611 | 1 | 75 |
| pydicom_1000 | PASS | yes | submitted_after_call_budget_exhausted | n/a (pass) | - | - | - | 38 | 7.22 | 3 | 1 | 1 | 6094 | 2 | 0 |
| pydicom_1413 | PASS | yes | submitted | n/a (pass) | Y | P | - | 37 | 6.88 | 3 | 0 | 0 | 5831 | 2 | 0 |
| pydicom_800 | PASS | yes | submitted | n/a (pass) | Y | F,P | - | 12 | 5.17 | 1 | 0 | 0 | 4943 | 1 | 140 |
| marshmallow_1524 | FAIL_TIMEOUT | NO (eval import) | timeout | plausible_area | Y | F | - | 55 | 8.17 | 25 | 25 | 25 | 1582 | 2 | 0 |
| marshmallow_1702 | FAIL | NO (eval import) | submitted | plausible_area | Y | F,P | Y | 26 | 5.16 | 2 | 0 | 0 | 5759 | 2 | 0 |
| marshmallow_1810 | FAIL | NO (eval import) | submitted_after_call_budget_exhausted | never_edited | Y | - | - | 40 | 6.95 | 8 | 0 | 3 | 6106 | 2 | 0 |
| sqlfluff_2419 | FAIL | NO (eval import) | submitted | plausible_area | Y | F,P | - | 16 | 2.06 | 1 | 0 | 0 | 6314 | 1 | 0 |
| sqlfluff_2509 | FAIL | NO (eval import) | submitted | plausible_area | Y | - | - | 36 | 4.25 | 1 | 0 | 0 | 5805 | 2 | 0 |
| sqlfluff_2573 | FAIL | NO (eval import) | submitted_after_call_budget_exhausted | plausible_area | Y | F,F | - | 38 | 7.88 | 5 | 0 | 0 | 5431 | 4 | 104 |
| sqlfluff_2625 | FAIL | NO (eval import) | submitted | plausible_area | Y | F,P | - | 32 | 5.15 | 3 | 0 | 1 | 5505 | 2 | 56 |
| sqlfluff_2641 | FAIL | NO (eval import) | submitted_after_call_budget_exhausted | never_edited | Y | - | - | 37 | 5.03 | 4 | 0 | 0 | 7511 | 3 | 0 |
| sqlfluff_2998 | FAIL | NO (eval import) | submitted | plausible_area | Y | F,F,F | - | 35 | 6.48 | 4 | 0 | 0 | 6183 | 2 | 115 |
| sqlfluff_3354 | FAIL | NO (eval import) | submitted | plausible_area | Y | F,P | - | 35 | 5.64 | 9 | 0 | 0 | 6370 | 3 | 0 |
| sqlfluff_3411 | FAIL | NO (eval import) | submitted | plausible_area | Y | F,P | - | 17 | 1.98 | 1 | 0 | 0 | 5772 | 1 | 0 |
| sqlfluff_3435 | FAIL | NO (eval import) | submitted | plausible_area | Y | F | - | 38 | 5.75 | 6 | 0 | 1 | 6157 | 3 | 56 |
| sqlfluff_4041 | FAIL | NO (eval import) | submitted | plausible_area | Y | F,F,U,P | - | 28 | 4.18 | 2 | 1 | 0 | 5760 | 2 | 0 |
| sqlfluff_4051 | FAIL | NO (eval import) | submitted | plausible_area | Y | F,P | - | 28 | 4.89 | 1 | 0 | 1 | 2512 | 2 | 76 |
| sqlfluff_4151 | FAIL | NO (eval import) | submitted | plausible_area | Y | W,P | - | 13 | 1.41 | 1 | 0 | 0 | 3283 | 0 | 0 |
| sqlfluff_4753 | FAIL | NO (eval import) | submitted | plausible_area | Y | F,P | - | 19 | 1.38 | 2 | 0 | 0 | 4854 | 0 | 0 |
| sqlfluff_4778 | FAIL | NO (eval import) | submitted_after_call_budget_exhausted | never_edited | Y | - | - | 43 | 4.68 | 6 | 5 | 6 | 7880 | 3 | 0 |
| sqlfluff_4834 | FAIL | NO (eval import) | submitted | plausible_area | Y | F,W,U,W,W,P | - | 26 | 5.44 | 4 | 1 | 0 | 5529 | 2 | 156 |
| sqlfluff_4997 | FAIL | NO (eval import) | submitted_after_call_budget_exhausted | plausible_area | Y | F,F | - | 37 | 7.29 | 8 | 0 | 1 | 6845 | 4 | 142 |
| sqlfluff_5074 | FAIL | NO (eval import) | submitted_after_call_budget_exhausted | never_edited | Y | - | - | 39 | 4.15 | 1 | 0 | 1 | 5458 | 2 | 0 |
| sqlfluff_5206 | FAIL | NO (eval import) | submitted_after_call_budget_exhausted | never_edited | Y | - | - | 38 | 4.54 | 3 | 0 | 2 | 6366 | 3 | 0 |

## 3. Failure mechanisms, largest first

**1. Evaluator cannot import marshmallow/sqlfluff on the Colab runtime.**
- Size: 21 of 54 tasks (39% of the panel), in every exact-engine arm. Measured.
- Fix: this is not an agent change. Port the validation-env-v2 src-layout and metadata fix into
  the Colab heldout runtime. Then re-run gold and empty controls *on Colab* before the next
  exact-engine screen. Until that is done, report results as N/33.

**2. Wall-clock timeouts driven by decode time.**
- Size: 12 of 24 scoreable non-passes; 13 of 54 overall.
- Measured:
  - Every timeout spent about 7 of its 8 minutes in model turns; tools took about 0.
  - 6 of the 12 scoreable timeouts made only 11–23 calls, at roughly 30 s per turn.
  - 31% of timeout model time went to single steps of ≥2,000 completion tokens. One step hit
    the 8,192-token cap (pydicom_996), and its final message is a raw, unclosed tool call.
  - 4 timeouts never edited source. 8 had a source edit that was auto-extracted and failed.
  - 3 timeouts were edit loops instead (see mechanism 4).
- Inferred: the 31B model's thinking length, not tools or test runtime, sets the clock.
- Structural change: a time-aware controller.
  - Cap completion tokens per turn well below 8,192.
  - Force the first source edit by about 50% of the time budget.
  - At about T−90 s, force verify/submit of the current diff.
  - Separately: prompt-prefix caching reads 0 cached tokens and costs about 2–3 s per call.
    Worth checking.

**3. Plausible-area edits with false self-verification (wrong fix submitted).**
- Size: 10 of 24 scoreable non-passes. In 7 of those the final verify-fix verdict was PASS.
- Measured:
  - Among scoreable tasks with a final PASS verdict, 5 of 12 resolved. Without one, 4 of 21.
  - The agent itself ran the repository's own tests in only 1 of 33 scoreable tasks, and never
    after an edit.
  - Several misses are feature or rename requests (pvlib_1852, pvlib_1832, pvlib_1218,
    pydicom_1139) where the hidden tests likely exercise API surface the check script never
    touched. That last point is inferred.
- Structural change:
  - Make verify-fix run the existing test module(s) for each edited file, by name convention,
    on the edited tree, and report failures.
  - For "add/rename parameter" issues, require a checklist pass: keep backward compatibility,
    update every call site, update docstrings.
  - Treat check-script PASS as necessary, not sufficient.

**4. Edit mechanics: malformed edit/write loops and "fix claimed, never applied".**
- Size: 11 non-passes had no source file in the patch (6 scoreable). 6 tasks had ≥5 failed
  edit/write calls (88 schema-invalid calls in total, mostly in 4 tasks).
- Measured:
  - pvlib_1782 made 28 failed calls, marshmallow_1524 made 25 (`filepath` swallowed into
    `content`), and pydicom_933 made 12. All three timed out.
  - In pydicom_965, marshmallow_1810, sqlfluff_2641, sqlfluff_4778 and sqlfluff_5206, the
    final message describes a source fix that is absent from the patch. That is measured from
    the patch file list against the final text.
- Structural change:
  - A harness-side `submit_patch` guard that rejects or warns when the diff has no non-scratch
    source file.
  - After two consecutive failed edit calls, switch mechanism (whole-function write_file or a
    `python - <<EOF` edit) instead of retrying the same malformed call.
  - The current editguard prompt rule did not stop these loops.

**5. Compaction amnesia (contributes to 2 and 4; smaller on its own).**
- Size: compaction is near-universal (50 of 54 tasks, about 2 per task, first at about call 12).
  Repeats are over-represented after compaction: 82% of repeats against 57% of calls.
  Measured, but the counting rule is a heuristic.
- Passes compact too (8 of 9), so this is not a discriminator. It wastes about 4 calls per
  task, not whole tasks.
- Structural change: smaller default read windows. Most largest observations are 5–6k-character
  file reads; total observations of 30–47k characters per task cross 14,336 tokens. Also a
  short persistent "working notes" message (paths, line numbers, hypothesis, edit status) that
  survives compaction. Repeatguard did not reduce repeats on the 6 scoreable pairs (21 vs 11).

## 4. Limits

- Small denominators: 33 scoreable tasks, one run each; the repeat screen has 6 scoreable pairs.
  Mechanism counts overlap (one task can be a timeout and an edit loop at once). They are
  descriptive, not causal.
- Localization is my judgement at file level, from issue text and the agent's own exploration.
  "Plausible area" does not mean the right function, and "wrong area: 0" means only that no
  edited file was implausible. A function-level judgement would need the reference patches,
  which are off limits.
- The compaction count is inferred from prompt-token drops (≥1,500). The trace has no explicit
  compaction event.
- Model seconds are wall-clock gaps between events under concurrent task execution, so they
  include queueing.
- The evaluator import-failure label comes from a single regex on evaluator output plus the
  gold controls in `validation-env-v2`. I did not inspect the Colab runtime itself.
