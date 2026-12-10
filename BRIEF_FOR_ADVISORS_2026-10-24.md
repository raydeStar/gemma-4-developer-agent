# Advisor Brief — Gemma 4 31B SWE-bench Harness Competition (2026-10-24)

**Purpose:** Self-contained, zero-spin technical brief for independent review by **Google, OpenAI, and Anthropic SOTA models**. We have spent a week testing over a dozen ideas against our `0.22` development baseline (`ext-budgetaware-v2`) without beating it. We are pausing all execution this morning to establish **cross-model consensus on a single falsifiable mechanism and narrowed sprint funnel** to move from **`0.22`** toward **`0.24–0.25`** (`+0.02` to `+0.03` absolute resolution rate).

Companion workspace files:
- Quantitative cross-run synthesis (`1,726` episodes): `research/r20-drawing-board-assessment-20261024.md`
- Parallel strategy reset & literature register: `research/strategy-reset-20261024/ASSESSMENT_AND_SPRINTS.md`, `research/strategy-reset-20261024/ADVISOR_BRIEF.md`, `research/strategy-reset-20261024/SOURCES.md`

---

## 1. Competition Rules, Exact Runtime Architecture (`swegemma 0.2.11`), and What We Control

Every submission is a declarative agent bundle evaluated by the official **`swegemma` (`0.2.11`) / `adk-submission` (`0.2.13`) / `google-adk` (`1.36.1`)** stack on **4 $\times$ NVIDIA L4 GPUs (`96 GB` total VRAM)**.

### 1.1 What Is Fixed by the Host Scorer (`official-HARNESS_README.md`)
- **Declarative-Only Security Contract (`adk-submission`):**
  - Competitors **cannot** submit arbitrary host Python entrypoints (`agent.py`), ADK plugins, custom `events_compaction_config`, or host `before_model_callback` hooks (`run_agent_sandbox` passes an empty callback registry).
  - Submissions consist strictly of:
    1. `agent.yaml` (and optional `sub_agents/*.yaml` or `agent_tool` configs)
    2. `eval_config.yaml` (`timeout_seconds`, `max_tool_calls`, `max_time_minutes`, `max_turns`)
    3. `configs/sampling.yaml` (`temperature`, `top_p`, `max_output_tokens`, `thinking_config.thinking_budget`, `thinking_config.include_thoughts`)
    4. `prompts/*.md` (loaded via `!include`)
    5. Optional `skills/<name>/SKILL.md` + `scripts/*.py` (sandboxed Python scripts executed *inside* the task container via `run_skill_script` or `run_command`, which debit the central tool-call budget)
    6. Optional `adapters/<name>/` (PEFT LoRA `.safetensors`, `< 3 GiB` total unpacked archive limit)
- **Single Permitted Base Model:** All agents in a submission must share one base model from `ALLOWED_MODEL_NAMES` (we use **`gemma-4-31b-it-qat-w4a16-ct`**, served on vLLM with `tensor_parallel_size=4`, `max_model_len=32768`, `tool_call_parser="gemma4"`, `reasoning_parser="gemma4"`).
- **Total Evaluation Time Limit:** **12 hours total** on the hosted scorer (includes container setup and Phase 1 agent inference across the hidden test split; excludes Phase 2 verification). Final competition deadline: **2026-12-02 23:59 UTC**.
- **Automatic Context Compaction (`EventsCompactionConfig` on Host ADK `App`):**
  - Fixed at **`compaction_interval = 15`, `overlap_size = 2`, `token_threshold = 14,336`, `event_retention_size = 5`**.
  - When triggered (every ~15 events or when prompt tokens exceed `14,336`), raw tool outputs from older turns are dropped and replaced by a compressed summary; only the last `5` events are retained verbatim.
- **Built-in Tools (`SwegemmaContext.create_tools()`):**
  - 9 tools in `ToolRegistry`:
    - Charged (`@budget_gated`): `run_command` (`5,000` char stdout/stderr cap), `read_file` (`150` lines / `10,000` char cap), `edit_file` (3-tier `exact` $\to$ `flexible` $\to$ `regex` matcher), `write_file`, `get_code_neighbors`, `search_similar_code`, `get_code_subgraph`.
    - Free (`count_tool_call=False`): `get_status()`, `submit_patch()`.
  - **Automatic `"budget_warning"` Injection:** Whenever `budget.tool_calls >= 20` and `remaining_tool_calls <= 10` (e.g., from Call `18` of `28` onward), every tool response automatically appends:
    `"budget_warning": "Only X tool call(s) remaining (Y/Z used). Finalize your edits and call submit_patch soon."`
- **Patch Extraction & Protected-File Stripping (`submit_patch` & Fallback):**
  - Even if an agent times out or hits `max_tool_calls` without calling `submit_patch()`, the harness automatically runs `git add -N . && git diff --binary _swegemma_baseline` inside `/workspace`.
  - `strip_protected_files_from_patch` automatically strips diff hunks touching `test_*.py`, `*_test.py`, `tests/**`, `test/**`, `testing/**`, `conftest.py`, `pytest.ini`, `pyproject.toml`, `tox.ini`, `setup.cfg`.
  - **Critical Gotcha:** Any untracked scratch script created in `/workspace` whose filename does **not** match `test_*.py` / `*_test.py` (such as `/workspace/repro.py` or `/workspace/check.py`) is **NOT stripped** by `strip_protected_files_from_patch` and gets swept into `agent_patch` by `git add -N .`!

---

## 2. Current Reference Baseline (`ext-budgetaware-v2`)

- **Leaderboard Status:** Public top spot is **`0.24`** (`4` teams at `0.24`, ranks 5–40 at `0.22`). Our practical development comparator is Igor Zharov's imported **`ext-budgetaware-v2`** (`0.22` public; our own account's earlier hosted `budget-fit` submissions scored `0.15` and `0.12`).
- **`ext-budgetaware-v2` Configuration:**
  - `model`: `gemma-4-31b-it-qat-w4a16-ct`
  - `eval_config.yaml`: `timeout_seconds: 240`, `max_tool_calls: 28`, `max_time_minutes: 8`, `max_turns: 80`
  - `configs/sampling.yaml`: `temperature: 0.2`, `top_p: 0.95`, `max_output_tokens: 8192`, `thinking_budget: 4096`, `include_thoughts: true`
  - `agent.yaml`: Registers all 9 tools (including the 3 graph tools, even though `prompts/system.md` line 8 says *"Never use `search_similar_code`, `get_code_neighbors` or `get_code_subgraph`"*).
  - `prompts/system.md`: Instructs `Calls 1-8: locate and read. Calls 9-12: edit. You MUST have edited a source file by call 12... Calls 13-20: verify and correct. Call 20 onward: no new exploration. Check, fix, submit.`

---

## 3. What Last Week's 14 Experiments Ruled Out

| Tested Direction | Empirical Evidence | Why It Failed / Decision |
| :--- | :--- | :--- |
| **1. Forced early edit / Call-18 read ban (`v2-cproof` / `v2-act`)** | `20` solves vs `v2`'s `25` across two Full54 trials (`4W / 9L`) | Instructed: *"If any tool result contains `budget_warning` [which fires at 18/28 calls used] and you have not yet edited a source file, stop all reading and searching and make your best-guess source edit on your very next call."* Because compaction (`interval=15`, `14.3k` tokens) wipes out earlier `read_file` outputs right around Call 15–18, forbidding even 1 refreshing `read_file` forced `pydicom_1050` (`7/7` in `v2`) to guess `old_string` from memory and fail! |
| **2. Two-agent Scout $\to$ Fixer split** | Lost `6` tasks to controls on paired screen | Sub-agents share the central 28-call budget with no enforceable per-agent tool cap; scout consumed calls needed for editing/repair. |
| **3. Locator skill (`skills/locator`)** | `12/54` vs `14/54` (`2W / 4L`) | Skill activated, but localization was already `96.4%` accurate on edited tasks; extra skill calls stole budget from editing. |
| **4. Post-compaction source-retention plugins / skills (`bounded_source`, `source-refresh-skill`)** | Host plugin rejected by `adk-submission` compiler; skill-based version tied `1/1` synthetic and was **never invoked (`0` calls)** by Gemma | Cannot ship host callbacks in `submission.zip`; passive recovery skills go unused by the model. |
| **5. Success-only LoRA RFT on `W4A16` (`v2-rft-r1`)** | `15` solves vs `20` across two Full54 trials (`3W / 8L`) | Serving a BF16 LoRA adapter over `W4A16` in vLLM degraded token throughput by `~30–45%`, causing more 8-minute task timeouts. |
| **6. Heavy prompt checklists (`v2-contract`)** | `2/12` vs `6/12` (`-4` tasks) on 12-task screen | Multi-point pre-edit/post-edit checklists caused runaway thinking turns (`2,000–4,000` thinking tokens = `65–125s` per turn), blowing the task clock. |
| **7. Independent patch reviewer (`R16` 32-call & 64-call diagnostics)** | `3/8` catches vs `2/8` ordinary (`+1` catch, `2` truncated outputs); gate FAIL | Marginal catch improvement (`+1/8`) did not clear the pre-frozen gate and cannot afford a second full agent pass. |
| **8. Lexical public-test selector (`R18` 48-invocation CPU audit)** | `0` added good/bad pair separation across 8 pairs / 7 repos | Matching issue words to existing test names failed to separate defective from working patches (`7/8` missed). |
| **9. Prompt-only tidy / denied-call cleanup (`v2-tidy`)** | `9/54` vs `10/54` (`3W / 4L`, 5.1% faster); `7` denied-edit replays = `0` new passes | Telling the agent to stop after call 28 saves a few seconds of refused calls but does not convert failed edits into passing patches. |

---

## 4. Reconciling the Two Competing Failure Narratives (1,726-Run Audit)

During the week, two internal analyses appeared to conflict:
- **Narrative 1 (`R14` Time/Compaction Audit):** The main failure mode is **exhausting the 28-call / 8-minute budget with zero tracked source edits (`Cat A`)** after context compaction erases earlier `read_file` outputs.
- **Narrative 2 (`R16`–`R19` Verification Audit):** The main failure mode is **completing an early source edit (`<=18` calls) that fails hidden tests (`Cat C`)** because the agent's verification check was weak (e.g., a `python -c "print(...)"` without assertions or missing a caller regression).

We cross-tabulated all **`378` base `ext-budgetaware-v2` Full54 runs (`7` runs $\times$ `54` tasks)** and all **`808` training runs (`202` tasks $\times$ `2` runs each of `v2` and `v5l`)**. That cross-tabulation proves **why both narratives were right on different cohorts**:

### 4.1 Full54 Breakdown: Cohort 1 (`24` Ever-Solved Tasks) vs Cohort 2 (`30` Never-Solved Tasks)

| Failure Category | All `54` Tasks (`291` fails / `378` runs) | **Cohort 1: `24` Ever-Solved Tasks (`81` fails / `168` runs)** | **Cohort 2: `30` Never-Solved Tasks (`210` fails / `210` runs)** |
| :--- | :--- | :--- | :--- |
| **Cat A: No Tracked Source Edit** (`101` empty + `23` untracked `repro.py`-only diffs) | `124 / 291` (`42.6%`, `17.71/54`) | **`58 / 81` (`71.6%`, `8.29/54` per run)** | `66 / 210` (`31.4%`, `9.43/54` per run) |
| **Cat B: Tracked Source Edit + Timed Out** | `43 / 291` (`14.8%`, `6.14/54`) | **`6 / 81` (`7.4%`, `0.86/54` per run)** | `37 / 210` (`17.6%`, `5.29/54` per run) |
| **Cat C: Tracked Source Edit + Finished Early + Wrong Patch** | `124 / 291` (`42.6%`, `17.71/54`) | **`17 / 81` (`21.0%`, `2.43/54` per run)** *(10 of 17 are on just 2 tasks: `marshmallow_1702` `6/7` & `sqlfluff_4151` `4/7`)* | `107 / 210` (`51.0%`, `15.29/54` per run) |

1. **In Cohort 1 (`24` tasks where `v2` has proven capability, solving `87 / 168 = 51.8%`):**
   - Whenever `v2` completes a tracked source edit on a Cohort 1 task, **it solves the task `87 / 104 = 83.7%` of the time!**
   - Of the `11.57` Cohort 1 tasks missed per 54-task run (`81` failures), **`71.6%` (`8.29` tasks/run) are `Cat A` (`no_source_edit`)** — where the agent localized the right file, lost its `read_file` outputs at step 15 (`EventsCompactionConfig`), re-read the file in small chunks, and **emitted its winning `edit_file` on Tool Call 29 (1 call after `max_tool_calls: 28` expired)** on tasks like `pvlib_1160`, `pvlib_1165`, and `pydicom_965`!
2. **In the `202` Training Tasks (`808` runs comparing `v2` vs `v5l`):**
   - `v2` `pass@2` is `72 / 202` (`46` solved `2/2`, `26` solved `1/2`).
   - `v5l` (which used the `verify-fix` differential check skill + `thinking_budget: 1024`) `pass@2` is `73 / 202` (`46` solved `2/2`, `27` solved `1/2`).
   - **Combined Union (`v2` OR `v5l`):** **`87 / 202` (`43.1%`)** (`15` tasks solved by `v5l` where `v2` went `0/2`; `14` tasks solved by `v2` where `v5l` went `0/2`).
   - Across the **`56` losing `v2` episodes on those `41` recoverable training tasks** (`26` `v2` splits + `15` `v5l`-only tasks):
     - **`24 / 56` (`42.9%`) failed with zero tracked source edits (`Cat A`)** (`18` empty + `6` untracked `repro.py` only).
     - **`30 / 56` (`53.6%`) edited the exact same target source file as the winning run (`Cat C`)** and finished with budget remaining (`28/30`), but failed verification because their check was a non-asserting `python -c "print(...)"` (`docformatter_177`) or missed a caller compatibility regression that `v5l`'s `verify-fix` caught and repaired (`packaging_73`).

---

## 5. Two Competing Next-Sprint Proposals on the Table

Our two internal assessments today isolated **two distinct, falsifiable mechanisms** corresponding to `Cat C` and `Cat A`. We want our external advisors (Google, OpenAI, Anthropic) to weigh both and help us pick **one primary path and one fallback** for Sprint 1:

### Option A (Verification Quality / Action Diagnostic — Targets `Cat C` Same-File Incomplete Repairs)
- **Hypothesis:** When `v2` edits the right source file early (`<=18` calls) but submits a subtly incomplete patch (`docformatter_177`, `flask_4575`, `packaging_73`), replacing diagnostic `print` checks with **explicit assertion + before/after regression feedback** (adapted from `v5l`'s `verify-fix` skill, without `v5l`'s `g4-edit` call tax) will trigger a concrete 1–2 call corrective edit inside the existing `28`-call / `8`-minute budget.
- **Strongest Counter-Evidence:**
  1. In Cohort 1 of Full54 (`24` ever-solved tasks), `Cat C` accounts for only `21.0%` (`2.43/54`) of failures, though in the 202-task training pool it accounts for `53.6%` (`30/56`) of recoverable losses (`15` of which `v5l` solved).
  2. Adding a verification step risks consuming 1–2 extra calls or slowing down episodes if not strictly bounded.
- **Cheapest Falsifying Test (`R19` 16-Call Fixed-State Action Diagnostic — Ready to Run):**
  - On `2` certified tasks (`docformatter_177`, `flask_4575`) $\times$ `2` states (defective vs working patch) $\times$ `2` feedback forms (diagnostic print exiting `0` vs explicit `assert` failure): **8 short continuations ($\le 2$ turns / $\le 16$ model generations total, `10`-minute local GPU cap)**.
  - **Stop/Go Gate:** Asserted feedback must repair both defective states, preserve both working states, and beat diagnostic output by $\ge 1$ task with `0` invalid/truncated calls. Only if this passes do we test autonomous check generation (Sprint 2).

### Option B (Call-29 Cliff Relief & Post-Compaction 1-Read Rule — Targets `Cat A` Reachable No-Edit Losses)
- **Hypothesis:** In Cohort 1 (`24` reachable Full54 tasks), `71.6%` (`8.29` tasks/run) of failures are `Cat A` (`no_source_edit`), where the agent localizes the target file, loses `read_file` outputs at step 15 (`EventsCompactionConfig`), and hits `max_tool_calls: 28` on **Call 29** right as it emits the winning `edit_file` (`pvlib_1160`, `pvlib_1165`, `pydicom_965`) — while still having `2–5` minutes of wall-clock time left.
  - Why did `v2-cproof` (`v2-act`) fail? Because `max_tool_calls: 28` triggers `swegemma`'s automatic `"budget_warning"` at **Call 18 (`10` calls remaining)** — right when step-15 compaction just erased the target file lines — and `v2-cproof` forbade the model from doing **even 1 `read_file`** after `"budget_warning"`, causing `pydicom_1050` to guess `old_string` blindly from memory!
  - **The Fix (`v2-call32-1read`):**
    1. In `eval_config.yaml`, bump `max_tool_calls: 28 -> 32` (while keeping `max_time_minutes: 8` and `timeout_seconds: 240` unchanged). This simultaneously rescues Call-29/30 edits AND shifts `swegemma`'s automatic `"budget_warning"` (`remaining <= 10`) from **Call 18 (right at step-15 compaction)** to **Call 22** (giving the agent Calls 16–21 after compaction to refresh the code before `"budget_warning"` fires!).
    2. In `prompts/system.md`, add a minimal 2-sentence rule:
       - *"When `"budget_warning"` appears (`<=10` calls remaining) and you have not yet edited a source file, do at most ONE `read_file` on the target region to confirm exact lines, then call `edit_file` on your very next call."*
       - *"Never write reproduction files in `/workspace`; use `python -c` or `/tmp/test_repro.py` so untracked files never enter `git diff`."* (Eliminates the `23` Full54 / `14` training runs of `repro.py` patch pollution even on hard timeout!)
- **Strongest Counter-Evidence:**
  1. Earlier prompt-heavy attempts to force earlier edits (`v2-act` / `v2-cproof`) lost `20` vs `25` across two Full54 runs (`4W / 9L`).
  2. Allowing `32` calls instead of `28` could slightly increase average episode duration on tasks that run all `32` calls (must verify `< 4.0` min/task mean so the 12-hour hosted limit is safe).
- **Cheapest Falsifying Test (8-Task Paired Screen — 4 Call-29 Cliff Tasks + 4 Canary Tasks Including `pydicom_1050`):**
  - Run `v2` (`28` calls) vs `v2-call32-1read` (`32` calls + 1-read post-warning rule) on `pvlib_1160`, `pvlib_1165`, `pydicom_965`, `sqlfluff_5206` (the 4 Call-29/compaction-cliff tasks) + `pydicom_1050`, `pydicom_1256`, `sqlfluff_1625`, `marshmallow_1359` (the 4 Canary tasks, including `pydicom_1050` which `v2-cproof` broke).
  - **Stop/Go Gate:** Must win $\ge 2$ of the 4 Call-29 tasks, suffer **0 losses on the 4 Canary tasks (`pydicom_1050` must pass)**, and increase mean wall-clock time by $\le 5\%$.

---

## 6. Questions for Independent Advisor Review

Please provide direct, structured answers to these 6 questions:

1. **Primary Mechanism vs Fallback (`Option A: Cat C Asserted Verification` vs `Option B: Cat A Call-32 + Post-Compaction 1-Read` — or a third mechanism):**
   Given the 1,726-run breakdown (`71.6%` `Cat A` on Full54 Cohort 1 vs `53.6%` `Cat C` on the 202-task training splits) and the exact `swegemma` constraints, which mechanism should be **Priority 1** and which should be **Fallback 2**?
2. **Reach & `.03` Math (`net gain = q * a * r - h`):**
   Using explicit assumptions for reachable opportunity fraction ($q$), activation rate ($a$), rescue conversion ($r$), and regression harm ($h$), which path has a realistic shot at netting **`+2` to `+3` tasks per 54 (`+0.03` to `+0.05`)** without blowing the 12-hour hosted clock?
3. **Why Your Choice Differs from Our Failed Runs:**
   State the strongest local counter-evidence against your recommended mechanism (`v2-cproof` for Option B; `R16`/`R18`/`R19` for Option A) and explain why the specific change you recommend avoids that failure mode.
4. **Cheapest Discriminating Experiment:**
   Can we run **both** micro-gates sequentially before any broad screen — first the 10-minute `R19` 16-call fixed-state diagnostic (Option A), and second the 8-task Call-29 + Canary paired screen (Option B) — or would you modify/replace either test? Specify exact pass/park gates.
5. **Unused Graph Tools in `ext-budgetaware-v2/agent.yaml`:**
   `ext-budgetaware-v2/agent.yaml` registers `get_code_neighbors`, `search_similar_code`, and `get_code_subgraph`, which causes `swegemma`'s `build_agent_prompt()` to append the `## Code Intelligence Tools` section to the user prompt and send 3 extra tool schemas on every turn — while `prompts/system.md` line 8 says *"Never use `search_similar_code`, `get_code_neighbors` or `get_code_subgraph`"*. Should we leave `agent.yaml`'s tool list untouched to preserve prompt-cache/token parity, or test removing those 3 unused tools?
6. **Abandonment Criteria:**
   What exact experimental outcome in Sprint 1 would make you abandon your primary recommendation and either switch to the fallback or freeze `ext-budgetaware-v2`?
