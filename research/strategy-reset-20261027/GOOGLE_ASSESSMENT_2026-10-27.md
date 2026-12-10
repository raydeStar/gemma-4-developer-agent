# Google (Antigravity) Evidence Validation & Sprint Assessment — 2026-10-27

**Scope:** CPU-only research, trace-metadata forensics, and sprint planning (`AGENTS.md`, `DEV_LOOP.md`, `PROMOTION_POLICY.md`). Zero inference, zero GPU minutes, zero Docker/bundle edits, zero uploads. Never opened or printed patch text, test output, thoughts, hidden tests, gold/reference patches, `fastapi_14482`, or holdout content.
**Receipts:** [`google-validation-20261027.json`](google-validation-20261027.json), [`GOOGLE_PREDICTION_2026-10-27.json`](GOOGLE_PREDICTION_2026-10-27.json), [`hosted-metadata-20261027T145242Z.json`](hosted-metadata-20261027T145242Z.json), [`validate_evidence.py`](validate_evidence.py).

---

## 0. Executive Summary Tables

### Table 0A — Live State & 27 October Key Findings

| Dimension | Verified Evidence (2026-10-27 08:52 MDT / 14:52 UTC) | Operational Consequence |
|---|---|---|
| **Leaderboard & Target** | Top public score **`0.24`** (`5` teams); `15` teams at **`0.22`** (including `ext-budgetaware-v2` author Igor Zharov, whose `0.22` is best of `23` runs; single draws average `0.13–0.16`). | Beating `0.22` by `+0.03` (`0.25`) requires **both** guaranteed `< 12h` hosted wall survival **and** preserving/recovering late-episode solves (`+2` to `+3` true mean tasks). |
| **Hosted `v2` Anchor (`57671612`)** | Uploaded `2026-10-26 15:56:24 UTC` (`09:56 MDT`). Still **`SubmissionStatus.PENDING`** at **`22h 56m` elapsed** (`14:52 UTC`). Prior 12h timeouts (`57605562`, `57639992`) transitioned to `COMPLETE` at `~20.5–22.8h` elapsed (queue + 12h run). | `57671612` is at its terminal transition window **this morning**. Do **not** upload `v2-c32-7m` (`12034feb…`) until `57671612` resolves (`COMPLETE` with score $\rightarrow$ upload `v2-c32-7m` once; timeout $\rightarrow$ hold slot). |
| **Yesterday's `c32-7m` vs `v2` Screen (`swing20`)** | `ext-budgetaware-v2` **`12/20`** vs `v2-c32-7m` **`12/20`** (`5W / 5L / 10T`, net `0`), `0` stable-task losses, `0` flags, agent time **`-6.96%`**, task duration **`-8.54%`** (`0.9146x`). Pre-set rule = **`ADVANCE`**. | Confirms `c32-7m` as a **wall-clearance fix**, not a score gain on this draw. However, step-level forensics below show *why* `c32-7m` went `5W/5L`: the `7.0m` (`315s`) cap neutralized calls `29–32` (`0` solves edited on calls `29–32`) and quintupled empty-patch (`patch_chars == 0`) timeouts from `1` to `5`. |
| **Pre-Screen Reconciliation Audit** | Yesterday we flagged `pvlib_1154`, `marshmallow_1810`, and `sqlfluff_4834` as `At Risk` at `315s` and `pydicom_965` as `Safe`. Live outcome: `c32-7m` **lost `pvlib_1154` and `marshmallow_1810`**, **solved `pydicom_965`** (`Safe`), also lost `pvlib_1193`, and both missed `sqlfluff_4834`. | Step-level mutation chronology accurately predicted the exact late-edit task casualties (`3/5` late-edit tasks lost when cutting `8m -> 7m`). |
| **`thinking_budget: 1024` Episode-Level Denominator Illusion** | `sizing.json` reports `1024` clips only **`5.3%` of `v2` calls** (`4.2%` of `c32` calls). **Episode-level reality:** because each episode has `~25` calls and concentrates deep reasoning into `1–2` pre-edit synthesis turns, `B=1024` clips pre-edit thoughts on **`79 / 134` (`59.0%`) of solved `v2` episodes**, **`11 / 21` (`52.4%`) of solved `c32` episodes**, and **`9 / 12` (`75.0%`) of yesterday's solved screen episodes**! | `thinking_budget: 1024` is not a minor tail trim; it intervenes on `52–75%` of solved episodes prior to their final edit. Yet it also rescues runaway thinking stalls (`99.3%` of `v2` time-caps die waiting on an in-flight LLM turn, not a tool call). |
| **Expiring `6.78h` Kaggle GPU Quota Opportunity** | **`6.7803 / 30.0` GPU quota-hours** remain today and **expire unused** at `Fri 30 Oct 18:00 MDT` (`2026-10-31 00:00 UTC`). Yesterday's `swing20` screen used **`4.11` quota-hours** (`145m` hard cap $\approx 5.05$ quota-h). | Waiting until Friday wastes **`6.78` expiring quota-hours** AND leaves Friday's `optA + 2x confirm-full54` branch over-committed (`31.5h` declared caps vs `30.0h` limit). **Running `optA` today** uses `~4.0h` of expiring quota for free, delivers the `k1024` readout **3 days early**, and leaves Friday's full `30.0h` for `2x full54` (`22.8h` expected / `26.5h` cap). |
| **Confirmation Readout Gate (`readout_friday.py`)** | `readout_friday.py` overwrites `PANEL` with whatever task keys exist in `raw` (`line 39`), ignores evaluator flags (`exit 2/4`), drops incomplete second runs, and labels `+10%` duration `WALL-SAFE EQUIVALENT`. | Must patch `readout_friday.py` (CPU-only) to pin `FULL54` (`54` tasks), require `2/2` complete runs, block on flagged tasks, and check pooled duration ratio before any `confirm` run is evaluated. |

---

### Table 0B — Forensic Comparison of Yesterday's 20-Task `c32-7m` vs `v2` Screen (`eval/dev-loop/20261026-c32-7m`)

| Metric | `ext-budgetaware-v2` (`28c / 8m = 360s`) | `v2-c32-7m` (`32c / 7m = 315s`) | Delta / Forensic Reading |
|---|---:|---:|---|
| **Solved / Total Tasks** | `12 / 20` (`60.0%`) | `12 / 20` (`60.0%`) | **`0` net** (`5` wins, `5` losses, `10` ties: `7` both-solved, `3` both-unsolved) |
| **5 `v2`-Stable Tasks Solved** | `4 / 5` (missed `sqlfluff_2573`) | `5 / 5` (won `sqlfluff_2573`) | **`0` paired stable-task losses** (`+1` stable win for `c32-7m`) |
| **5 Late-Edit Diagnostic Tasks Solved** | `4 / 5` | `1 / 5` (only `pydicom_965`) | **`-3` net on late-edit tasks** (`c32-7m` lost `pvlib_1154`, `marshmallow_1810`, `pvlib_1193`) |
| **Summed Accounted Agent Time** | `5,550.4 s` | `5,163.8 s` | **`-386.6 s` (`-6.96%`)** |
| **Summed Task Duration** | `6,293.8 s` | `5,755.9 s` | **`-537.9 s` (`-8.54%`, ratio `0.9146x`)** |
| **Explicit `time_cap` Episodes** | `5` | `5` | Equal count, but **different tasks** (`4` of `c32-7m`'s `5` losses were `315s` `time_cap`s!) |
| **Unsolved with Empty Diff (`patch_chars == 0`, Cat A)** | **`1`** (`sqlfluff_2998`) | **`5`** (`pvlib_1154`, `pvlib_1165`, `pvlib_1193`, `pvlib_1707`, `sqlfluff_4834`) | **5x increase in empty-patch failures (`1 -> 5`)** caused by the `315s` (`7.0m`) cutoff |
| **Unsolved with Wrong Diff (`patch_chars > 0`, Cat C)** | **`7`** | **`3`** | `v2` had time to write late (unverified) diffs; `c32-7m` was cut off before writing |
| **Episodes Using Calls `29–32` (`>28` counted calls)** | `0 / 20` | `6 / 20` (`2` solved, `4` unsolved) | Only `2` solved `c32-7m` episodes (`sqlfluff_2998`, `pydicom_965`) used calls `29–32` |
| **Solved Episodes with Any Source Edit on Calls `29–32`** | `0 / 12` | **`0 / 12`** | **Zero `c32-7m` solves made an edit on calls `29–32`** (`sqlfluff_2998` edited on call `27`, `pydicom_965` on call `28`) |
| **Uncounted ADK `missing old_string` Error Turns** | **`30`** (across `4` episodes) | **`0`** (across `20` episodes) | Stochastic `missing old_string` cascades hit `v2` on `pydicom_1000` (`10`), `pvlib_1154` (`9`), `marshmallow_1702` (`8`), `marshmallow_1810` (`3`) |
| **Total Completion Tokens / Compaction Events** | `139,637` / `22` | `130,249` (`-6.7%`) / `17` (`-22.7%`) | `5` fewer context compactions (`~140s`) explain over a third of `c32-7m`'s agent-time saving |

---

### Table 0C — Task-by-Task Anatomy of the 5 `c32-7m` Wins and 5 `c32-7m` Losses (`2026-10-26` Screen)

| Task | Group | Outcome | `v2` (`28c / 360s`) Trajectory | `v2-c32-7m` (`32c / 315s`) Trajectory | True Mechanism of Win / Loss |
|---|---|---|---|---|---|
| `pydicom_1000` | Swing15 | **`c32-7m` WIN** | Failed (`time_cap` `360.0s`, `24` calls, `34` LLM turns, **`10` uncounted ADK errors**, `last_edit=286.4s`). | Solved (`312.1s`, `23` calls, `26` LLM turns, `0` ADK errors, `last_edit=226.9s` on call `19`). | **Not a `K=32` win** (`c32-7m` used `23` calls). `v2` died in a 10-turn uncounted ADK `missing old_string` loop. |
| `pydicom_1050` | Swing15 | **`c32-7m` WIN** | Failed (`227.3s`, `25` calls, `1` `edit_file` error, wrong patch `592` chars). | Solved (`239.0s`, `27` calls, `0` edit errors, `last_edit=180.8s` on call `21`). | **Not a `K=32` win** (`c32-7m` used `27` calls). Normal `T=0.2` trajectory variance. |
| `sqlfluff_2998` | Swing15 | **`c32-7m` WIN** | Failed (`347.0s`, `28` calls exhausted with `patch_chars=0`). | Solved (`307.0s`, `31` calls; **only edit at call `27` (`286.4s`)**, calls `29–31` ran verification). | **Delayed budget warning (`call 22` vs `18`) + post-28 verification.** Only win that touched calls `29–31`. |
| `pvlib_1606` | Swing15 | **`c32-7m` WIN** | Failed (`time_cap` `360.0s`, `10` calls; burned **`3,998` thought tokens (`~127s`)** on 1 turn + **`112.8s` killed in-flight LLM turn**). | Solved (`287.9s`, **`6` calls**, `last_edit=258.3s` on call `5`). | **Not a `K=32` win** (`c32-7m` used `6` calls). `v2` died from two `~115–127s` runaway thinking turns. |
| `sqlfluff_2573` | Stable5 | **`c32-7m` WIN** | Failed (`time_cap` `360.0s`, `24` calls; burned **`3,876` thought tokens (`~123s`)** on 1 turn). | Solved (`259.3s`, **`8` calls**, `last_edit=259.3s` on call `8`). | **Not a `K=32` win** (`c32-7m` used `8` calls). `v2` died from a single `3,876`-token thinking spiral. |
| `pvlib_1154` | LateEdit5 | **`c32-7m` LOSS** | Solved (`268.0s`, `16` calls, `python -c` inline edit, `patch=681` chars). | Failed (**`time_cap` `315.0s`**, `20` calls ending at `225.1s`, then **`89.9s` killed in-flight LLM turn**, `patch=0`). | **Killed by `315s` cap during a `~4,900`-token (`89.9s`) in-flight LLM/compaction turn** before editing. |
| `marshmallow_1810` | LateEdit5 | **`c32-7m` LOSS** | Solved (`359.9s`, `28` calls, **`last_edit=349.8s` on call `26`**). | Failed (**`time_cap` `315.0s`**, `32` calls, early `write_file` at `158.3s`, calls `29–32` read/grep). | **`7.0m` (`315s`) cap cut off the `315–360s` window** where `v2` made its winning edit (`349.8s`). |
| `pvlib_1193` | LateEdit5 | **`c32-7m` LOSS** | Solved (`357.6s`, `27` calls, **`last_edit=357.6s` on call `27`**). | Failed (**`time_cap` `315.0s`**, `12` calls, `patch=0`). | **`7.0m` (`315s`) cap cut off the episode** before edit (`v2` edited at `357.6s`). |
| `pvlib_1707` | Swing15 | **`c32-7m` LOSS** | Solved (`357.8s`, `20` calls, **`last_edit=321.2s` on call `12`**). | Failed (**`time_cap` `315.0s`**, `9` calls; burned **`4,098` thought tokens (`141.9s` >1024)** + **`51.4s` killed in-flight**, `patch=0`). | **Combined `315s` cap + `4,098`-token runaway thinking** killed `c32-7m` before call `12` (`v2` edited at `321.2s`). |
| `sqlfluff_4151` | Swing15 | **`c32-7m` LOSS** | Solved (`181.9s`, `26` calls, `last_edit=169.9s`). | Failed (`152.5s`, `29` calls, `last_edit=129.6s` on call `25`, wrong patch `514` chars). | Normal `T=0.2` patch quality variance (`c32-7m` finished early at `152.5s` with an incomplete fix). |

---

### Table 0D — `thinking_budget` Pareto Frontier: Call Share vs Episode-Level Pre-Edit Solve Exposure & Killed In-Flight Rescue

| Thinking Budget $B$ | Group | Call Share $> B$ (`sizing.json` view) | **Solved Episodes with Pre-Edit Call $> B$ (True Risk Exposure)** | Unsolved Episodes with Call $> B$ | Upper-Bound Agent Time Saved (All Rows) | Upper-Bound Saved (Uncapped Rows) | Expected Realized Saving ($\approx 0.80 \times \text{All}$, calibrated on `think2048`) |
|---:|---|---:|---:|---:|---:|---:|---:|
| **`3072`** | `v2` (`475` ep, `134` sol) | `1.0%` | **`21 / 134` (`15.7%`)** | `96 / 341` (`28.2%`) | `-2.28%` | `-0.74%` | `~ -1.8%` |
| **`2048`** | `v2` (`475` ep, `134` sol) | `1.9%` | **`41 / 134` (`30.6%`)** | `152 / 341` (`44.6%`) | `-6.07%` | `-2.24%` | **`-4.9%` (measured in `notes_think`)** |
| **`1536`** | `v2` (`475` ep, `134` sol) | `3.1%` | **`57 / 134` (`42.5%`)** | `211 / 341` (`61.9%`) | `-9.64%` | `-3.89%` | `~ -7.5%` |
| **`1024`** | `v2` (`475` ep, `134` sol) | `5.3%` | **`79 / 134` (`59.0%`)** | `273 / 341` (`80.1%`) | **`-14.31%`** | **`-6.27%`** | **`~ -8.5% to -11.0%`** |
| **`512`** | `v2` (`475` ep, `134` sol) | `12.5%` | **`118 / 134` (`88.1%`)** | `326 / 341` (`95.6%`) | `-25.33%` | `-12.81%` | `~ -18%` (high solve loss risk) |
| **`2048`** | `c32` (`70` ep, `21` sol) | `1.7%` | **`4 / 21` (`19.0%`)** | `24 / 49` (`49.0%`) | `-5.45%` | `-2.15%` | `~ -4.4%` |
| **`1536`** | `c32` (`70` ep, `21` sol) | `2.6%` | **`7 / 21` (`33.3%`)** | `31 / 49` (`63.3%`) | `-8.78%` | `-3.65%` | `~ -7.0%` |
| **`1024`** | `c32` (`70` ep, `21` sol) | `4.2%` | **`11 / 21` (`52.4%`)** | `38 / 49` (`77.6%`) | **`-12.78%`** | **`-5.82%`** | **`~ -7.5% to -10.0%`** |
| **`1024`** | `c32-7m` (`20` ep, `12` sol) | `4.4%` | **`9 / 12` (`75.0%`)** | `5 / 8` (`62.5%`) | **`-10.19%`** | **`-6.82%`** | **`~ -7.5% to -8.5%`** |

---

## 1. Deep-Dive Finding 1: Why `v2-c32-7m` Tied `v2` (`12/20` vs `12/20`) — The `7.0m` Cap Neutralized Calls `29–32`

The headline screen result (`12/20` vs `12/20`, `-6.96%` agent time, `-8.54%` total duration, `ADVANCE`) is accurate, but treating `v2-c32-7m` as "keeping `c32`'s extra call capacity while trimming fat" would be a misreading of the traces:

1. **Zero solves edited on calls `29–32`:** Across all `12` solved `v2-c32-7m` episodes, **`0 / 12`** performed a source edit (`edit_file`, `write_file`, `python_heredoc_edit`, or `shell_edit`) on calls `29–32`. Only `2` solved episodes even executed calls `29–32` (`sqlfluff_2998` and `pydicom_965`, which edited on calls `27` and `28` and used calls `29–32` for non-mutating checks).
2. **Why? Because calls `29–32` live in the `315s–360s` (`7.0m–8.0m`) window that `7.0m` cut off:**
   - Look at `v2`'s winning edit timestamps on the 4 tasks where `v2` solved and `c32-7m` hit `time_cap` at `315.0s`:
     - `pvlib_1193`: `v2` `last_edit_s = 357.6s` (call `27`) $\rightarrow$ `c32-7m` killed at `315.0s` (`patch_chars = 0`).
     - `marshmallow_1810`: `v2` `last_edit_s = 349.8s` (call `26`) $\rightarrow$ `c32-7m` killed at `315.0s`.
     - `pvlib_1707`: `v2` `last_edit_s = 321.2s` (call `12`) $\rightarrow$ `c32-7m` killed at `315.0s` (`patch_chars = 0`).
     - `pvlib_1154`: `v2` solved at `268.0s` (call `16`) $\rightarrow$ `c32-7m` killed at `315.0s` (`patch_chars = 0`).
   - Lowering `max_time_minutes` from `8` to `7` (`360s -> 315s`) **quintupled Category A empty-patch failures (`patch_chars == 0`) from `1/20` (`5%`) in `v2` to `5/20` (`25%`) in `c32-7m`**.
3. **Why did `c32-7m` still win 5 tasks to tie `v2`?**
   - Four of `c32-7m`'s five wins finished in `6, 8, 23, and 27` tool calls (`pvlib_1606`: `6` calls; `sqlfluff_2573`: `8` calls; `pydicom_1000`: `23` calls; `pydicom_1050`: `27` calls) — none of them used the `29–32` call allowance!
   - Instead, `v2` lost `pydicom_1000` to a **10-turn uncounted ADK `missing old_string` loop** (`30` uncounted ADK errors in `v2` vs `0` in `c32-7m` on this draw) and lost `pvlib_1606` and `sqlfluff_2573` to **single-turn `3,876–3,998` thought-token spirals** (`~125s` spent on one LLM turn!).

---

## 2. Deep-Dive Finding 2: The Invisible Killed In-Flight LLM Turn at `time_cap` (Why `thinking_budget` Is the Real Mechanism)

Why did `c32-7m` hit the `315.0s` time cap with `patch_chars == 0` after only **`9` calls** on `pvlib_1707` (`last_event_s = 263.6s`), **`12` calls** on `pvlib_1193` (`last_event_s = 309.8s`), and **`20` calls** on `pvlib_1154` (`last_event_s = 225.1s`)? And why did `v2` hit the `360.0s` time cap after only **`10` calls** on `pvlib_1606` (`last_event_s = 247.2s`) and **`20` calls** on `pvlib_1165` (`last_event_s = 262.3s`)?

Inspecting the final step and `vllm_delta['vllm:generation_tokens_total']` across all `475` `v2` episodes, `70` `c32` episodes, and `40` `20261026-c32-7m` episodes reveals a critical mechanism that `sizing.py` and `FRONTIER_2026-10-26.md` missed:

1. **`99.3%` (`150 / 151`) of time-capped `v2` episodes and `95.7%` (`22 / 23`) of time-capped `c32` episodes (`10 / 10` in yesterday's screen) had `last_step_has_obs == True`:**
   - They were **not** waiting on `pytest` or a hung shell command when the session timeout fired.
   - They were waiting on **an in-flight vLLM generation (often preceded by a context compaction)** that got cancelled mid-stream by the session timeout and therefore **never appeared in `trace.json` (`steps`)**!
2. **Proof from `vllm:generation_tokens_total` on yesterday's screen:**
   - On `pvlib_1154`, `c32-7m`'s 20th tool call finished at `225.1s` (`89.9 seconds` before the `315.0s` deadline). Why did the episode time out at `315.0s` without logging step 21? Because `vllm:generation_tokens_total` recorded **`20,269` generated tokens** for the `pvlib_1154` task window vs `13,538` completion tokens in both arms' traces — proving vLLM spent the final **`89.9 seconds` (`225.1s -> 315.0s`) decoding `~4,900` tokens** (compaction + a runaway `~3,000`-token thinking turn) before the `315.0s` clock killed it!
   - On `pvlib_1606`, `v2`'s 10th tool call finished at `247.2s`, and vLLM spent the next **`112.8 seconds` (`247.2s -> 360.0s`)** decoding an in-flight `~3,500`-token thinking turn (`4,675` unrecorded vLLM tokens in the window) on top of an earlier **`3,998`-token (`~127s`)** thinking turn!
   - On `pvlib_1707`, `c32-7m` burned **`4,098` thought tokens (`141.9s` above `1024`)** on two completed turns, finished call `9` at `263.6s`, and then died **`51.4 seconds` into Turn 10 (`263.6s -> 315.0s`)**!
3. **Why this changes the `thinking_budget: 1024` (`k1024`) calculus:**
   - At `0.0318 s/token` on Kaggle 4xL4, a single `4,096`-token thinking turn takes **`~130.2 seconds`** (`> 2 minutes` — over `41%` of an entire 7-minute episode spent on a single turn!).
   - Capping `thinking_budget` at `1024` bounds the thinking decode of any single turn to **`~32.5 seconds`** (`-97.7 seconds` max per-turn stall reduction).
   - That is why in `notes_think` (`v2-think2048`), lowering `thinking_budget` from `4096` to `2048` cut `time_cap` episodes in half (`8 -> 4`), eliminated all `>= 60s` killed in-flight tails (`26/151` in `v2` $\rightarrow$ `0/4` in `think2048`), and achieved **`-4.9%` realized agent time** (`80.7%` of the `-6.07%` `all_rows` upper bound, more than double the `-2.24%` `uncapped_rows` bound).

---

## 3. Deep-Dive Finding 3: The `thinking_budget: 1024` Solve-Risk vs Time-Saving Tradeoff & Locked Pre-Run Predictions

While `thinking_budget: 1024` attacks the exact runaway-thinking stalls that cause `time_cap` deaths, we must be clear-eyed about its **episode-level exposure on solved episodes**:

- **The Denominator Illusion in `sizing.json`:** Reporting that `B=1024` clips "`5.3%` of `v2` calls (`4.2%` of `c32` calls)" divides a once-per-episode synthesis event by ~25 routine `read_file`/`grep` calls. At the **episode level**, `B=1024` clips at least one **pre-edit** LLM turn in:
  - **`79 / 134` (`59.0%`)** of historical solved `v2` episodes (`48%` of those clipped calls occur on Turns `6–15`, the primary root-cause synthesis and patch-construction turns);
  - **`11 / 21` (`52.4%`)** of historical solved `c32` episodes;
  - **`9 / 12` (`75.0%`)** of yesterday's solved `swing20` episodes in both `v2` and `c32-7m`.
- **Empirical calibration from `notes_think` (`v2-think2048`):**
  - On the `11` tasks in `notes_think` where `v2` had a call exceeding `2048` thought tokens, **`8 / 11` (`73%`) were already UNSOLVED by `v2`** (7 of them runaway `3,047–4,890` token stalls that hit `time_cap`).
  - Among the `3` solved `v2` tasks in `notes_think` that exceeded `2048` (`pvlib_1606`, `pydicom_800`, `pydicom_965`), `v2-think2048` solved `pvlib_1606`, lost `pydicom_800` (where `t2048` hit the `2048` cap), and lost `pydicom_965` (where `v2-rep` also failed and `t2048` peaked at `1402` tokens), while winning `marshmallow_1810` (`+1W / -1L` net `0` on cap-interacting solves).
- **Locked Result-Blind Predictions ([`GOOGLE_PREDICTION_2026-10-27.json`](GOOGLE_PREDICTION_2026-10-27.json)):**
  1. **`optA` (`v2-k1024` vs `ext-budgetaware-v2` on `swing20`):**
     - **Predicted Net Solves:** **`0`** (plausible range `-2` to `+2`: `-1` to `-2` pre-edit synthesis truncation losses offset by `+1` to `+2` rescues on `pvlib_1606` / `sqlfluff_2573` / `pvlib_1165` runaway-thinking timeouts).
     - **Predicted Stable-Task Losses:** **`0`**.
     - **Predicted Summed Agent-Time Change:** **`-8.5%`** (plausible range `-5.5%` to `-11.5%`, calibrated from `swing20` `ub_all = -13.25%` and `ub_uncapped = -7.14%`).
     - **Predicted Rule Verdict:** **`ADVANCE`** (or `INCONCLUSIVE` if net solves lands at `-1`).
  2. **`optB` (`v2-c32-7m-k1024` vs `v2-c32-7m` on `swing20`):**
     - **Predicted Net Solves:** **`+1`** (plausible range `-1` to `+3`: `k1024` directly prevents the `89.9s` and `141.9s+51.4s` single-turn thinking stalls that killed `c32-7m` before editing on `pvlib_1154` and `pvlib_1707` under the tight `315s` cap).
     - **Predicted Stable-Task Losses:** **`0`**.
     - **Predicted Summed Agent-Time Change:** **`-7.5%`** (chained duration vs `v2`: `0.9146 × 0.925 = 0.846 <= 0.95`).
     - **Predicted Rule Verdict:** **`ADVANCE`**.
  - *(Fallback note if `1024` shows net solve loss $\le -2$ due to `59%` pre-edit truncation exposure: `thinking_budget: 1536` or `2048` cuts pre-edit solved-episode exposure down to `42.5%` / `30.6%` on `v2` and `33.3%` / `19.0%` on `c32` while still preventing every `3,000–4,096` token (`95–130s`) death spiral.)*

---

## 4. Schedule & Quota Audit: Don't Let `6.78` GPU Quota-Hours Expire Unused Before Friday!

Both Monday evening's runbook ([`eval/dev-loop/20261030-friday/README.md`](../../eval/dev-loop/20261030-friday/README.md)) and Codex's Tuesday note ([`CODEX_RECONCILIATION_2026-10-27.md`](../strategy-reset-20261026/CODEX_RECONCILIATION_2026-10-27.md) §5) overlook a critical calendar arithmetic fact:

1. **Kaggle's 30-hour weekly GPU quota does NOT roll over:**
   - Current balance: **`6.7803` GPU hours remaining** (`hosted-metadata-20261027T145242Z.json`).
   - Reset timestamp: **`2026-10-31 00:00:00 UTC` (`Friday, 30 Oct 2026 at 18:00 MDT`)**.
   - Any portion of the `6.7803` hours left unspent at Friday 18:00 MDT **evaporates**.
2. **`optA` (`v2` vs `v2-k1024` on `swing20`) fits inside today's `6.7803` hours with `>1.7h` safety margin, and is already pre-approved in every branch:**
   - Per Owner Decision 2 ([`eval/dev-loop/20261027-thinking-light/README.md`](../../eval/dev-loop/20261027-thinking-light/README.md) lines 123–136), **`optA` runs first in every branch** regardless of whether `57671612` finishes or times out.
   - Yesterday's 20-task `swing20` screen (`c32-7m` vs `v2`) consumed **`4.11` quota-hours** (`1.97` wall hours). Because `v2-k1024` generates fewer tokens than `v2`, `optA` is expected to consume **`~3.9–4.1` quota-hours**, and its hard `execution_cap_minutes: 145` (`2.417` wall hours $\approx 5.05$ quota-hours) is still **`1.73` quota-hours below `6.7803`**.
3. **Running `optA` today solves the Friday confirmation quota overflow (`31.5h > 30.0h`):**
   - As Codex noted, running `optA` (`5.05h` cap) + `2x confirm-full54` (`2 × 13.25h = 26.5h` cap) after Friday's reset totals **`31.55` cap quota-hours** (`26.9h` expected), exceeding Friday's `30.0h` cap!
   - By running `optA` **today (Tuesday)** out of the expiring `6.7803` hours:
     - We get the `v2` vs `v2-k1024` readout **today** (3 days early) at **zero cost** to Friday's 30h reset;
     - If `57671612` times out today, we can then use Friday's fresh `30.0h` for `optB` (`c32-7m` vs `c32-7m-k1024`, `~4.0h`) + a 54-task confirmation of the winner (`~22h`);
     - If `57671612` finishes today, Friday's full `30.0h` comfortably covers `2x confirm-full54` (`~22.8h` expected, `26.5h` cap $\le 30.0h$).

---

## 5. Verification of Confirmation Readout Gate Defects (`eval/dev-loop/20261030-friday/readout_friday.py`)

We independently verified the 5 defects in [`eval/dev-loop/20261030-friday/readout_friday.py`](../../eval/dev-loop/20261030-friday/readout_friday.py) flagged by Codex:
1. **Dynamic panel overwrite (`line 39`):** `base.PANEL = sorted({t for (_, t) in raw})` replaces the 54-task manifest (`FULL54`, defined on `line 31` as `screen_tasks.json`, which itself is a dict of keys `note`, `sources`, `swing20`, etc., not a 54-task list!) with whatever tasks happened to appear in `raw`. A truncated run with 5 tasks would be marked `complete: True`.
2. **Single-run / partial-confirmation bypass (`lines 75–79`):** `done = [r for r in results if r.get('complete')]` silently drops an incomplete second confirmation run and can award `CONFIRMED` on a single run (`len(done) == 1`).
3. **Evaluator flags (`exit 2/4`) ignored in verdict (`lines 46–54, 75–79`):** Neither `thinking_verdict` nor `confirm` blocks or checks `sensitivity_without_flagged` when `flagged_tasks` is non-empty.
4. **Unchecked duration regression in `WALL-SAFE EQUIVALENT` (`line 79`):** `confirm` labels `net in [-2, +2]` as `WALL-SAFE EQUIVALENT` even if `c32-7m` is slower than `v2`.
5. **Unweighted list of per-run duration percentages (`line 78`):** Reports `per_run_duration_change_pct` instead of pooled duration ratio across both 54-task runs.

**Recommended CPU-only fix (before any Friday run):** Load the exact 54-task list from `confirm-full54-c327m-vs-v2/dataset/queue.json` (`cfg['tasks']`), require `len(results) == 2` and `len(done) == 2` for `confirm`, require `all` and `sensitivity_without_flagged` to agree on the verdict threshold, and require pooled duration ratio $\le 0.97$ for `WALL-SAFE EQUIVALENT`.

---

## 6. Recommended Action Plan for Today (Tuesday, 2026-10-27)

1. **Watch `57671612` (`ext-budgetaware-v2` anchor, now at `~23h` elapsed) to terminal status (`COMPLETE`):**
   - **If `57671612` finishes with a score:** Execute the pre-approved single upload of `v2-c32-7m` (`eval/packages/v2-c32-7m-20261026/submission.zip`, SHA-256 `12034feb341912684c63cea492ffc29e18d0fd2e3b5f727961ca8ac9eca20b6d`) via `dev/exploratory_upload.py`.
   - **If `57671612` times out (`exceeded allowed runtime`):** Do **not** upload `v2-c32-7m` (`28c/8m` already failed the wall on our scorer assignment; wait for the `k1024` screen before spending the next upload slot).
2. **Use `~4.0h` of this week's expiring `6.78h` Kaggle GPU quota TODAY to run `optA` (`v2` vs `v2-k1024` on `swing20`):**
   - Or, if `57671612` resolves as a **timeout** before launch and the owner prefers to test the faster parent directly, run **`optB` (`v2-c32-7m` vs `v2-c32-7m-k1024` on `swing20`)** today using the expiring `6.78h` quota (`~3.9h` expected), since `v2-c32-7m-k1024` combines the `-8.54%` duration cut of `c32-7m` with the `-7.5%` thinking-budget cut (`~0.85x` of `v2` duration) and directly rescues `c32-7m`'s empty-patch timeouts (`pvlib_1707`, `pvlib_1154`).
3. **Repair `eval/dev-loop/20261030-friday/readout_friday.py` (CPU-only)** so its completeness, flag-sensitivity, and pooled-duration gates are airtight ahead of the weekend confirmation runs.
