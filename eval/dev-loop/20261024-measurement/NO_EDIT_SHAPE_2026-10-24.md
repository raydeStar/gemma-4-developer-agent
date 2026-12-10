# Why v2 ends with no edit on tasks it can solve (trace study, 2026-10-24, CPU only)

`dither.py` → `dither-rows.json`.

**Data.**
- 100 task-runs: 5 v2 full54 runs with local traces, on the 20 tasks v2 has solved at least once.
- "Right file" means a non-test file edited by any of **our own** resolved runs for that task. No gold patches or hidden tests were used.
- Outcome: 65 solved, 11 failed with a source patch, **24 failed with no source edit**.

## Finding 1: localization is not the problem

| | First touch of the right file (median call) | Runs that never touched it |
|---|---|---|
| Solved | 1 | 0 |
| Failed with patch | 2 | 0 |
| **No edit** | **2** | **0** |

Every no-edit run on a solvable task had the right file in hand by about call 2. Locator tools and search hints address a problem these runs don't have. That fits the locator skill's −2.

## Finding 2: no-edit runs are not a different behaviour, just longer

Calls between first touching the right file and the first edit (or the end of the run):

| | Read right file | Search | Read other files | Run/probe | Calls in this phase |
|---|---|---|---|---|---|
| Solved (until their edit) | 39% | 35% | 15% | 11% | **11.8 per run** (median 10) |
| No edit (found by call 14) | 36% | 32% | 14% | 11% | **21.6 per run** |

The mix of activity is the same; there is no special "dithering" mode. The same exploration process sometimes converges in about 10 calls and sometimes doesn't converge before a budget runs out. On the same task, solved and failed runs differ in trajectory length, not in kind (12 tasks have both outcomes).

## Finding 3: two budget shapes, about half each

1. **Out of calls** (call cap, about half; e.g. pvlib_1165 ×4, pydicom_965 ×4, pydicom_1050, pvlib_1154, sqlfluff_4151).
   - These runs spend 23–32 calls exploring.
   - Solved runs of the same tasks needed 12–24 exploration calls before editing, at the edge of v2's 28.
   - **v2-c32 addresses exactly this shape.** It won pvlib_1165 in r2.
2. **Out of time** (time cap, about half; e.g. pvlib_1606 ×3, pvlib_1707, pvlib_1349, pydicom_1000, sqlfluff_4834).
   - Only 10–26 calls get made before the clock runs out.
   - **40–65% of the run's time goes to long-thinking calls** (>1000 completion tokens), against a median 19% in solved runs.
   - Extra calls cannot help these runs.
   - Shorter thinking has lost before (think2048 −2; the 6-min cap + think2048 −5). The deliberation seems to be doing work.

Compactions don't separate the groups (median 1 in each).

## What follows for strategy

- **No new "behaviour" lever is indicated.** Prompt rules against reading or prototyping have lost, consistent with the behaviour being normal exploration of uncertain length.
- **The right levers are budgets.**
  - The **call budget** serves shape 1; c32 is under test.
  - The **per-task time budget** serves shape 2. On the hosted scorer it is bounded by the 12 h wall, so it can only be bought:
    - with savings elsewhere (tidy-style trims, about 5%);
    - or by **measuring the real hosted wall margin with uploads.** A timeout costs only that day's slot, since final picks come from completed runs. If the c32 upload finishes, try c32 at a 9-min cap. Elasticity of ~0.1 solve per 1% of time suggests about +1 if it fits. The bench can screen the solve effect of a longer cap; only an upload can measure the wall.
- **Settle c32 first** with the swing16 sequential plan (`MEASUREMENT_PLAN_2026-10-24.md`). Stack a time change only on whichever arm survives.
