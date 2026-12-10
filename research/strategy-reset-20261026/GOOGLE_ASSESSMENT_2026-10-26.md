# Google (Antigravity) Assessment & 170-Trace Wall Forensics — Monday, 26 October 2026

**Bottom-line recommendation:**
1. **Why both `v2-c32` (`57605562`) and `v2-c32-lean` (`57639992`) timed out on the 12-hour hosted wall:** Raising `max_tool_calls` from `28` to `32` did not merely add a small refused-call tail; it converted `v2`'s refused post-28 calls (`4.38%` of agent time in `c32_r3`) into **executed tool calls `29–32` consuming `14.69%` of total agent time**, pushing L4 Full54 session timeouts from **`17/54` (`v2`) to `25/54` (`v2-c32`, `+6.02%` total duration)** and increasing uncounted ADK parameter-validation error turns (`missing old_string`) from **`28` (`236.4s`) to `116` (`719.1s = 4.00%` of agent time)**. Once `25/54` tasks hit the 8-minute wall, the remaining post-call-32 `BudgetExceeded` tail in `v2-c32` was only **`0.40%–2.15%`**—so `v2-c32-lean`'s prompt stop-rule had almost nothing left to save (and in fact `lean` made the exact same `6` post-budget calls as `v2`).
2. **Next Hosted Slot (Conditional on Owner Resume):** Submit **byte-exact `ext-budgetaware-v2` (`28` calls / `8.0` min)** as a same-account calibration anchor. Our account has never submitted plain `v2`; all `5` submissions above `ext-budgetfit-v5`'s runtime have timed out.
3. **Single Narrowed Challenger to Screen (`v2-c32` Cap-Only):** Keep **frozen `v2-c32` (`max_tool_calls: 32`, unmodified `v2` prompt)** as the parent base—not `v2-c32-lean`, whose uncalibrated prompt text showed `0` net solve gain (`4/14` vs `4/14` clean) and `+0.97%` clean duration—and reduce the per-task time cap.
4. **The `7.0m` vs `7.5m` Tradeoff (From Full 170-Trace Patch-Chronology Forensics):**
   - **Answering OpenAI's open question on `last_source_edit_s`:** Across all `26` solved L4 episodes for `c32`/`lean` (`13` in `c32_r3`, `8` in `c32_r4`, `5` in `lean_r1`), **`25 / 26` (`96.2%`) completed their final source-mutating action before the `7.5m` cutoff** (`13/13` in `c32_r3`, `8/8` in `c32_r4`, `4/5` in `lean_r1`). Because `swegemma` extracts the working-tree git diff on `TimeoutError` (`agent_runner.py:1054-1079`), `7.5m` risks almost zero existing solves (`0/21` on `v2-c32`).
   - **However, `7.5m` alone only clips `2.74%–3.09%` of `v2-c32` agent time (`2.64%–2.90%` of total task duration)**—less than half of `v2-c32`'s **`+6.02%`** L4 Full54 expansion over `v2`.
   - **At `7.0m` (`max_time_minutes: 7.0`), clipping saves `6.75%–7.09%` of `v2-c32` agent time (`6.50%–6.66%` of total duration)**—fully offsetting `v2-c32`'s `+6.02%` Full54 runtime increase and bringing total wall time **below `v2`**—while preserving **`11/12` clean non-exposed solved tasks in `c32_r3`** (`12/12` if limited to `edit_file`/`write_file`, as the single `371.45s` `run_command` edit on `pvlib_1589` occurred only after `56` consecutive uncounted ADK parameter-validation error turns took `287.3s`).
   - **Secondary config-only guard (`max_turns: 38` vs `80`):** Lowering `max_turns` from `80` to `38` in `eval_config.yaml` clips **`0`** normal solved trajectories (max turns on any solved run without multi-dozen ADK schema loops is `37`), while deterministically stopping runaway uncounted ADK parameter-error loops (`71` turns on `pvlib_1589`, `57` on `sqlfluff_4753`, `53` on `marshmallow_1524`).

**Scope receipt:** Research and CPU-only trace/metadata audit only (`0` GPU min, `$0` cloud spend, no inference, no Docker/task execution, no candidate bundle edits, no uploads, no promotion). All raw per-trace numbers are saved in [google-trace-forensics-20261026.json](google-trace-forensics-20261026.json).

---

## 1. Direct Answers to the Five Questions in `ADVISOR_BRIEF.md`

### Q1. What should be the single primary hypothesis next, and why does it beat the alternatives?

**Primary hypothesis:** *Unsolved Cohort 2 tasks (`30–34` of `54` tasks per run, consuming `78.3%–84.1%` of total wall time) run until a hard cap stops them; retaining `max_tool_calls: 32` on frozen `v2-c32` while lowering `max_time_minutes` (`8.0 -> 7.0`, or `7.5` if the hosted `v2` anchor shows `<2%` overflow) reclaims `6.5%–6.8%` of wall time from doomed timeouts while preserving the call-`29–32` completion window where `7` of `26` L4 solved episodes finished their final source edit.*

Why it beats the alternatives:
- **Beats `v2-c32-lean` prompt edits:** Prompt-level stop rules after `BudgetExceeded` cannot fix a wall overflow when `25/54` tasks hit `max_time_minutes` *before* exhausting `32` calls, leaving only `0.40%–2.15%` of total agent time in the post-call-32 `BudgetExceeded` tail.
- **Beats `max_tool_calls: 30` (`c30` at `8.0m`):** Across the `26` solved L4 episodes in `c32_r3`, `c32_r4`, and `lean_r1`, `9/26` used `29–32` calls and **`7/26` executed their final source edit on calls `29–32`** (`2` on call `32`: `sqlfluff_4151` in both `c32_r3` and `lean_r1`; `5` on calls `29–30`). Worse, `25/54` tasks in `c32_r3` timed out at `408s` before reaching call `30` (`18/25` timed-out tasks in `c32_r3` used `<30` calls), meaning `c30` at `8.0m` leaves time-capped unsolved tasks running to the full `8.0m` wall.
- **Beats `Cat C` verification-format changes (`R19`/`R19b`) and `ParallelAgent` (`Sprint 0`):** Both were falsified by dedicated gate experiments on 24 October (`R19b`: `0` lift between assertion and diagnostic formats; `Sprint 0`: `1.15x` decode / `2.46x` prefill contention on 4xL4 plus ADK compaction crash).
- **Beats `max_time_minutes: 9.0`:** Falsified by two consecutive 8-minute hosted timeouts (`57605562` and `57639992`).

### Q2. How should we use the remaining `10.89` Kaggle GPU hours, if at all, before quota reset?

1. **Spend `0` GPU hours during this research pause** until all three model reviews are reconciled and the owner authorizes resuming execution.
2. **Reserve the `10.89` Kaggle L4 hours for one decisive paired development screen (`~3.5–4.0` quota-h) plus one conditional confirmation repeat (`~3.5–4.0` quota-h), keeping a `~3.0` quota-h safety buffer.**
3. **Panel design (`swing15` + solved-task regression check, or `swing15` with pre-registered time & solve gate):**
   - Test **frozen `v2-c32` (`8.0m` control)** against **one cap-only challenger (`v2-c32` with `max_time_minutes: 7.0`, or `7.5` per consensus choice below)** at `time_scale: 0.75` on Kaggle `4xL4`.
   - Do **not** test `v2-c32-lean` vs `v2`: the comparator for a wall-trimmed `c32` must be `v2-c32` (or paired against `v2` with explicit tracking of the `5` late-finishing solved tasks: `marshmallow_1810`, `pvlib_1154`, `pvlib_1193`, `pydicom_965`, `sqlfluff_4834`).

### Q3. Should the next hosted upload be an exact `v2` anchor, a cap-reduced `32`-call candidate, or held until another screen completes?

- **Next hosted slot = byte-exact `ext-budgetaware-v2` (`28` calls / `8.0` min, provenance-verified from `submissions/ext-budgetaware-v2/SOURCE.md`).**
- **Why:** Across `7` recent `31B` submissions on our account, only `ext-budgetfit-v5` (`28` calls / `8.0` min, shorter prompt) finished (`0.15`, `0.12`); all `5` candidates with longer runtime (`bf-verifyskill4`, `v5c-heredit`, `v5l-bflimits`, `v2-c32`, `v2-c32-lean`) timed out. Without a same-account `ext-budgetaware-v2` submission, we do not know whether plain `v2` finishes with a `~1–2%` margin (in which case `-6.5%` wall reduction on `v2-c32` is sufficient) or whether `v2` itself is on the knife-edge of `12h 00m`.
- **Upload sequencing:** The `v2` hosted anchor requires zero Kaggle weekly GPU quota (hosted scoring uses its own compute) and can run in parallel with—or immediately ahead of—the single paired development screen of the cap-reduced `v2-c32` challenger. Do **not** upload a cap-reduced `v2-c32` until its paired development screen verifies `>= 5%` wall-time reduction vs `v2-c32` (`<= v2` wall time) and non-inferior solves.

### Q4. Which candidate family should be parked now to avoid splitting budget?

Park immediately:
1. **`v2-c32-lean` prompt-trimmed family** (failed its hosted wall test `57639992`; `0` net solve lift excluding flagged `pydicom_1000`; `+0.97%` clean duration; `6` vs `6` post-budget calls; introduces uncalibrated `~22`-call prompt text that shifts model behavior without saving wall time).
2. **`max_time_minutes: 9.0` (`v2-c32-9m`)** (impossible on the 12h hosted wall given 8.0m timeouts).
3. **Prompt/skill additions (`R15–R19b`, locator prompts, verification-format rewrites)** (all add prompt/turn overhead and failed bounded gates).
4. **Multi-agent / `ParallelAgent` / second-attempt branches** (killed by `Sprint 0` M1/M2 gates).
5. **Cloud Vertex A100 runs** (`$163.21 / $175.00` worst-case ledger committed; `$11.79` remaining is below the cost of a single Full54 pair).

### Q5. What specific result in the next sprint would falsify our recommendation and force a pivot?

1. **Hosted `ext-budgetaware-v2` anchor falsifier:** If byte-exact `ext-budgetaware-v2` (`28` calls / `8.0` min) **also times out** on our account's hosted scorer, then `v2`'s runtime is not a viable hosted ceiling on current scorer hardware; we must pivot immediately to `28` calls with a reduced time cap (`max_time_minutes: 7.0` on base `v2` or `ext-budgetfit-v5` base) rather than `32` calls.
2. **Development cap-screen falsifier:** If reducing `max_time_minutes` on `v2-c32` (`8.0 -> 7.0`) either (a) fails to reduce total task duration by `>= 5.0%` relative to `v2-c32` (`<= v2` baseline duration), or (b) loses `>= 2` net solves relative to `v2-c32` on the paired screen by inducing premature panic/no-edit behavior via the earlier initial budget prompt (`budget.time_minutes`), then time-cap reduction on `c32` is falsified.

---

## 2. Forensic Proof: Why Both `v2-c32` and `v2-c32-lean` Timed Out

We audited all `5` weekend paired runs (`462` task episodes across `c32_r1–r4` and `lean_r1`) and all `170` L4 step-level trace files (`108` in `c32_r3_full54_l4`, `32` in `c32_r4_swing16_l4`, `30` in `lean_r1_swing15_l4`).

### 2.1 Unsolved Tasks Dominate Total Wall Time (`78.3%–84.1%`)

| Study | Platform (`scale`) | Arm | Solved | Total Duration (s) | Unsolved Duration Share | Session Timeouts | Counted Tool Calls | Total LLM Turns | Uncounted Overhead Turns (`LLM - Tool`) |
|---|---|---|---|---|---|---|---|---|---|
| `c32_r1` (`full54`) | Vertex A100 (`0.55`) | `v2` / `v2-c32` | `14` / `11` | `13,827s` / `13,551s` | `78.3%` / `82.6%` | `28` / `28` | `977` / `964` | `1,150` / `1,196` | `173` / `232` |
| `c32_r2` (`full54`) | Vertex A100 (`0.55`) | `v2` / `v2-c32` | `9` / `17` | `13,441s` / `13,827s` | `84.1%` / `72.4%` | `26` / `26` | `946` / `1,004` | `1,134` / `1,173` | `188` / `169` |
| **`c32_r3` (`full54`)** | **Kaggle L4 (`0.85`)** | **`v2` / `v2-c32`** | **`10` / `13`** | **`17,616s` / `18,677s` (`+6.02%`)** | **`83.5%` / `78.9%`** | **`17` / `25`** | **`1,170` / `1,254`** | **`1,329` / `1,514`** | **`159` / `260`** |
| `c32_r4` (`swing16`) | Kaggle L4 (`0.75`) | `v2` / `v2-c32` | `5` / `8` | `5,575s` / `5,221s` (`-6.36%`) | `70.1%` / `55.6%` | `8` / `6` | `328` / `389` | `370` / `432` | `42` / `43` |
| `lean_r1` (`swing15`) | Kaggle L4 (`0.75`) | `v2` / `c32-lean` | `4` / `5` | `5,312s` / `5,201s` (`-2.09%` raw, **`+0.97%` clean**) | `72.0%` / `71.0%` | `10` / `9` (`8`/`7` clean) | `338` / `364` | `369` / `391` | `31` / `27` |

Why did `v2-c32` look time-neutral on `swing16` (`-6.36%`) while expanding by **`+6.02%` (`+1,061.4s`)** on `c32_r3` (`full54` L4) and timing out on the hosted scorer?
- Because `swing16` is a **16-task Cohort-1 solvable subset**, where solving 3 extra tasks early reduces time!
- On the full 54-task benchmark (and the 100-task hosted scorer), **`~60–75%` of tasks are Cohort 2 (unsolved)**. On `c32_r3` (`full54` L4), giving unsolved tasks 4 extra calls (`28 -> 32`) caused `8` additional tasks to run all the way into the `8.0m` (`408s` scaled) session timeout (**`17 -> 25` timeouts**).

### 2.2 Why `v2-c32-lean`'s Wall-Offset Calculation Failed (Three Compounding Effects)

`v2-c32-lean` (`eval/dev-loop/20261025-c32lean/README.md`) was sized on the assumption that `c32` had `~8.1%` of wall-time waste (`4.0%` post-budget `BudgetExceeded` calls + `4.1%` missing-`old_string` errors) that two prompt lines from `v2-tidy` would eliminate. Step-level trace forensics across all `170` L4 traces (`google-trace-forensics-20261026.json`) show why that failed:

| Metric (Step-Level L4 Trace Audit) | `c32_r3` (`full54` L4) `v2` | `c32_r3` (`full54` L4) `v2-c32` | `c32_r4` (`swing16` L4) `v2-c32` | `lean_r1` (`swing15` L4) `v2` | `lean_r1` (`swing15` L4) `v2-c32-lean` |
|---|---|---|---|---|---|
| Effective agent time (`total_effective_agent_s`) | `16,974.3s` | `17,997.3s` (`+6.03%`) | `4,900.1s` | `4,885.7s` | `4,784.1s` (`+1.21%` excl. flagged) |
| **Time spent in executed calls `29–32` (`>28`)** | `0.0%` (refused) | **`14.69%` (`2,643.8s`)** | **`7.64%` (`374.4s`)** | `0.0%` (refused) | **`14.65%` (`700.9s`)** |
| **Post-budget `BudgetExceeded` tail (`%` of agent time)** | **`4.38%` (`743.9s`, `19` calls)** | **`2.15%` (`387.6s`, `19` calls)** | **`0.40%` (`19.6s`, `3` calls)** | `1.18%` (`57.9s`, `6` calls) | **`1.64%` (`78.7s`, `6` calls)** |
| **Uncounted ADK missing-param error turns (`adk_param_error_turns`)** | `28` turns (`236.4s = 1.39%`) | **`116` turns (`719.1s = 4.00%`)** | `11` turns (`127.7s = 2.61%`) | `8` turns (`76.3s = 1.56%`) | `1` turn (`105.9s = 2.21%`) |

1. **The Double-Counting Fallacy:** In `v2` (`28` calls), `4.38%` of agent time (`743.9s`) occurred after call 28 as refused `BudgetExceeded` turns (calls `29–31`). When `max_tool_calls` was raised to `32`, those turns were no longer refused—they became **executed tool calls `29–32`, consuming `14.69%` of total agent time** (`14.65%` in `v2-c32-lean`). Meanwhile, because `25/54` tasks in `v2-c32` hit the 8-minute timeout before or at call 32, the remaining post-call-32 `BudgetExceeded` tail shrunk to **`2.15%`** in `c32_r3` and **`0.40%`** in `c32_r4`.
2. **The Prompt Stop-Rule Did Not Reduce Post-Budget Calls:** Because `swegemma/harness/agent_runner.py:806-875` only checks `context.tool_calls_used >= context.budget.tool_calls` **outside** `runner.run_async()`, ADK continues invoking the LLM after `BudgetExceeded` until the model emits a text-only response or hits `max_time_minutes`. In `lean_r1`, `v2-c32-lean` still made **`6` post-budget calls across `4` tasks (`78.7s = 1.64%`)**, vs `6` calls (`57.9s = 1.18%`) in `v2`.
3. **The Uncounted ADK Schema-Error Loop (`max_turns: 80` Hole):** When the model invokes `edit_file` without `old_string`, Google ADK rejects the tool call at schema validation (`"Invoking edit_file() failed as the following mandatory input parameters are not present: ['old_string']"`) **before** `swegemma`'s `@budget_gated` decorator (`swegemma/tools/base.py:30-95`) executes. Consequently, **`context.tool_calls_used` does NOT increment**, while `llm_calls_used` (`turns`) does! Under `max_turns: 80`, a confused model can spin for dozens of uncounted turns until `max_time_minutes` kills it: in `c32_r3`, `v2-c32` suffered **`116` uncounted ADK error turns (`719.1s = 4.00%` of total agent time)**, including `56` consecutive uncounted turns on `pvlib_1589` (`71` total turns on `15` counted tool calls) and `40` uncounted turns on `sqlfluff_4753` (`57` total turns on `14` counted calls).

---

## 3. Resolving the `7.5m` vs `7.0m` Cap Question (`last_source_edit_s` Audit)

In [ASSESSMENT_AND_SPRINTS.md](ASSESSMENT_AND_SPRINTS.md) and [RUNTIME_OPTIONS.md](RUNTIME_OPTIONS.md), OpenAI noted that several solved episodes ended after the `7.5m` and `7.0m` cutoffs, and identified **Sprint 1's critical research task**: check whether those solved episodes had already completed their final successful source patch *before* the cutoff (since `swegemma/harness/agent_runner.py:1054-1079` automatically extracts `git diff --binary _swegemma_baseline` on `TimeoutError`).

Both our `170`-trace audit ([google-trace-forensics-20261026.json](google-trace-forensics-20261026.json)) and OpenAI's follow-up script ([cap-support-20261026T152626Z.json](cap-support-20261026T152626Z.json)) have now completed this check. Here is the exact reconciliation across all three L4 studies:

### 3.1 Counterfactual Time Saved vs. Solved Patch Preservation (`7.5m`, `7.0m`, `6.5m`, `6.0m`)

| Study & Arm (`scale`) | Nominal Cap (Scaled Cutoff) | Agent Time Clipped (`%`) | Total Duration Clipped (`%`) | Solved Episodes Ending After Cutoff | Solved Episodes with `edit_file`/`write_file` After Cutoff | Solved Episodes with Any Source Mutation (incl. `run_command`) After Cutoff |
|---|---|---|---|---|---|---|
| **`c32_r3_full54_l4` — `v2-c32`** (`0.85`, `13` solved; `12` excl. `marshmallow_1524`) | **`7.5m` (`382.5s`)** | **`2.74%`** (`2.78%` clean) | **`2.64%`** | `4/13` (`marshmallow_1524`, `pvlib_1193`, `pvlib_1589`, `pydicom_965`) | **`0 / 13` (`0 / 12` clean)** | **`0 / 13` (`0 / 12` clean)** |
| **`c32_r3_full54_l4` — `v2-c32`** (`0.85`, `13` solved; `12` excl. `marshmallow_1524`) | **`7.0m` (`357.0s`)** | **`6.75%`** (`6.78%` clean) | **`6.50%`** | `6/13` (`+ marshmallow_1810`, `sqlfluff_4834`) | **`0 / 12` clean** (`1/13` raw: `marshmallow_1524` [exposed] at `371.7s`) | **`1 / 12` clean** (`pvlib_1589` `python3 -c` at `360.8s`/`371.5s` after `56` ADK error turns) |
| `c32_r3_full54_l4` — `v2-c32` (`0.85`) | `6.5m` (`331.5s`) | `11.29%` | `10.88%` | `6/13` | `1/12` clean (`pydicom_965` at `333.5s`) | `2/12` clean (`pydicom_965` at `333.5s`, `pvlib_1589` at `371.5s`) |
| `c32_r3_full54_l4` — `v2-c32` (`0.85`) | `6.0m` (`306.0s`) | `16.30%` | `15.71%` | `8/13` | `4/12` clean (`pvlib_1154`, `pvlib_1193`, `pydicom_965`, `sqlfluff_4834`) | `5/12` clean (`6/13` raw) |
| **`c32_r4_swing16_l4` — `v2-c32`** (`0.75`, `8` solved) | **`7.5m` (`337.5s`)** | **`3.09%`** | **`2.90%`** | `3/8` (`pvlib_1154`, `pvlib_1193`, `sqlfluff_2998`) | **`0 / 8`** | **`0 / 8`** |
| **`c32_r4_swing16_l4` — `v2-c32`** (`0.75`, `8` solved) | **`7.0m` (`315.0s`)** | **`7.09%`** | **`6.66%`** | `4/8` (`+ marshmallow_1810`) | **`2 / 8`** (`pvlib_1154` at `315.64s` [`+0.64s`], `marshmallow_1810` at `329.97s`) | **`2 / 8`** (`pvlib_1154` at `315.64s`, `marshmallow_1810` at `329.97s`) |
| **`lean_r1_swing15_l4` — `v2-c32-lean`** (`0.75`, `5` solved; `4` clean) | **`7.5m` (`337.5s`)** | **`3.75%`** (`3.91%` clean) | **`3.45%`** | `2/5` (`pvlib_1154`, `pvlib_1707`) | **`1 / 5`** (`pvlib_1707` at `344.89s`) | **`1 / 5`** (`pvlib_1707` at `344.89s`) |
| **`lean_r1_swing15_l4` — `v2-c32-lean`** (`0.75`, `5` solved; `4` clean) | **`7.0m` (`315.0s`)** | **`8.10%`** (`8.45%` clean) | **`7.45%`** | `2/5` (`pvlib_1154`, `pvlib_1707`) | **`1 / 5`** (`pvlib_1707` at `344.89s`; `pvlib_1154` edited at `107.82s`) | **`1 / 5`** (`pvlib_1707` at `344.89s`) |

### 3.2 Exact Chronology of the Late-Ending Solved Episodes (`v2-c32`)

Every single solved episode in `c32_r3` (`13` episodes) and `c32_r4` (`8` episodes) that ended after `7.0m` is shown below:

| Study | Task | Counted Calls | Total LLM Turns | Uncounted ADK Error Turns | Last Source Edit Call | `last_source_edit_s` | Episode End (`eff_agent_s`) | Tail After Final Edit (Post-Fix Verification) | Status at `7.5m` | Status at `7.0m` |
|---|---|---|---|---|---|---|---|---|---|---|
| `c32_r3` (`0.85`, `7.5m=382.5s`, `7.0m=357.0s`) | `marshmallow_1810` | `32` | `34` | `0` | Call `30` | **`302.75s`** (`6.0m`) | `381.55s` (`7.48m`) | `78.80s` | Safe (`<382.5s`) | **Patch complete `54.3s` before `7.0m`** |
| `c32_r3` (`0.85`) | `pvlib_1193` | `23` | `23` | `0` | Call `15` | **`315.21s`** (`6.2m`) | `390.71s` (`7.66m`) | `75.50s` | **Patch complete `67.3s` before `7.5m`** | **Patch complete `41.8s` before `7.0m`** |
| `c32_r3` (`0.85`) | `sqlfluff_4834` | `27` | `31` | `0` | Call `24` | **`322.00s`** (`6.3m`) | `376.64s` (`7.39m`) | `54.64s` | Safe (`<382.5s`) | **Patch complete `35.0s` before `7.0m`** |
| `c32_r3` (`0.85`) | `pydicom_965` | `32` | `37` | `0` | Call `30` | **`333.53s`** (`6.5m`) | `383.61s` (`7.52m`) | `50.08s` | **Patch complete `49.0s` before `7.5m`** | **Patch complete `23.5s` before `7.0m`** |
| `c32_r3` (`0.85`) | `pvlib_1589` | `15` | **`71`** | **`56`** | Call `11` (`edit_file`) / Call `13` (`python -c`) | **`73.50s`** (`edit_file`) / **`371.45s`** (`python -c`) | `382.88s` (`7.51m`) | `11.43s` | **Patch complete before `7.5m`** | Only past `7.0m` due to `56` ADK error turns (`287.3s`) |
| `c32_r3` (`0.85`) | `marshmallow_1524` *(flagged)* | `32` | `53` | `12` | Call `29` | **`371.68s`** (`7.3m`) | `390.90s` (`7.66m`) | `19.22s` | **Patch complete `10.8s` before `7.5m`** | Late by `14.7s` (also had `12` ADK error turns) |
| `c32_r4` (`0.75`, `7.5m=337.5s`, `7.0m=315.0s`) | `pvlib_1193` | `28` | `31` | `0` | Call `14` | **`194.82s`** (`4.3m`) | `345.20s` (`7.67m`) | `150.38s` | **Patch complete `142.7s` before `7.5m`** | **Patch complete `120.2s` before `7.0m`** |
| `c32_r4` (`0.75`) | `sqlfluff_2998` | `23` | `23` | `0` | Call `17` | **`270.94s`** (`6.0m`) | `346.69s` (`7.70m`) | `75.75s` | **Patch complete `66.6s` before `7.5m`** | **Patch complete `44.1s` before `7.0m`** |
| `c32_r4` (`0.75`) | `pvlib_1154` | `26` | `27` | `0` | Call `21` | **`315.64s`** (`7.01m`) | `359.64s` (`7.99m`) | `44.00s` | **Patch complete `21.9s` before `7.5m`** | Borderline (`+0.64s` past `315.0s`) |
| `c32_r4` (`0.75`) | `marshmallow_1810` | `27` | `27` | `0` | Call `27` | **`329.97s`** (`7.33m`) | `329.97s` (`7.33m`) | `0.00s` | Safe (`<337.5s`) | Late by `15.0s` (`329.97s` vs `315.0s`) |

**Key takeaway from this table:**
1. **Why episodes ending between `7.0m` and `8.0m` almost always already have their winning patch in the working tree:** On `v2-c32`, solved episodes spend their final `44s–150s` running post-edit verification tests (`pytest`) and `submit_patch`. In `c32_r3` (`full54` L4), **all `4` solved episodes ending after `7.5m` (`100%`) and `5` of `6` ending after `7.0m` (`11/12` clean total solved)** had already completed their final source edit (`<= 333.53s`) well before `357.0s` (`7.0m`)!
2. **Why `7.0m` (`max_time_minutes: 7.0`) is the stronger engineering choice if `v2-c32`'s `+6.02%` Full54 L4 expansion is representative of the hosted wall:**
   - `7.5m` clips only **`2.74%`** of `v2-c32` agent time on `c32_r3` (`2.64%` of total duration). Since `v2-c32` added **`+6.02%`** duration over `v2` on `c32_r3`, `7.5m` still leaves `v2-c32` **`+3.2%` slower than `v2`**.
   - `7.0m` clips **`6.75%`** of `v2-c32` agent time on `c32_r3` (`6.50%` of total duration), bringing `v2-c32` **below `v2`'s baseline Full54 wall time (`-0.8%` vs `v2`)**.
   - As OpenAI rightly notes in `audit_cap_support.py`, changing `max_time_minutes` in `eval_config.yaml` also changes the initial `context.budget.time_minutes` string shown to the agent (`agent_runner.py:722`), so live behavior under a `7.0m` or `7.5m` cap must be verified on a real paired screen rather than assumed from trajectory clipping alone.

---

## 4. Narrowed Sprint Plan & Decision Gates

We concur with OpenAI's Sprint sequence in [ASSESSMENT_AND_SPRINTS.md](ASSESSMENT_AND_SPRINTS.md), with the following specific parameter sharpening from our trace audit:

| Sprint | Action | Resource Cost | Pass / Stop Gate |
|---|---|---|---|
| **Sprint 0 & 1 (Completed Today)** | Live Kaggle API receipt (`hosted-metadata-20261026T151233Z.json`); 5-panel metadata audit (`weekend-metadata-audit.json`); 170-trace patch-chronology & cap-support audit (`google-trace-forensics-20261026.json` & `cap-support-20261026T152626Z.json`); multi-model reconciliation (`CONSENSUS.md`). | `0` GPU h, `$0` | Completed. |
| **Sprint 2 — Hosted Baseline Anchor (Next Eligible Upload Slot, After Owner Resume)** | Submit byte-exact `ext-budgetaware-v2` (`28` calls / `8.0` min, verified against `submissions/ext-budgetaware-v2/SOURCE.md`) to obtain our account's first direct hosted calibration point for `v2`. | `0` Kaggle weekly GPU quota-h; `1` daily submission slot | **If `v2` scores (`~0.21–0.22`):** Confirms `v2`'s wall time is feasible on our account; target for `v2-c32` cap-reduced challenger is `<= v2` wall time (`~6–7%` reduction vs `v2-c32`). **If `v2` times out:** Pivot immediately to `28`-call time-cap reduction (`7.0m` on `v2`). |
| **Sprint 3 — Single Cap-Only Development Screen on Kaggle 4xL4 (After Owner Resume)** | Freeze **one** cap-only candidate from `v2-c32` (`max_tool_calls: 32`, unmodified `v2` prompt, **`max_time_minutes: 7.0`** — or `7.5` if 3-model consensus prefers the conservative step first; optionally pair with `max_turns: 38` if and only if agreed as a pure runaway-error guard, otherwise strictly single-knob `max_time_minutes`). Run a complete paired screen on `swing15` (`14` clean tasks, or `swing15` + `5` late-edit solved tasks = `19` tasks) at `time_scale: 0.75` on Kaggle `4xL4`. | `~3.5–4.5` Kaggle GPU quota-h (out of `10.89` h remaining); `$0` | **Advance gate:** Total duration reduced by `>= 5.0%` vs `v2-c32` (`<= v2` duration) AND clean solves non-inferior to `v2-c32` (`>` `v2`). **Stop/Park gate:** Any net solve loss `>= 2` vs `v2-c32` or wall saving `< 3.5%`. |
| **Sprint 4 — Conditional Confirmation / Next Hosted Challenger** | Only if Sprint 3 passes its advance gate and Sprint 2 (`v2` anchor) completes: use either `~3.5` remaining quota-h for a confirmation repeat or, if explicitly authorized by the owner under exploratory rules, test the Sprint 3 winner on the hosted wall. | `<= 4.0` Kaggle GPU quota-h (leaving `>= 2.5` h buffer until Oct 31 reset) | Evaluated against the hosted `v2` anchor from Sprint 2. |
