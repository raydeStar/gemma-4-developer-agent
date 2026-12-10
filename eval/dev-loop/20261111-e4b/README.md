# E4B small-model baseline, staged 11 Nov 2026 (Claude Fable 5.2)

Built and CPU-checked; **pushed 11 Nov 18:18 UTC** on the week's expiring quota (owner: "Yes, run E4B now"). Plan: [PLAN_2026-11-09.md](../../../research/plan-20261109/PLAN_2026-11-09.md) section 5 (owner, 9 Nov: "Approved."). The $10,000 small-model prize goes to the best private score with E2B or E4B, and the entry must be one of the team's two final picks.

## The run

One Kaggle 4×L4 session, two arms at once, on the same 23-task panel as the grid runs.

| Arm | What it is | Archive |
|---|---|---|
| `e4b-v2r-c28` | v2-reads60 with the model line changed to `gemma-4-e4b-it-qat-w4a16-ct` | `21f15ebe…` |
| `e4b-v2r-c60` | the same, with 60 tool calls | `45217d3f…` |

- **Folder and kernel:** `run/`, `raydestar/gemma-e4b-base-l4`. The kernel is the reviewed 23-task screen kernel with its first line and `MODEL_HANDLE` changed.
- **Why this panel:** it holds the tasks 31B solves sometimes or always, which are the ones a small model is most likely to solve. The other 31 development tasks are ones 31B almost never solves.
- **Cost:** not known, because E4B's speed on this bench is unmeasured. At most about 5.5 quota-hours (cap 160 min, lowered from 185 on 11 Nov to fit the 5.93 quota-hours left that week; a quota-killed session saves nothing, a cap cutoff keeps every finished row); likely 2.5–5.
- **When:** first planned after grid runs 1–4; run instead on 11 Nov on quota that would otherwise expire.

## Checks (CPU only)

[`e4b_check.py`](e4b_check.py): **20/20** (run `cpu-check-20261110T172153`; again 20/20 with the 160-min cap, `cpu-check-20261111T111459`).
- Files (11): each bundle is v2-reads60 with only the intended lines changed; packages match; the dataset matches the reviewed screen except for the arms, the model handle, the label and the cap; the kernel differs in two lines.
- Harness in WSL with the scripted fake model (9): both bundles are admitted under the E4B model name, every request names that model, the 28 and 60 call caps execute, and all other request settings equal v2-reads60's.

**What no CPU check can show:** that vLLM serves E4B on 4×L4 through this bench. We have never run E4B. A failure there would show within minutes of the server start. It would be recorded as an infrastructure outcome and not retried automatically.

## Launch

As in the [grid runbook](../20261109-grid/README.md), with this folder's `run/dataset` and `run/kernel`. Fetch into `run/out-v1`. Then:

`python -I eval/dev-loop/20261111-e4b/readout_e4b.py <run root>`

## Readout (fixed 11 Nov, before the run): descriptive, no label

The baseline answers three questions:
1. **Speed:** seconds per model turn and summed duration, against 31B's on the same panel.
2. **How it fails:** episodes with no source edit, time-cap hits, episodes that hit the call cap.
3. **What it solves:** solves of 23 per arm, and which tasks.

For scale: 31B v2-class arms solve 9–15 of this panel (mean 11.8) and average about 8.5 of 58 hosted. The small-model board's top was 0.12 (7 of 58) on 8 Nov, with fifteen teams at 0.10. Two arms on 23 tasks cannot rank the arms against each other.

Whether to spend more on E4B after this is the owner's call, because an E4B entry takes one of the two final picks.

## Result (kernel v1, 11 Nov 18:18–19:12 UTC): complete, 46 of 46 episodes

[`readout-e4b.json`](readout-e4b.json); outputs in `run/out-v1/`. vLLM served E4B on 4×L4 (ready in 290 s). Kernel time 52.8 min; quota 24.07 → 25.83 h used (1.76 quota-hours).

| Arm | No edit | Solved | Minutes | Time-cap hits | Call-cap hits | First edit (call) | Turns | s / turn | Tokens / turn |
|---|---|---|---|---|---|---|---|---|---|
| `e4b-v2r-c28` | 1 | **7** | 38.1 | 0 | 1 | 4.0 | 312 | 7.3 | 436 |
| `e4b-v2r-c60` | 3 | **4** | 36.5 | 0 | 0 | 4.5 | 277 | 7.9 | 465 |
| 31B, six reference arms | 4–12 | 9–15 | 113–123 | 5–10 | 4–7 | 7–11 | 521–635 | 11.2–13.7 | 270–321 |

1. **Speed.** About 1.6× faster per model turn than 31B, and about half as many turns (12–14 per episode against 23–28), so each arm took a third of 31B's time. The hosted time limit will not bind.
2. **How it fails.** It almost always edits, and early (call 4). It never reaches the time limit: it stops after about 13 turns. In 3 of 46 episodes its own edit left a syntax error that stopped the tests from importing (`pvlib_1160` in both arms, `sqlfluff_5206` in c60). The kernel counted these as "infrastructure rows" by its conftest heuristic; they are the model's failures, and the task results stand.
3. **What it solves.** c28: `pvlib_1154`, `pvlib_1224`, `pvlib_1606`, `pvlib_1738`, `pydicom_1050`, `pydicom_965`, `sqlfluff_4753`. c60: four of those (`pvlib_1154`, `pvlib_1224`, `pydicom_965`, `sqlfluff_4753`).

**Scale, roughly (not a measurement).** 31B v2-class arms average 11.8 here and score 0.15–0.18 hosted, about 0.85 hosted solves per panel solve. At 4–7 here, E4B would land near 0.05–0.10 hosted. The small-model board's top was 0.12 on 8 Nov, with fifteen teams at 0.10. One draw per arm: 7 against 4 does not rank c28 above c60.
