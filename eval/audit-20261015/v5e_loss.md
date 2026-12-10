# v5e-early vs v5d-heredit2: loss audit (2026-10-15)

CPU-only, read-only. Evidence is the paired full54 on a Colab A100 (Kaggle `raydestar/gemma-colab-bench` v29).
The 108 traces were downloaded to `eval/dev-loop/full54-v5e-vs-v5d-20261015/return/working/full54/groups/*/results/*/traces/`.
The script is `eval/audit-20261015/audit_v5e.py` (`python -I audit_v5e.py [metrics.json]`). It reuses `analyse_trace()`
from `audit_v5c.py`, so compaction, re-read and malformed-call counts are defined the same way as in the v5c audit.
It reads agent traces, agent patches and the resolved flags. It does not read `test_output_tail`, reference patches or hidden tests.

**Headline.** v5d solved 17/54 and v5e solved 13/54. All 4 discordant tasks went v5d's way (0 wins, 4 losses).
On a sign test that is p = 0.125 two-sided (0.0625 one-sided), so the denominator is small and none of the
mechanisms below is significant on its own. Mean calls (27.44 vs 27.44) and mean minutes (4.98 vs 4.95) are
the same in both arms.

"Measured" below means counted from traces. "Inferred" means my reading of trace text, not a test.

## 1. Did v5e achieve the intended mechanisms? (measured)

| Mechanism | v5d | v5e | Verdict |
|---|---|---|---|
| First call is the editor install | 4/54 | 40/54 | Achieved. Installs: 54 → 53. Runs installing more than once: 3 → 0. Costs no extra calls. |
| Whole-file `read_file` calls (runs with any) | 134 (43 runs) | 73 (27 runs) | Partly achieved, about -46%. Total reads went 621 → 567 and repeated reads 293 → 165. sqlfluff_3435 still did 10 whole-file reads. |
| Re-reads after compaction | 214 | 122 | Reduced. Compactions also fell (108 → 91; 53 → 47 runs). Reads and searches after compaction: 511/915 calls → 416/803 (56% → 52%). |
| "Edit now" after a summary | 5/39 runs that compacted before their first edit made an edit within 3 calls | 3/37 | Not achieved. |
| No check/repro script before the first edit | 83 writes in 35 runs | 86 writes in 34 runs | Not achieved; the rule was ignored. |
| First-edit call index (median / mean) | 18.5 / 18.8 | 20 / 19.9 | Not earlier. Time to first edit: median 167 s vs 165 s. Runs not editing by call 12: 39 vs 39. |
| First-edit bins (≤5 / 6-10 / 11-20 / >20 / none) | 5/7/13/19/10 | 2/8/13/22/9 | No shift. |
| Runs with no source edit | 10 | 9 | No change. |
| Malformed verify-fix calls | 5 | 2 | Small improvement from the plain-values wording. |
| Editor NOT_APPLIED edits (runs) | 19 (12) | 30 (16) | Worse. I do not trace this to a prompt change (marshmallow_1524 accounts for 3). |
| `NO_CHANGES` verdicts (verify-fix run before any source edit) | 0 | 5 (3 runs) | New in v5e. The agent used verify-fix as a repro tool. |
| Termination (submitted / budget / timeout) | 24/24/5 | 26/25/3 | Same within noise. |

In short, the read-economy changes (ranged reads, fewer post-compaction re-reads, install first, plain-value
call) took effect. The changes meant to move the first edit earlier (summary → edit now; no pre-edit check)
did not.

## 2. The four lost tasks (step by step)

**pvlib_1154 (reindl NaN at GHI = 0).** This is the clearest loss caused by the prompt (inferred).
- Both arms made the same correct edit: `np.divide(..., out=zeros, where=ghi!=0)`.
- Both got `REGRESSION`: the old `test_reindl` asserts `nan`.
- v5d read the test and decided the test encoded the bug. It submitted, citing the problem statement's explicit "should give zero". Solved in 10 calls.
- v5e compacted at about call 18, before it had decided. Afterwards it quoted the *summary* paraphrase as "the problem statement says … the context suggested 0.0". It treated the old test as binding ("modifying tests is prohibited") and changed the fix to `out=np.full_like(HB, np.nan)` so `nan` came back. It then rewrote `check_issue.py` to assert only that the RuntimeWarning was gone, got `PASS`, and submitted a fix that keeps the bug.
- The verify-fix advice text carried the exemption ("unless the issue explicitly asks to change that behavior") in both arms. v5d's system prompt also stated it ("unless the problem statement explicitly asks for that behavior change"). v5e's collapsed list removed it, and the summary rule told the agent to trust the paraphrase.

**pvlib_1193 (ModelChain Arrays TypeError).** v5e never edited (inferred cause: model variance, not a v5e instruction).
- v5d's first call wrote the issue's reproducer verbatim, then searched, edited at call 21, and kept the edit. It went 7×FAIL on its own check and still resolved.
- v5e installed first and located the bug correctly by call 18. Its own reasoning names `_prepare_temperature` zipping a dict. Compaction followed at call 20. It then spent calls 20-35 writing 8 hand-rolled checks and running 6 of them, fighting `ModelChain` construction errors without ever editing. It submitted a patch containing only `check_issue.py`.
- This breaks three v5e rules at once: edit by call 12, no check before the first edit, and edit now after a summary. The new wording did not prevent the failure. I see no sign that it caused it.

**marshmallow_1524 (`$` → `\Z`).** An editor-escaping spiral, then self-inflicted reverts (inferred: stochastic, not a v5e instruction).
- v5d made three clean edits (URL, USER_REGEX, DOMAIN_REGEX). It went WEAK → MALFORMED → PASS in 15 calls.
- v5e had 2 NOT_APPLIED edits first. Its heredoc then wrote `\\Z` into raw strings, which broke existing tests. Its check also had an `ImportError` (`from marshmallow import Email`), so the first verdict was `FAIL` on both counts.
- FAIL advice is only "inspect repo_trace, try a materially different repair". v5d's prompt also said to fix `check_issue.py` when the error comes from it; v5e dropped that. v5e spent about 10 calls diagnosing backslashes (`cat | sed`).
- On `WEAK` it ran `git checkout src/marshmallow/validate.py` to inspect the original, which wiped its edits. Its next verify gave `NO_CHANGES`, and a partial re-edit hit the budget at 36 calls.
- The final patch fixes 2 of 4 regexes, misses URL, and includes the scratch file `check_url.py`.

**pydicom_1050 (LUT descriptor with `value=None`).** Same location, narrower fix (inferred: stochastic fix choice).
- v5d read the whole file and edited at call 19. It got FAIL, re-checked, and wrote the problem statement's own suggestion, widened to `try/except (TypeError, IndexError)`. PASS. Solved.
- v5e edited at call 16 with `if value is not None and …`. It got PASS on the first verify and submitted after 19 calls (1.7 min).
- Both PASSes are on the agent's own check, so the hidden test evidently needs more than the `None` guard. I did not look at that test. v5e was not rushed in the "wrong location" sense; it chose a narrower guard than the suggested `except`.

Against the hypotheses in the brief:
- **Rushed wrong edit location:** no, in all four.
- **Skipped verification:** no. pvlib_1193 never had an edit to verify.
- **Misused the summary rule:** plausibly in pvlib_1154 (trusted a paraphrase over the original statement). It was ignored in pvlib_1193.
- **Install-first wasted a call:** no (one call in every run, and the same call count overall).
- **Shorter verdict guidance:** pvlib_1154 (REGRESSION) and, weakly, marshmallow_1524 (FAIL caused by the check).

## 3. Verdict reactions across all tasks (measured)

Verdicts, v5d → v5e:
- PASS 22 → 23
- FAIL 26 → 26
- REGRESSION 9 → 5
- WEAK 5 → 5
- UNVERIFIED_TESTS 2 → 5
- NO_CHANGES 0 → 5
- MALFORMED 5 → 2

Verify calls went 70 → 72, and runs that verified went 38 → 40. The last verdict was PASS in 22 runs (v5d) and 23 (v5e).

- **FAIL.** Reactions were essentially the same in both arms. The agent rewrote the check only in 19/26 (v5d) and 19/26 (v5e) cases, and changed source in 3/26 and 3/26 (v5e: src+check). Classified by where the edited-code run died, check-side FAILs were 10 vs 12. Check-side FAILs fixed by a check rewrite were 5 vs 9; source-side FAILs answered only with a check rewrite were 14 vs 10. Removing the FAIL bullet did not change behaviour measurably. Both arms already answer most FAILs by rewriting the check.
- **WEAK.** Every case except one (v5d pydicom_1033 submitted on WEAK) was followed by a check rewrite and a reverify, in both arms. No change.
- **REGRESSION.** v5d: 4 source edits, 4 "investigate then submit despite REGRESSION" (2 solved: pvlib_1154, pvlib_1165), 1 check rewrite. v5e: 2 source edits, 2 investigate-then-submit, 1 immediate submit. The only case where a correct behaviour change was reverted to satisfy an old test is v5e pvlib_1154 (n = 1).
- **NO_CHANGES** (new in v5e). Every case came from calling verify-fix before any source edit, as a repro tool (sqlfluff_2625 ×3, sqlfluff_3435) or after an accidental `git checkout` (marshmallow_1524). The agent then followed the advice and reverified. That cost about 5 calls, none of them on a task v5d solved apart from marshmallow.
- **UNVERIFIED_TESTS.** This rose from 2 to 5 in 3 sqlfluff runs. It is mostly test-environment noise; sqlfluff_2419 was solved anyway.

## 4. Conclusion

**Most plausible cause of the regression (inferred, n is tiny).** The 4-0 swing sits within paired noise (p = 0.125). Two of the four losses (pvlib_1193, pydicom_1050) show no mechanism attributable to v5e's wording.
- The one loss I can tie to a v5e change is pvlib_1154. It reverted a correct behaviour change after REGRESSION. The likely cause is the **collapsed verdict list**, which removed the system-prompt-level "unless the problem statement explicitly asks for that behavior change" carve-out. The **"trust the summary"** rule plausibly compounded it, because the agent reasoned from a softened paraphrase of the problem statement.
- marshmallow_1524 may have been nudged by the same collapse: the "if the error comes from check_issue.py, fix the check" branch disappeared. But its main failure was regex escaping plus a self-inflicted `git checkout`.

**Harmless or beneficial (measured), worth keeping:**
- Install-first: 0 duplicate installs and no call cost.
- Always-ranged reads with ~80 lines around a grep hit: whole-file reads -46% and repeated reads -44%.
- Plain-values verify-fix call: malformed calls 5 → 2.
- The one-sentence ending: no observable effect either way.

**Ineffective (measured), so drop or rethink:**
- The "no check before first edit" restatement: pre-edit check writes 83 → 86.
- "Summary → edit now": edits soon after compaction 5 → 3, and the first edit was no earlier. It also carries the pvlib_1154 risk.

**Recommendation (inferred).** A v5f would be v5e with the per-verdict list restored verbatim from v5d, especially REGRESSION's problem-statement carve-out and FAIL's check-side branch. The summary rule would be removed, or reworded to "trust the summary for file locations, but re-read the original problem statement before reversing a behaviour change".
- Keep install-first, ranged reads and the plain-value call.
- Leave `git checkout` of edited files out of the agent's diagnostic toolkit; a "never `git checkout` an edited source file" line is cheap.
- That candidate needs its own paired run. This audit does not show that any v5e change caused more than one loss.
