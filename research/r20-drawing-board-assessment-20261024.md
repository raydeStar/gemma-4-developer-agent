# R20: Back to the Drawing Board — Quantitative Synthesis of 1,726 Runs & Narrowed Sprint Plan

**Date:** 2026-10-24 (Morning Assessment — Google Antigravity)
**Status:** Research & Sprint Planning Only (0 GPU minutes, 0 model calls, $0 cloud spend)
**Target:** Move from `0.22` (`ext-budgetaware-v2` development reference) to `0.24–0.25` (`+2` to `+3` net tasks on a ~54–58 task public split).
**Companion Documents:**
- Self-contained multi-model brief: [`BRIEF_FOR_ADVISORS_2026-10-24.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/BRIEF_FOR_ADVISORS_2026-10-24.md)
- Parallel Codex strategy reset & literature audit: [`research/strategy-reset-20261024/ASSESSMENT_AND_SPRINTS.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/research/strategy-reset-20261024/ASSESSMENT_AND_SPRINTS.md) and [`research/strategy-reset-20261024/CONSENSUS.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/research/strategy-reset-20261024/CONSENSUS.md)

---

## 1. Executive Summary: Why a Week of Experiments Failed to Beat `0.22`

Over the past week, we evaluated more than a dozen candidate modifications against [`submissions/ext-budgetaware-v2`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/submissions/ext-budgetaware-v2/agent.yaml) across **`918` Full54 task-runs** (`7` base `v2` Full54 runs = `378` episodes; `10` variant Full54 runs = `540` episodes), **`808` training-pool runs** (`202` tasks $\times$ `2` seeds each for `v2` and `v5l`), and **`5` bounded micro-diagnostics** (`R15`–`R19`). **Not one candidate beat `ext-budgetaware-v2` on Full54.**

By cross-tabulating all `1,726` episodes against the exact `swegemma 0.2.11` / `adk-submission 0.2.13` runtime contract ([`official-HARNESS_README.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/eval/dev-loop/20261022-1838-source-ranges/official-HARNESS_README.md)), we can finally resolve the contradiction between our earlier internal reports and explain why every prior sprint failed:

1. **Reconciling the Two Competing Failure Taxonomies (`Cat A` vs `Cat C`):**
   - Earlier reports appeared to disagree on whether `v2` fails primarily by **running out of calls/time with no source patch (`Cat A`)** (`R14`/`R15`) or by **submitting a completed but wrong source patch (`Cat C`)** (`R16`–`R19`).
   - Both numbers were right, because they were looking at **different task cohorts**:
     - **Cohort 1 — The `24` Ever-Solved Full54 Tasks (`168` base `v2` runs, `87` solved = `51.8%`):** When `v2` completes a tracked source edit on a task within its capability, **it solves the task `87 / 104 = 83.7%` of the time**. When it fails on a Cohort 1 task (`81` failures, or **`11.57` missed tasks per 54-task run**), **`71.6%` (`58 / 81`, or `8.29` tasks/run) are `Cat A` (`no_source_edit`)**, `7.4%` (`6 / 81`) are `Cat B` (`mid-fix timeout`), and only **`21.0%` (`17 / 81`, or `2.43` tasks/run) are `Cat C` (`wrong_completed_patch`)** — and `10` of those `17` Cohort 1 `Cat C` failures come from just two tasks (`marshmallow_1702` `6/7` and `sqlfluff_4151` `4/7`).
     - **Cohort 2 — The `30` Never-Solved Full54 Tasks (`210` base `v2` runs, `0` solved):** Here the model lacks the domain/architectural knowledge to solve the task, so in **`51.0%` (`107 / 210`, or `15.29` tasks/run)** it edits the target file early, passes a weak/non-asserting check, and submits a wrong patch (`Cat C`). Pooling Cohort 2 (`107` `Cat C`) with Cohort 1 (`17` `Cat C`) created the illusion that `Cat C` dominates reachable tasks.
     - **Training Pool Cross-Check (`202` tasks, `808` runs of `v2` + `v5l`):** Across the `41` recoverable training tasks (`26` `v2` `1/2` split tasks + `15` tasks solved by `v5l` where `v2` went `0/2` = `56` losing `v2` episodes), **`24 / 56` (`42.9%`) failed with zero tracked source edits (`Cat A`)** and **`30 / 56` (`53.6%`) edited the exact same source file as the winning run (`Cat C`)**.
2. **Why Every Prior Attempt to Fix `Cat A` or `Cat C` Failed:**
   - **`v2-cproof` (`v2-act`: `20` vs `25` across two Full54 trials, `4W / 9L`):** Tried to cure `Cat A` by instructing the model: *"If any tool result contains `"budget_warning"` and you have not yet edited a source file, stop all reading and searching and make your best-guess source edit on your very next call."* In `swegemma`, `"budget_warning"` appears automatically at **`remaining_tool_calls <= 10` (`18/28` calls used)** — which coincides with `EventsCompactionConfig` (`compaction_interval=15`, `token_threshold=14,336`, `event_retention_size=5`) wiping out earlier `read_file` outputs! Forbidding even **one** `read_file` after `"budget_warning"` forced the model on `pydicom_1050` (`7/7` in `v2`) to guess `old_string` from post-compaction memory, fail `edit_file`, and lose a guaranteed solve.
   - **Host-Level Source Retention (`bounded_source.py` / `source_ranges` / `source_refresh`):** `adk-submission 0.2.13` is a **strictly declarative YAML compiler** (`compile_submission`). It rejects agent-level plugins, `events_compaction_config`, and Python `before_model_callback` hooks (`run_agent_sandbox` provides no host callback registry). When repackaged as an optional ADK skill (`source-refresh-skill`), Gemma never invoked the skill (`0` activations in live testing).
   - **Heavy Prompt Checklists & Independent Reviewers (`v2-contract`, `R16`, `R18`):** Adding multi-point review rules or a second reviewer pass either increased per-turn thinking tokens (`2,000–4,000` tokens = `65–125s` at `~31 tok/s`, causing wall-clock timeouts) or failed to beat `2/8 -> 3/8` catches (`R16` independent review gate FAIL, with `2` truncated outputs).
   - **LoRA RFT on `W4A16` (`v2-rft-r1`: `15` vs `20` over two Full54 trials, `3W / 8L`):** Serving a BF16 LoRA adapter on top of `gemma-4-31b-it-qat-w4a16-ct` in vLLM (`tensor_parallel_size=4`) incurs a heavy runtime throughput penalty (`~30–45%` slower generation), turning borderline multi-step tasks into `8`-minute timeouts.

---

## 2. Exact Architecture & Constraints (`swegemma 0.2.11` / `adk-submission 0.2.13`)

From [`official-HARNESS_README.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/eval/dev-loop/20261022-1838-source-ranges/official-HARNESS_README.md), every candidate must operate strictly within the supported submission surface:

| Layer | Fixed by `swegemma` Host | Configurable in `submission.zip` |
| :--- | :--- | :--- |
| **Compiler & Security** | Declarative YAML only (`compile_submission`). No `agent.py`, no plugins, no host `CallbackRegistry`. | `agent.yaml`, `sub_agents/*.yaml`, `prompts/*.md`, `configs/*.yaml`, `eval_config.yaml`, `skills/*`, `adapters/*`. |
| **Model & Serving** | 4x NVIDIA L4 (`96 GB` VRAM), vLLM `tp=4`, `max_model_len=32768`, single declared model rule. | `model: gemma-4-31b-it-qat-w4a16-ct`, `sampling.yaml` (`temperature`, `top_p`, `max_output_tokens`, `thinking_budget`, `include_thoughts`). |
| **Per-Task Budgets** | Total 12h hosted notebook cap (including container setup, excluding Phase 2 verification). | `eval_config.yaml`: `timeout_seconds` (`240` in `v2`), `max_tool_calls` (`28` in `v2`), `max_time_minutes` (`8` in `v2`), `max_turns` (`80` in `v2`). |
| **Context Compaction** | `EventsCompactionConfig(compaction_interval=15, overlap_size=2, token_threshold=14336, event_retention_size=5)`. | Cannot override `EventsCompactionConfig` in `agent.yaml`. Can use `AgentTool(skip_summarization=true)` or sandboxed `skills/` scripts. |
| **Built-in Tools** | 9 tools in `ToolRegistry`: `run_command`, `read_file` (`150` lines / `10k` chars cap), `edit_file` (3-tier `exact`/`flexible`/`regex` matcher), `write_file`, `get_status` (free), `submit_patch` (free), + 3 graph tools. Automatic `"budget_warning"` injected when `remaining_tool_calls <= 10`. | Which subset of the 9 tools are listed under `tools:` in `agent.yaml` (note: declaring the 3 graph tools causes `build_agent_prompt` to append `## Code Intelligence Tools` to the initial user prompt!), plus any `skills/` (`run_skill_script`). |
| **Patch Extraction** | `git add -N . && git diff --binary _swegemma_baseline`, then `strip_protected_files_from_patch` (strips `test_*.py`, `*_test.py`, `tests/**`, `conftest.py`, `pytest.ini`, `pyproject.toml`, etc.). | **Gotcha:** Untracked files in `/workspace` that do NOT match `test_*.py` / `*_test.py` / `tests/**` (such as `repro.py`, `check.py`, `debug.py`) are **NOT stripped** by `strip_protected_files_from_patch` and pollute `agent_patch`! |

---

## 3. Quantitative Forensic Audit Across 1,726 Episodes

### 3.1 Full54 Matrix: `7` Base `ext-budgetaware-v2` Runs (`378` Episodes)
Across the `7` completed Full54 runs of base `ext-budgetaware-v2`:
- **Run scores:** `11, 12, 12, 12, 13, 13, 14` out of `54` $\rightarrow$ **Mean `12.43 / 54` (`23.0%`), SD `0.90` tasks**.
- **Task solvability tiers across the `54` tasks:**
  - **Tier 1 — Rock-Solid (`7/7` solved): `8` tasks** (`astropy_13033`, `chardet_257`, `cloudpickle_292`, `dask_5620`, `flit_396`, `marshmallow_1359`, `pydicom_1050`, `sqlfluff_1625`).
  - **Tier 2 — High-Probability Intermittent (`4/7` to `6/7` solved): `7` tasks** (`pydicom_1256` `6/7`, `pvlib_1165` `6/7`, `pydicom_1458` `5/7`, `pvlib_1160` `4/7`, `pydicom_965` `4/7`, `sqlfluff_5206` `4/7`, `astropy_14995` `4/7`).
  - **Tier 3 — Low-Probability Intermittent (`1/7` to `3/7` solved): `9` tasks** (`chardet_279` `2/7`, `dask_11628` `1/7`, `joblib_1393` `1/7`, `marshmallow_1702` `1/7`, `pvlib_1606` `1/7`, `pydicom_1663` `1/7`, `requests_2148` `1/7`, `sqlfluff_4151` `1/7`, `xarray_4684` `1/7`).
  - **Tier 4 — Never Solved by Base `v2` (`0/7` solved): `30` tasks** (of which `3` were solved by at least one historical variant: `pvlib_1738` by `v5l`/`budgetfit`/`v2-12b`, `astropy_14365` by `v5i`/`v2-rft`, `sqlfluff_2419` by `v2-12b`/`v2-pb38`).

### 3.2 Cohort 1 (`24` Ever-Solved Tasks) vs Cohort 2 (`30` Never-Solved Tasks)

| Metric / Failure Mode | All `54` Tasks (`378` runs) | **Cohort 1: `24` Ever-Solved (`168` runs)** | **Cohort 2: `30` Never-Solved (`210` runs)** |
| :--- | :--- | :--- | :--- |
| **Resolved Episodes** | `87 / 378` (`23.0%`, `12.43/54`) | **`87 / 168` (`51.8%`, `12.43/24`)** | `0 / 210` (`0.0%`) |
| **Unresolved Episodes** | `291 / 378` (`77.0%`, `41.57/54`) | **`81 / 168` (`48.2%`, `11.57/24`)** | `210 / 210` (`100.0%`) |
| **Cat A: No Tracked Source Edit** (`101` empty + `23` untracked `repro.py` only) | `124 / 291` (`42.6%`, `17.71/54`) | **`58 / 81` (`71.6%`, `8.29/54` per run)** | `66 / 210` (`31.4%`, `9.43/54` per run) |
| **Cat B: Tracked Source Edit + Timed Out (`>=295s`)** | `43 / 291` (`14.8%`, `6.14/54`) | **`6 / 81` (`7.4%`, `0.86/54` per run)** | `37 / 210` (`17.6%`, `5.29/54` per run) |
| **Cat C: Tracked Source Edit + Finished Early + Failed Tests** | `124 / 291` (`42.6%`, `17.71/54`) | **`17 / 81` (`21.0%`, `2.43/54` per run)** | `107 / 210` (`51.0%`, `15.29/54` per run) |

### 3.3 The `202` Training Tasks (`808` Episodes: `2` Runs of `v2` vs `2` Runs of `v5l`)
Comparing `ext-budgetaware-v2` (`eval/lora-rft-20261020-v2gen/gen-{a,b}`) against `v5l` (`eval/lora-rft-20261016/gen-{a,b}`) across all `202` published training tasks:
- **`ext-budgetaware-v2`:** `59 / 202` (`29.2%`) in `gen-a`, `59 / 202` (`29.2%`) in `gen-b`; **`72 / 202` (`35.6%`) `pass@2`** (`46` solved `2/2`, **`26` split `1/2`**).
- **`v5l` (with `verify-fix` skill + `g4-edit` + `thinking_budget: 1024`):** `59 / 202` in `gen-a`, `60 / 202` in `gen-b`; **`73 / 202` (`36.1%`) `pass@2`** (`46` solved `2/2`, **`27` split `1/2`**).
- **Combined Union (`v2` OR `v5l`):** **`87 / 202` (`43.1%`)** — `15` tasks solved by `v5l` where `v2` went `0/2`, and `14` tasks solved by `v2` where `v5l` went `0/2`.
- **Anatomy of the `56` Recoverable `v2` Losses (`26` `v2` split losses + `30` `v5l`-only task losses):**
  1. **Cat A (`No Tracked Source Edit`):** **`24 / 56` (`42.9%`)** (`18` completely empty + `6` polluted with untracked `repro.py` only).
  2. **Cat C (`Edited Exact Same Target Source File as Winner, Failed Tests`):** **`30 / 56` (`53.6%`)** (`28` finished with plenty of budget left; `2` timed out).
  3. **Edited Wrong File:** Only **`2 / 56` (`3.6%`)**! Localization is **not** the bottleneck (`96.4%` of edited recoverable losses localized the right file).

---

## 4. Trace-Level Root Causes of the Two Recoverable Bottlenecks

### Bottleneck 1: The "Call-29 Cliff" & Post-Compaction Amnesia (`Cat A`: `71.6%` of Cohort 1 Failures, `42.9%` of Training Recoverables)
Inspecting the exact step-by-step traces of `pvlib_1160`, `pvlib_1165`, `pydicom_965`, `pvlib_1738`, and `sqlfluff_5206` reveals a strikingly consistent mechanical failure:
1. By tool call 4–8, the agent has localized the exact target file (`pvlib/irradiance.py`, `pydicom/dataset.py`, etc.).
2. Because `v2`'s `prompts/system.md` tells the model to read small ~40-line regions, it issues 10–15 small `read_file` or `sed` calls across the target file and test file.
3. Around step 15–18 (`compaction_interval = 15` or `token_threshold = 14,336`), ADK's `EventsCompactionConfig` compacts the history (`event_retention_size = 5`), **deleting all earlier `read_file` outputs**.
4. Simultaneously, at tool call 18 (`remaining_tool_calls = 10`), `swegemma` begins injecting `"budget_warning": "Only X tool call(s) remaining (Y/Z used). Finalize your edits and call submit_patch soon."` into every tool result.
5. **Why `v2` fails at Call 28/29:**
   - `v2`'s `prompts/system.md` says `Calls 9-12: edit` and `Call 20 onward: no new exploration`, **but never mentions `"budget_warning"`**, and after compaction at step 15, the visible message history only has 5 retained events — so the model underestimates how many calls it has used and re-reads the file in small slices right up to call 28.
   - **In `pvlib_1160`, `pvlib_1165`, and `pydicom_965`, the model literally emits the winning `edit_file` call on Tool Call 29 (step 30/31), 1 call after `max_tool_calls: 28` expires!**
6. **Why `v2-cproof` (`v2-act`) failed when it tried to fix this:**
   - `v2-cproof` told the model: *"If any tool result contains `"budget_warning"` and you have not yet edited a source file, stop all reading and searching and make your best-guess source edit on your very next call."*
   - Because `"budget_warning"` starts at **10 calls remaining (`18/28` used)** — right when compaction (`interval=15`) just erased the earlier `read_file` output — forbidding even **one** `read_file` forced `pydicom_1050` to guess `old_string` from memory without refreshing the target lines!

### Bottleneck 2: Weak / Non-Asserting Verification & Untracked Scratch Pollution (`Cat C`: `53.6%` of Training Recoverables, `21.0%` of Cohort 1 Failures)
1. **Why `v2` submits incomplete fixes on the right file (`docformatter_177`, `flask_4575`, `packaging_73`, `pydicom_1636`, `sqlfluff_3436`):**
   - In `v2`, `57%–77%` of unresolved patched runs either run a diagnostic `python -c "print(...)"` snippet that exits `0` without asserting the expected value/edge case (`docformatter_177`), or skip running the nearest existing test function that catches caller regressions (`packaging_73`, `flask_4575`).
   - Conversely, in `v5l`, `packaging_73` (`version a` and `b`) was rescued when `verify-fix` (`diffcheck.py`) flagged `REGRESSION` on existing tests and the agent repaired `_get_env` in 2 calls (`research/r19-20261023/VERIFY_FIX_COMPARISON_2026-10-23.txt`).
2. **Why Untracked Scratch Files Pollute `v2` Patches (`23` Full54 runs + `14` of `404` training runs):**
   - `swegemma`'s `strip_protected_files_from_patch` automatically strips `test_*.py`, `*_test.py`, and `tests/**`, **but does NOT strip `repro.py`, `check.py`, or `debug.py` in `/workspace`**. Whenever an agent writes `repro.py` and hits the call/time cap before deleting it, `git add -N .` sweeps `repro.py` into `agent_patch`.

---

## 5. Narrowing the Solution Space: Two Independent Hypotheses & Decisive Tests

Notice that the two independent assessments conducted this morning (Codex's [`ASSESSMENT_AND_SPRINTS.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/research/strategy-reset-20261024/ASSESSMENT_AND_SPRINTS.md) and this `R20` quantitative audit) isolate the **exact two surviving causal mechanisms** that fit `adk-submission` / `swegemma`:

### Track A (Codex / R19 Lead — Targets `Cat C` Same-File Incomplete Repairs):
- **Mechanism:** Replace `v2`'s weak diagnostic `python -c` verification with **asserted public-behavior + caller-compatibility feedback** (derived from `v5l`'s `verify-fix` precedent, without `v5l`'s `g4-edit` overhead) inside the existing `28`-call / `8`-minute budget.
- **Immediate Cheapest Falsifying Test (Sprint 1A — Already Designed in [`research/r19-20261023/ACTION_TEST_DESIGN.json`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/research/r19-20261023/ACTION_TEST_DESIGN.json)):**
  - `2` already-exposed tasks (`docformatter_177`, `flask_4575`) $\times$ `2` states (certified defective vs working patch) $\times$ `2` feedback forms (diagnostic print exiting `0` vs explicit `assert` exiting non-zero) = **`8` short continuations ($\le 16$ model calls total, `10`-minute local GPU cap)**.
  - **Gate:** Asserted feedback must repair both defective states, preserve both working states, and beat diagnostic feedback by $\ge 1$ task with `0` invalid/truncated outputs. If it fails, park `Cat C` verification changes immediately.

### Track B (Antigravity / R20 Lead — Targets `Cat A` Call-29 Cliff & Untracked Scratch Pollution on Cohort 1):
- **Mechanism:** Rescue the **`8.29` tasks/run of Cohort 1 `Cat A` (`no_source_edit`) losses** where the agent localizes the right file, loses `read_file` context at step 15 (`EventsCompactionConfig`), and hits `max_tool_calls` on Call 29 right as it emits `edit_file`, **without** triggering `v2-cproof`'s Call-18 read ban or adding deliberation bloat:
  1. **`eval_config.yaml` Call-Cliff Relief (`max_tool_calls: 28 -> 32` while keeping `max_time_minutes: 8`, `timeout_seconds: 240`):**
     - Why? On Call-29 failures (`pvlib_1160`, `pvlib_1165`, `pydicom_965`), the agent still has `2–5` minutes of wall-clock time left when `max_tool_calls: 28` aborts its winning edit on Call 29! Furthermore, because `swegemma` injects `"budget_warning"` at `remaining_tool_calls <= 10`, shifting `max_tool_calls` from `28` to `32` moves `"budget_warning"` from **Call 18 (right on top of the step-15 compaction)** to **Call 22** (giving the agent calls 16–21 after compaction to re-read the target region naturally before `"budget_warning"` fires!).
  2. **1-Read Post-Warning Rule + `/tmp/test_repro.py` Rule (2-line surgical edit in `prompts/system.md`):**
     - Instead of `v2-cproof`'s fatal rule (*"stop all reading and searching and make your best-guess source edit on your very next call"*), specify:
       - *"When `"budget_warning"` (`<=10` calls remaining) appears and you have not yet edited a source file, do at most ONE `read_file` on the target source region to confirm exact lines, then call `edit_file` immediately on the next call."* (Prevents `pydicom_1050`'s blind post-compaction edit failure!)
       - *"Never create scratch files in `/workspace` (or name any temporary script `/tmp/test_repro.py` so `git diff` ignores it)."* (Eliminates untracked `repro.py` patch pollution even on hard timeout, since both `/tmp/` and `test_*.py` are ignored by `swegemma`!)
- **Immediate Cheapest Falsifying Test (Sprint 1B — 8-Task Call-29 + Canary Paired Screen):**
  - Test `v2` (`28` calls) vs `v2-call32-1read` (`32` calls + 1-read post-warning rule) on a **frozen 8-task micro-panel** (`4` Call-29/compaction-cliff tasks: `pvlib_1160`, `pvlib_1165`, `pydicom_965`, `sqlfluff_5206` + `4` Canary tasks including `pydicom_1050` that `v2-cproof` broke).
  - **Gate:** Must convert $\ge 2$ of the `4` Call-29 tasks into passing patches, suffer **0 losses on the 4 Canary tasks (`pydicom_1050` must pass)**, and keep mean wall-clock time within $\le +5\%$ of base `v2` (`< 4.0` min/task so the 12-hour hosted budget is never threatened).

---

## 6. Recommended Sprint Sequence (Pending Multi-Model Advisor Consensus)

1. **Sprint 0 (Now — Zero Compute):**
   - Run [`BRIEF_FOR_ADVISORS_2026-10-24.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/BRIEF_FOR_ADVISORS_2026-10-24.md) (and/or [`research/strategy-reset-20261024/ADVISOR_BRIEF.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/research/strategy-reset-20261024/ADVISOR_BRIEF.md)) across Google, OpenAI, and Anthropic SOTA models.
   - Record all three model responses in [`research/strategy-reset-20261024/CONSENSUS.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/research/strategy-reset-20261024/CONSENSUS.md) and lock in the single highest-priority Sprint 1 diagnostic.
2. **Sprint 1 (Cheapest Discriminating Micro-Gates — Local GPU / Bounded Allocation):**
   - **Sprint 1A (`R19` 16-Call Action Test, `~10` min GPU):** Tests whether explicit `assert` failure signals on `docformatter_177` and `flask_4575` cause Gemma 31B to repair `Cat C` defective source patches without harming working patches.
   - **Sprint 1B (`Cat A` Call-29 Cliff / 1-Read Post-Compaction Gate, 8 tasks):** Tests whether shifting `max_tool_calls: 28 -> 32` + allowing 1 refreshing `read_file` on `"budget_warning"` rescues `pvlib_1160` / `pvlib_1165` / `pydicom_965` while preserving `pydicom_1050`.
3. **Sprint 2 (12–16 Task Stratified Paired Screen + Exact Repeat):**
   - Only the surviving mechanism from Sprint 1 advances to a 12–16 task stratified development screen (with 4 historical `7/7` controls and 8–12 target opportunities across $\ge 4$ repos). Must achieve $\ge +2$ net task wins across $\ge 2$ repos, `0` control losses, and repeat the gain on an unchanged second pass.
4. **Sprint 3 (Broad Eligibility Confirmation & `PROMOTION_POLICY.md` Gate):**
   - Only a repeated Sprint 2 winner enters broad W4A16 parity confirmation, `B00` paired screen/repeat, and disjoint validation before any hosted upload is considered.


---

## 7. Three-Model Reconciliation (Google Antigravity vs Anthropic Claude Opus 5.5 vs OpenAI Codex)

After completing Sections 1–6 above, we inspected the parallel assessments written this morning by **OpenAI Codex** ([`research/strategy-reset-20261024/ASSESSMENT_AND_SPRINTS.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/research/strategy-reset-20261024/ASSESSMENT_AND_SPRINTS.md)) and **Anthropic Claude Opus 5.5** ([`research/r20-reset-20261024/ASSESSMENT_AND_PLAN_2026-10-24.md`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/research/r20-reset-20261024/ASSESSMENT_AND_PLAN_2026-10-24.md)), and performed a static CPU code audit of the pinned **`google_adk-1.36.1`** and **`swegemma-0.2.11`** wheels to test Claude's `ParallelAgent` hypothesis (`M2`).

### 7.1 Where All Three Models Agree (Hard Consensus)
1. **Park Prompt Tweaks, Checklists, Scout/Fixer Pipelines, Locator Skills, and Current W4A16 LoRA RFT:** All three models independently concluded that adding instructions, roles, or unmerged W4A16 LoRA adapters costs more wall-clock time / tool calls than it buys under the saturated 12-hour hosted limit.
2. **Adopt the Two-Slot Final Selection Strategy Immediately (`0` Compute Cost):** Per host confirmation ([discussion 752220](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752220)), the private leaderboard takes the **better of 2 selected submissions**. Slot 1 should lock in a safe, hosted-verified `v2`-class bundle; Slot 2 should be a higher-upside / decorrelated bundle.
3. **One Mechanism at a Time Behind Cheap Falsifying Gates:** Do not launch full54 sweeps on untested ideas; gate every mechanism on a cheap, pre-registered micro-diagnostic first.

### 7.2 Where Google (Antigravity) and Anthropic (Claude) Agree Against OpenAI (Codex): Target Pool (`Cat A` vs `Cat C`)
- **Independent Quantitative Convergence:**
  - **Claude (6 Full54 `v2` runs):** On the `20` tasks ever solved in those 6 runs, failures split into **`4.67` empty patches/run** vs **`2.50` wrong non-empty patches/run** (`64%` of discordant pair losses are empty patches; trivial *"take Run A unless empty, else Run B"* reaches **`15.07 / 54` (`+2.24` tasks)** vs `12.83 / 54` single-run mean).
  - **Antigravity (7 Full54 `v2` runs + 202-task training pool):** On the `24` Ever-Solved Full54 tasks (`Cohort 1`), when `v2` completes a tracked source edit, **it solves the task `87 / 104 = 83.7%` of the time**. Of the `11.57` Cohort 1 failures per run, **`71.6%` (`8.29 / 54` per run: `5.00` strictly empty + `3.29` untracked `repro.py`-only diffs) are `Cat A` (`no_source_edit`)**, whereas only **`21.0%` (`2.43 / 54` per run) are `Cat C` (`wrong_completed_patch`)**.
  - **Verdict on Codex's `Cat C` Verification Lane (`R19`):** Using Codex's own formula ($\text{net gain} = q \times a \times r - h$), $q_{\text{Cat C}} = 2.43 / 54 = 4.5\%$. Even with optimistic $a = 0.75$ and $r = 0.40$, the maximum theoretical yield before regressions or timeout penalties is **`+0.73` tasks per 54 (`+0.013`)** — less than a third of the `+2.5` to `+3.0` target. Therefore, **rescuing `Cat A` (empty / no-tracked-edit episodes on reachable tasks) is the only pool large enough to deliver `+2` to `+3` tasks.**

### 7.3 Static CPU Audit of Anthropic's `ParallelAgent[primary, second]` Proposal (`google_adk-1.36.1` & `swegemma-0.2.11`)
To answer Claude's Question #5 and `M2` before spending GPU hours, we inspected the exact wheel source code in [`eval/harness-0213live-20261011/wheelhouse/google_adk-1.36.1-py3-none-any.whl`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/eval/harness-0213live-20261011/wheelhouse/google_adk-1.36.1-py3-none-any.whl) and [`scratch/sweg211/new/swegemma/harness/agent_runner.py`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/scratch/sweg211/new/swegemma/harness/agent_runner.py). We found **four concrete code-level hazards** that must be accounted for in `M2`:

1. **Hazard 1 — `ValueError` Crash in Post-Invocation Compaction When `root_agent` Is `ParallelAgent` (`google/adk/apps/compaction.py:445-458, 697-721`):**
   - In `swegemma`, `App` is configured with `EventsCompactionConfig(compaction_interval=15, overlap_size=2, token_threshold=14336, event_retention_size=5)` and `summarizer=None`.
   - When `runner.run_async()` finishes an invocation (e.g., before a continuation nudge or at turn completion), ADK's post-invocation compactor calls `_run_compaction_for_token_threshold(app, session, session_service)` (`compaction.py:705-712`) and `_run_compaction_for_sliding_window` (`compaction.py:715`), both of which pass **`agent=app.root_agent`** to `_ensure_compaction_summarizer(config=config, agent=app.root_agent)` (`compaction.py:445-458`):
     ```python
     if not isinstance(agent, LlmAgent):
       raise ValueError('No LlmAgent model available for event compaction summarizer.')
     ```
   - If `app.root_agent` is a `ParallelAgent` (or `SequentialAgent`) and `config.summarizer` was not already populated mid-turn by `CompactionRequestProcessor`, **ADK raises `ValueError: No LlmAgent model available for event compaction summarizer.`**!
2. **Hazard 2 — Cross-Branch Compaction Starvation (`google/adk/apps/compaction.py:378-395, 461-518` & `contents.py:328-482`):**
   - While `ParallelAgent` tags each branch's events with `branch="root.primary"` or `branch="root.second"`, **`_events_to_compact_for_token_threshold` (`compaction.py:474-490`) does NOT filter `session.events` by branch!**
   - When *either* branch pushes `prompt_token_count >= 14,336`, the compactor keeps only the last `event_retention_size = 5` events across the **combined** `session.events` list and replaces all earlier events from **both** branches with a single `compaction_event` whose `branch = None` (`compaction.py:513`, `contents.py:400`).
   - Because `compaction_event.branch` is `None`, `_is_event_belongs_to_branch` (`contents.py:616`) includes that mixed summary in **both** branches, AND if `second` emitted 4 of the last 5 events right before compaction, **`primary` loses all but 1 of its recent raw events** (because `_process_compaction_events` drops every raw event with `timestamp <= compaction.end_timestamp` before filtering by branch!).
3. **Hazard 3 — The `/workspace` Mid-Flight Clobber Race:**
   - Claude's `second` branch works in `/tmp/b`, never runs tests, and *"as its last step, copies its patch into `/workspace` only if `/workspace` is still unedited (`git diff --quiet`)."*
   - Because `second` skips testing, `second` will often finish around Call 10–12 ($t \approx 90\text{s}$) while `primary` is still on Call 7–9 reading `/workspace` (before `primary`'s first edit!). At $t = 90\text{s}$, `/workspace` IS still unedited (`git diff --quiet` is true), so **`second` will overwrite `/workspace` while `primary` is still running**, causing `primary`'s subsequent `edit_file` to fail or merge two conflicting patches!
   - **Fix if `ParallelAgent` is tested in `M2`:** `second` must **never** copy its patch into `/workspace` at the moment `second` finishes its edits. Instead, `second` should save `/tmp/b.patch` and run a background shell waiter (`nohup sh -c 'sleep 450; cd /workspace && git diff --quiet && git apply /tmp/b.patch' >/dev/null 2>&1 &`) OR wait until `remaining_time_seconds < 20` / `tool_calls_remaining <= 2` before checking `git diff --quiet`!
4. **Hazard 4 — Shared `max_tool_calls: 50` Breaks Single-Branch Stopping if One Branch Exits Early:**
   - If `second` finishes in 10 calls, `primary` inherits the remaining `40` calls (instead of `28`), delaying `"budget_warning"` (`remaining_tool_calls <= 10`) until Call 30 of `primary` and risking 8-minute timeouts on hard tasks.

### 7.4 Unified Sprint 0 / Sprint 1 Plan Across All Three Models

Because the three models' first diagnostic checks are cheap and use disjoint resources, we can execute a **unified, zero-waste Sprint 0 $\to$ Sprint 1 sequence** that tests all three hypotheses in order of expected value (`Cat A` before `Cat C`, and zero-bug single-agent `Cat A` alongside `ParallelAgent` `M1/M2`):

1. **Adopt Immediately (Consensus Across All 3 Models):**
   - Two-slot submission policy (Slot 1 = safe `v2`, Slot 2 = upside survivor).
   - Park heavy prompt rules, scout/fixer splits, locator skills, and unmerged W4A16 LoRA adapters.
2. **Gate 1 — Single-Agent `Cat A` Call-29 Cliff & Scratch-Hygiene Screen (Antigravity Lead — Zero ADK Multi-Agent Risk):**
   - **What it changes:** Keep single-agent `ext-budgetaware-v2`, set `max_tool_calls: 32` in `eval_config.yaml` (rescuing Call-29/30 edits and shifting `swegemma`'s `"budget_warning"` from Call 18 to Call 22, past step-15 compaction), and add the 2-line post-warning 1-read allowance + `/tmp/test_repro.py` scratch rule (`v2-call32-1read`).
   - **Test:** 8-task paired screen (`4` Call-29 cliff tasks: `pvlib_1160`, `pvlib_1165`, `pydicom_965`, `sqlfluff_5206` + `4` Canaries including `pydicom_1050`).
   - **Pass Gate:** $\ge +2$ net wins on Call-29 tasks, `0` Canary losses, and $\le +3\%$ mean wall-clock time.
3. **Gate 2 — `ParallelAgent` Hardware & Harness Feasibility Probes (`M1` + `M2`, Anthropic Lead):**
   - **`M1` (Kaggle 4×L4):** Measure batch-2 concurrent decode slowdown ($\le 10\%$ per-sequence slowdown required to proceed).
   - **`M2` (Local CPU/GPU):** Test `ParallelAgent` against the 4 code hazards identified in Section 7.3 (`_ensure_compaction_summarizer` `ValueError` on `ParallelAgent` root, cross-branch `event_retention_size=5` starvation, `/workspace` clobber race, and shared `max_tool_calls` bleed). If `M1` or `M2` fails, close `ParallelAgent` immediately.
4. **Gate 3 — Bounded `R19` 16-Call `Cat C` Action Diagnostic (Codex Lead — Optional 10-Min Local GPU Check):**
   - Run only as a 10-minute local GPU check on `docformatter_177` and `flask_4575` (`8` continuations, $\le 16$ calls); even if it passes, keep `Cat C` subordinate to `Cat A` because `Cat C`'s reachable Cohort 1 pool is only `2.43` tasks/run vs `Cat A`'s `8.29` tasks/run.
