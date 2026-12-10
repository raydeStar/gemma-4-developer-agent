# Env-fix pair, 24 Nov 2026 (Claude Fable 5.2)

Owner, 24 Nov, asked "Build and test the env-fix version of our agent?": "Yes, build it". The question's terms
(23 Nov message, [findings](../../../research/public-scan-20261123/FINDINGS.md)): two small stand-in files downloaded,
one paired run on Kaggle within the week's free quota, no upload without a separate yes naming the archive.

## What was built

`submissions/v2-reads60-envfix` = `v2-reads60` plus a one-call skill, `envfix`, run as the first tool call. Archive
`eval/packages/v2-reads60-envfix-20261124/submission.zip`, sha256
`2c3902de68a8eb624332ac5df95032c250f2df1c2dcb8c508644688c95efcd8f`, 7 files. Built and staged by
[`build_and_stage.py`](build_and_stage.py); checked by [`envfix_check.py`](envfix_check.py).

## What this pair can and cannot show

One run, both arms at once, on the 23-task screen panel (swing20 + 3 canaries), Kaggle 4xL4, cap 185 / 190 min, about
6.4 quota-h of the 25.8 left this week.

It can show whether the real model makes the skill call, whether the script works in the real bench, and what one
extra call costs. It cannot show the gain the public notebook claims: no panel repository imports `inline_snapshot`
or `dirty_equals`, and on the scorer grading happens in a separate container. Only hosted runs can show a gain.

In the bench both arms of a task share one Python environment, so the stand-ins the candidate installs are importable
for the anchor too. With no panel test importing them this changes no outcome; it is named here so nobody reads the
pair as an isolated comparison of environments.

## Reading the result (fixed before the run)

The candidate is "fit for a hosted trial" when all four hold:

1. Complete: 23 of 23 episodes in each arm, no infrastructure rows.
2. The call is made: in at least 20 of 23 candidate episodes the first tool call is `run_skill_script` for `envfix`,
   and every such call returns `ENVFIX_DONE` or `ENVFIX_SKIPPED`.
3. No harm: candidate solved minus anchor solved is -2 or better (the screen rule parks a pair at -3 or worse).
4. Time: the candidate's 23-task duration is at most 1.05 times the anchor's in the same session.

A miss on any line is reported as it is. No retry, no edit of the candidate after the result. The upload itself is a
separate decision by the owner, naming the archive; the candidate would need the owner's wall exception, as
v2-reads60 did (it runs in v2's time class, above the 0.95 line, and has finished hosted seven times of seven, with an eighth run pending).

If uploaded, the rule from the findings stands: two hosted runs; both at 11 of 58 or better and it takes the
remaining slots and the final-pick shortlist; otherwise back to v2-reads60.

## Result, 24 Nov 2026 18:55 UTC: NOT FIT (lines 2 and 3 missed)

`raydestar/gemma-envfix-reads60-l4` v1, RUNNING 16:39 UTC, COMPLETE 18:51 UTC, 4.38 quota-h. Output in
`run/out-v1/`; [readout](readout-envfix.json) by [`readout_envfix.py`](readout_envfix.py).

| line | result | |
|---|---|---|
| 1 complete | 23 of 23 episodes per arm, no missing or infrastructure rows | met |
| 2 call made first in 20 of 23 | first call in 9; second call in 5; never in 9 | missed |
| 3 net -2 or better | v2-reads60 12, candidate 9 of the 20 swing tasks; 2 wins, 5 losses, net -3 | missed |
| 4 duration at most 1.05 x | 1.006 (5,723 s against 5,689 s) | met |

Every skill call that was made returned `ENVFIX_DONE` (14 of 14): the script works in the real bench. The model
left the call out in 9 of 23 episodes. Wins: pydicom_1000, pydicom_800. Losses: marshmallow_1810, pvlib_1349,
pvlib_1606, sqlfluff_4834, sqlfluff_2573. The screen rule already in force reads the same pair as PARK (pair 1 at
-3). One pair of 20 tasks is within the noise of this panel (earlier reference arms on it ranged from 9 to 15 solved; readout-grid.json),
so the -3 is not evidence that the skill harms; the rule was fixed beforehand and it is applied as written.

Not uploaded and not queued. No retry of this run and no edit of this candidate.

Correction to "What this pair can and cannot show": the statuses were `ENVFIX_DONE` 14 times and `ENVFIX_SKIPPED`
never, so every episode began without the two libraries. The arms did not share an environment in the way that
paragraph assumed.
