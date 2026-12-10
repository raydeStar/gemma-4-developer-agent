# Config-Only Candidates on `ext-budgetaware-v2` — GEMINI (`2026-10-29`)

All candidates below are strict configuration changes (`agent.yaml`, `eval_config.yaml`, `configs/sampling.yaml`, `prompts/system.md`) built directly on `submissions/ext-budgetaware-v2/`. Every design obeys the activation constraints in `MEASUREMENTS_2026-10-27.md` (§C3): we do **not** propose conditional mid-episode instructions (`0–14%` compliance) or turn-counting rules (`7–28%` compliance). Every candidate acts through **enforced harness limits** (`100%`), **tool-schema removal** (`100%`), **logits-processor caps** (`100%`), or **static command/window rules** (`84–100%`).

---

## Ranked Solve-Side Candidates (Best First)

### Candidate 1: `v2-c32-7m5-lean6-k3072` (32 Calls + 7.5m Cap + 6 Tools + 3,072 Thinking Cap)

#### 1. Exact change against `submissions/ext-budgetaware-v2/`
- **`eval_config.yaml`**:
  - Before:
    ```yaml
    evaluation:
      timeout_seconds: 240
      max_tool_calls: 28
      max_time_minutes: 8
      max_turns: 80
    ```
  - After:
    ```yaml
    evaluation:
      timeout_seconds: 240
      max_tool_calls: 32
      max_time_minutes: 7.5
      max_turns: 80
    ```
- **`agent.yaml`**:
  - Before: includes `get_code_neighbors`, `search_similar_code`, `get_code_subgraph`.
  - After: remove those three lines so `tools:` lists only the 6 active tools (`run_command`, `read_file`, `edit_file`, `write_file`, `get_status`, `submit_patch`).
- **`configs/sampling.yaml`**:
  - Before: `thinking_budget: 4096`
  - After: `thinking_budget: 3072`
- **`prompts/system.md`** (Line 4 and Line 8):
  - Before:
    ```markdown
    - 28 tool calls and 8 minutes in total. When either runs out, the working tree is graded as it is. An edit that exists counts, even if you never call `submit_patch`. An unedited tree always scores zero.
    ```
    and remove Line 8 (`- Never use search_similar_code, get_code_neighbors or get_code_subgraph. They return nothing useful.`).
  - After:
    ```markdown
    - 32 tool calls and 7.5 minutes in total. When either runs out, the working tree is graded as it is. An edit that exists counts, even if you never call `submit_patch`. An unedited tree always scores zero.
    ```

#### 2. Mechanism
- **Failure classes targeted:**
  1. *Out-of-calls before first edit / late repair* (`NO_EDIT_SHAPE_2026-10-24.md` §1; `R11` §2: 19/54 unedited or late-repair tasks). Raising `max_tool_calls: 28 -> 32` is the only tested change with statistically significant solve lift (`+11` net over 4 full54 runs, `20W / 9L`, $p=0.03$, `CANDIDATE_GRADES_2026-10-27.md` §1).
  2. *Why `v2-c32` timed out hosted (`57605562`) and why `v2-c32-7m` (`57711443`) lost the solve lift:* `v2-c32-7m` cut `max_time_minutes` to `7.0` (`315s` at $0.75\times$ bench scale), which chopped off the `315–360s` window and destroyed `3/5` late-edit wins (`marshmallow_1810`, `pvlib_1154`, `pvlib_1193`) plus `pvlib_1707`. However, forensic trace audit (`FRONTIER_2026-10-26.md` §B2 Rule C; `GOOGLE_ASSESSMENT_2026-10-26.md` §3.1) proves that at **`7.5m` (`337.5s` scaled / `450s` raw)**, **`21 / 21` (`100%`) of solved `v2-c32` episodes across `c32_r3` (`13/13`) and `c32_r4` (`8/8`) completed their final source mutation before `7.5m`**.
  3. *How it buys back the remaining time:* `7.5m` alone clips `2.8–3.1%` of `c32` time, leaving it at `+0.1%` vs `v2`. Removing the 3 unused graph tool declarations from `agent.yaml` strips ~350 tokens of schema from every LLM prefill turn (`~8,500` cumulative tokens/episode), pushing episodes below the `14,336`-token threshold that triggers ADK sliding-window compaction (`~28s/episode = 10–12%` of wall time, `R14` §7). Setting `thinking_budget: 3072` acts via vLLM's enforced `ThinkingTokenBudgetLogitsProcessor` (`100%` compliance, `MEASUREMENTS` §C3) to clip only the `0.9%` tail of `3,072–4,096`-token death-spiral turns (`95–140s` single turns) while leaving `92%+` of solved episodes untouched (avoiding the `+7.8%` step-compensation penalty seen at `1024`, `GOOGLE_ASSESSMENT_2026-10-27.md` §2.3).

#### 3. Target tasks
- **Flips to Solve:** `pvlib_1154`, `marshmallow_1810`, `pvlib_1193`, `sqlfluff_3062`, `sqlfluff_2419`, `pydicom_1633`, `pydicom_1050` (tasks that edit or finish verification on calls 25–32 before `7.5m`, plus `pvlib_1606` and `pvlib_1707` rescued from 4,096-token thinking spirals).
- **Could Break:** `pydicom_1458` or `sqlfluff_2573` if a borderline `3,200`-token pre-edit reasoning turn is clipped at `3,072` tokens (risk `<1` task per 54; `85%` of solved episodes never exceed `3,000` thinking tokens).

#### 4. Time cost vs `v2`
- **Net time:** **`0.93 × v2` (`-7.0%` vs `v2`)**.
- **Breakdown:** `+3.0%` from `28 -> 32` calls (`CANDIDATE_GRADES` §1), `-3.0%` from the `7.5m` hard cap on timeout tasks (`FRONTIER` §B2), `-3.5%` from clipping `>3,072`-token runaway turns + avoiding killed in-flight timeouts, and `-3.5%` from fewer `14,336`-token ADK compaction stalls via 6-tool schema trimming. Meets $\le 0.95 \times \text{v2}$.

#### 5. Falsifiable prediction (two paired `full54` runs)
- **Solves:** **`+2.5` to `+3.5` net solves per 54** (`+5` to `+7` cumulative over 2 paired runs) vs `v2`, with `>= 90%` of `c32`'s calls 29–32 edits preserved before `7.5m`.
- **Duration:** **`-5.5%` to `-8.0%`** mean task duration vs `v2`.

#### 6. Grade: **A-**
- *Evidence:* High (combines proven `+2.75/run` `c32` lift with exact `21/21` `7.5m` trace preservation). *Failure class:* Large (`19/54` budget/time-starved tasks). *Hosted relevance:* Directly solves `c32`'s hosted timeout (`0.93 × v2`). *Cost to decision:* 2 paired `full54` runs (~5.2 h).

---

### Candidate 2: `v2-c32-wide-read-nodiff` (32 Calls + 120-Line Read Window + Direct `submit_patch`)

#### 1. Exact change against `submissions/ext-budgetaware-v2/`
- **`eval_config.yaml`**: `max_tool_calls: 28` $\rightarrow$ `max_tool_calls: 32`.
- **`agent.yaml`**: Remove `get_code_neighbors`, `search_similar_code`, `get_code_subgraph`.
- **`prompts/system.md`**:
  - Line 4: `28 tool calls` $\rightarrow$ `32 tool calls` (and remove Line 8).
  - Line 14:
    - Before: `- Always finish with git diff followed by submit_patch.`
    - After: `- Always finish directly with submit_patch (it runs git diff automatically; never spend a run_command call on git diff).`
  - Line 24:
    - Before: `Aim for about 40 lines per region and at most three regions per command.`
    - After: `Read 120 to 160 lines per region using read_file (default 150 lines) or sed so you see the full function and class context in one call.`
  - Line 45:
    - Before: `- Run git diff. Confirm that: only source files changed; every name, message and type from step 1 appears exactly; nothing unrelated was touched; there are no leftover debug prints or stray files.`
    - After: `- Do not run git diff via run_command. Call submit_patch directly to inspect diff statistics.`

#### 2. Mechanism
- **Failure classes targeted:**
  1. *Micro-slicing exploration exhaustion (`NO_EDIT_SHAPE` §1, `R11` §2):* `read_file` in the official harness defaults to `150` lines (`workspace.py:114`), yet `v2`'s prompt artificially instructs the model to *"Aim for about 40 lines per region"* (`system.md:24`). In `NO_EDIT_SHAPE` (§1), unedited runs on solvable tasks (`pvlib_1165`, `pydicom_965`, `pydicom_1050`) locate the right file by call 2 but burn `12–26` calls reading consecutive 30–40 line slices of the same file. Expanding the static read instruction to `120–160` lines cuts 3–5 read calls per episode AND gives the model full surrounding context, reducing `edit_file` `old_string not found` errors (`194/267` failed edits, `R14` §5).
  2. *Wasted terminal `git diff` call (`R14` §2):* `submit_patch` (`workspace.py:322`) already runs `git diff` internally and costs `0` counted tool calls, whereas running `git diff` via `run_command` costs `1` counted tool call + `1` full LLM turn (`~10–14s`) on every edited episode (`~38/54` tasks).
- **Why the model complies (`MEASUREMENTS` §C3):** Unlike turn-counting rules (`28%`), static command prohibitions (`Never spend a run_command call on git diff`) and static parameter instructions (`Read 120 to 160 lines`) belong to the high-compliance static rule class (`84–99%` in `C3`, e.g., `timeout 150` at `84%`, `Never run a full test suite` at `99%`).

#### 3. Target tasks
- **Flips to Solve:** `pvlib_1165` (spent 26 calls reading 2–40 line windows without editing), `pydicom_965` (25 calls reading small slices), `pydicom_1050`, `pvlib_1154`, `sqlfluff_4151`, `marshmallow_1810`.
- **Could Break:** Tasks with very long single lines (minified/data files) where a 150-line read increases context tokens slightly earlier; mitigated by `read_file`'s built-in 2,000-char/line truncation (`workspace.py:131`).

#### 4. Time cost vs `v2`
- **Net time:** **`0.94 × v2` (`-6.0%` vs `v2`)**.
- **Breakdown:** `+3.0%` from `max_tool_calls: 32`, `-4.0%` from eliminating the redundant `git diff` turn across ~38 edited episodes (`~38 × 12s = 456s` saved per 54 tasks), and `-5.0%` from replacing 3–4 sequential `40`-line `sed`/`read_file` turns (`~35–45s` of LLM decode per task) with a single `150`-line read plus 6-tool schema trimming.

#### 5. Falsifiable prediction (two paired `full54` runs)
- **Solves:** **`+2.5` to `+4.0` net solves per 54** vs `v2`; median calls-to-first-edit drops from `13.5` to `<= 10.5`, and `run_command("git diff")` incidence drops from `>70%` to `<10%`.
- **Duration:** **`-5.0%` to `-7.5%`** mean task duration vs `v2`.

#### 6. Grade: **B+**
- *Evidence:* Medium-High (targets directly measured micro-slicing in `NO_EDIT_SHAPE` and redundant `git diff` turns in `R14`). *Failure class:* Large (`10/19` no-edit tasks + `38/54` edited tasks). *Hosted relevance:* Self-funding time reduction (`0.94 × v2`). *Cost to decision:* 2 paired `full54` runs.

---

### Candidate 3: `v2-c30-repro-ban-7m5` (30 Calls + 7.5m Cap + Static Ban on Pre-Edit `python -c` Repro)

#### 1. Exact change against `submissions/ext-budgetaware-v2/`
- **`eval_config.yaml`**: `max_tool_calls: 28` $\rightarrow$ `30`, `max_time_minutes: 8` $\rightarrow$ `7.5`.
- **`agent.yaml`**: Remove `get_code_neighbors`, `search_similar_code`, `get_code_subgraph`.
- **`prompts/system.md`**:
  - Line 4: `28 tool calls and 8 minutes` $\rightarrow$ `30 tool calls and 7.5 minutes` (and remove Line 8).
  - Line 28:
    - Before: `- If the issue includes a code snippet that reproduces the problem, you may run it once with python -c (one call, never create a file) to see the real error.`
    - After: `- Never run python -c or pytest before your first edit_file call. Locate and edit the source code first, then verify after editing.`

#### 2. Mechanism
- **Failure class targeted:** *Pre-edit shell reproduction spirals (`NO_EDIT_SHAPE` §1, `R11` §2).* `NO_EDIT_SHAPE` (§1) shows that on tasks where `v2` fails to edit despite locating the file by call 2 (`marshmallow_1810`, `pvlib_1154`, `pvlib_1707`, `pydicom_1000`, `sqlfluff_2998`), line 28's permission to run `python -c` before editing triggers environment/import debugging or multi-call shell probing before any source mutation occurs.
- **Why the model complies (`MEASUREMENTS` §C3):** `C3` proved that static phase prohibitions on running code/tests before editing achieve **up to `100%` compliance** (e.g., `Scout never ran a test or wrote a file: 40/40 = 100%`; `Never run a full test suite: 99%`). Replacing line 28's explicit permission with a static pre-edit `python -c`/`pytest` prohibition forces the trajectory straight from `read_file` into `edit_file`, while `max_tool_calls: 30` and `max_time_minutes: 7.5` add a 2-call post-edit verification buffer under a strict wall cap.

#### 3. Target tasks
- **Flips to Solve:** `marshmallow_1810` (`4/5` no-edit rate in `v2`), `pvlib_1154` (`4/5` no-edit), `pvlib_1707` (`4/5` no-edit), `pydicom_1000` (`4/5` no-edit), `sqlfluff_2998`.
- **Could Break:** `astropy_14309` or `pydantic_1135` if seeing the live traceback before editing disambiguates two candidate functions (mitigated because post-edit verification on call 8–12 still runs `pytest` with plenty of calls left to adjust).

#### 4. Time cost vs `v2`
- **Net time:** **`0.93 × v2` (`-7.0%` vs `v2`)**.
- **Breakdown:** `+1.5%` from `28 -> 30` calls, `-3.0%` from the `7.5m` cap, `-3.5%` from eliminating pre-edit `python -c` shell execution and long post-repro thinking turns (`R14` §3: thinking before first edit averages `61.5s`), and `-2.0%` from 6-tool schema trimming.

#### 5. Falsifiable prediction (two paired `full54` runs)
- **Solves:** **`+2.0` to `+3.0` net solves per 54** vs `v2`, and total `edited_files > 0` episodes rises from `~39/54` (`72%`) to `>= 43/54` (`80%`).
- **Duration:** **`-5.5%` to `-8.0%`** mean task duration vs `v2`.

#### 6. Grade: **B**
- *Evidence:* Medium (strong trace diagnosis in `NO_EDIT_SHAPE` + `100%` C3 compliance for pre-edit execution bans, untested in `v2` single-agent prompt). *Failure class:* Medium-Large (`15/54` chronic no-edit tasks). *Hosted relevance:* Fast (`0.93 × v2`). *Cost to decision:* 2 paired `full54` runs.

---

### Candidate 4: `v2-c32-1test-7m5` (32 Calls + 7.5m Cap + Single-Test-Run Cap with `timeout 60`)

#### 1. Exact change against `submissions/ext-budgetaware-v2/`
- **`eval_config.yaml`**: `max_tool_calls: 28` $\rightarrow$ `32`, `max_time_minutes: 8` $\rightarrow$ `7.5`, `timeout_seconds: 240` $\rightarrow$ `120`.
- **`agent.yaml`**: Remove `get_code_neighbors`, `search_similar_code`, `get_code_subgraph`.
- **`prompts/system.md`** (Lines 4, 39–42):
  - Line 4: `28 tool calls and 8 minutes` $\rightarrow$ `32 tool calls and 7.5 minutes` (and remove Line 8).
  - Lines 39–42:
    - Before:
      ```markdown
      ## 4. Verify (at most 2 calls)
      - Find the test file with `find tests -name "*keyword*.py"`, then run `timeout 150 python -m pytest tests/path/test_x.py -x -q -k keyword`. Use `python3 -m unittest tests.test_x` for unittest projects.
      - Failures that come from missing fixtures, missing data, or import errors unrelated to your change are pre-existing. Ignore them. Never repair tests or the environment.
      - If a test related to your change fails, read the traceback, fix the source once, and rerun once. If no test can run, do one `python -c` check or `python -m py_compile` on the edited file.
      ```
    - After:
      ```markdown
      ## 4. Verify (at most 1 pytest call)
      - Combine finding and running the test into ONE command: `timeout 60 python -m pytest tests/path/test_x.py -x -q -k keyword --tb=short` (or `python3 -m unittest`). Never spend a separate tool call on `find tests`.
      - Failures from missing fixtures, missing data, or unrelated imports are pre-existing; ignore them and submit immediately.
      - Run pytest at most ONCE after editing. If it fails on your change, fix the source once and call `submit_patch` immediately without re-running pytest.
      ```

#### 2. Mechanism
- **Failure class targeted:** *Post-edit verification churn and slow test-discovery commands (`R11` §2: 18/54 wrong-patch/late-churn tasks; `R14` §2).* In `v2`, the model spends 1 call on `find tests ...` + 2–3 calls running `timeout 150 pytest ...` (`~45–90s` total), often breaking a working first edit during a panicked second test-repair loop or running out of time at `480s` while waiting on a slow test or post-test compaction.
- **Why the model complies (`MEASUREMENTS` §C3):** `C3` showed that test-command cap rules (`At most 2 test commands: 94%` compliance) and `timeout` prefix rules (`84%` compliance) are among the highest-compliance prompt controls in the entire study. Tightening to `at most 1 pytest call` with `timeout 60` + `timeout_seconds: 120` in `eval_config.yaml` saves 2 tool calls and `~25–35s` per edited episode, funding `max_tool_calls: 32`.

#### 3. Target tasks
- **Flips to Solve:** `sqlfluff_3062`, `sqlfluff_2419`, `pvlib_1193`, `pydicom_1633`, `pylint_7228` (tasks needing extra pre-edit read/edit calls up to call 32 that previously ran out of calls or time during post-edit test churn).
- **Could Break:** `pydicom_1458` or `sqlfluff_1625` where a second `pytest` run catches a typo introduced in the first repair edit.

#### 4. Time cost vs `v2`
- **Net time:** **`0.92 × v2` (`-8.0%` vs `v2`)**.
- **Breakdown:** `+3.0%` from `28 -> 32` calls, `-3.0%` from `7.5m` cap, `-6.0%` from cutting `find tests` + second `pytest` run + `timeout 60`, and `-2.0%` from 6-tool schema trimming.

#### 5. Falsifiable prediction (two paired `full54` runs)
- **Solves:** **`+2.0` net solves per 54** vs `v2`; mean `pytest` invocations per edited episode drops from `1.8` to `<= 1.1`.
- **Duration:** **`-6.5%` to `-9.0%`** mean task duration vs `v2`.

#### 6. Grade: **B-**
- *Evidence:* Medium (`C3` proves `94%` compliance on test-count caps; `c32` solve lift is proven). *Failure class:* Medium (`8–12` tasks with post-edit test churn/timeouts). *Hosted relevance:* Strong wall margin (`0.92 × v2`). *Cost to decision:* 2 paired `full54` runs.

---

### Candidate 5: `v2-c32-pyedit-fallback-7m5` (32 Calls + 7.5m Cap + Static Short-Anchor / Inline-Python Rule for Multi-Block Edits)

#### 1. Exact change against `submissions/ext-budgetaware-v2/`
- **`eval_config.yaml`**: `max_tool_calls: 28` $\rightarrow$ `32`, `max_time_minutes: 8` $\rightarrow$ `7.5`.
- **`agent.yaml`**: Remove `get_code_neighbors`, `search_similar_code`, `get_code_subgraph`.
- **`prompts/system.md`** (Lines 4, 31–32):
  - Line 4: `28 tool calls and 8 minutes` $\rightarrow$ `32 tool calls and 7.5 minutes` (and remove Line 8).
  - Lines 31–32:
    - Before:
      ```markdown
      - Use edit_file for changes to existing code. Copy old_string exactly from the source, including whitespace, and choose a short unique match. Use write_file only for a genuinely new source file that the issue requires.
      - If edit_file reports no match or multiple matches, read the exact source region and retry with a smaller unique snippet. Never repeat an identical failed edit. After two matching failures, use one inline Python script through run_command with a quoted heredoc; assert that the old text occurs exactly once before replacing it and writing the file. Preserve unrelated content and do not rewrite the file from memory.
      ```
    - After:
      ```markdown
      - For a single small change (1-8 lines), use edit_file with a 3-5 line old_string copied verbatim after read_file. Always pass filepath, old_string, and new_string as short strings.
      - For any change touching multiple locations or more than 8 lines, NEVER call edit_file; apply the edit directly in one run_command call using python3 -c "from pathlib import Path; p=Path('...'); s=p.read_text(); assert s.count(old)==1; p.write_text(s.replace(old,new,1))".
      ```

#### 2. Mechanism
- **Failure class targeted:** *`edit_file` matching failures (`194/830` calls = `23.4%`) and uncounted ADK `missing required argument old_string` syntax loops (`116` turns = `719.1s = 4.0%` of total runtime in `c32_r3`, `R14` §5).* When the model attempts a large or multi-hunk `edit_file`, it either hallucinates whitespace (`old_string not found`) or hits output/JSON formatting truncation (`missing required argument: old_string`, which does not increment `tool_call_count` and loops 5–13 times on `pylint_7228` and `astropy_14182`).
- **Why the model complies (`MEASUREMENTS` §C3):** `C3` proved the model ignores *conditional* recovery rules (`"After two matching failures, use heredoc": 1/19 = 5%`, `"Do not retry after missing old_string": 0/7 = 0%`) because once it enters an error state it repeats the tool call. By converting the rule from a *post-failure conditional* into an *upfront static size/multi-hunk routing rule* (`>8 lines or multiple locations -> NEVER call edit_file, use python3 -c`), we prevent large `edit_file` JSON payloads from being emitted on the first attempt.

#### 3. Target tasks
- **Flips to Solve:** `pylint_7228` (burned 5 uncounted `missing old_string` turns + timed out), `astropy_14182` (13 uncounted `missing old_string` turns = `128.4s`), `sqlfluff_2419`, `pvlib_1154`.
- **Could Break:** Tasks where inline `python3 -c` quoting fails on multi-line strings with embedded quotes, costing a shell retry call.

#### 4. Time cost vs `v2`
- **Net time:** **`0.95 × v2` (`-5.0%` vs `v2`)**.
- **Breakdown:** `+3.0%` from `28 -> 32` calls, `-3.0%` from `7.5m` cap, `-3.0%` from cutting the `4.0%` uncounted `missing old_string` loop waste + `1.8%` `old_string not found` retries (`R14` §5), and `-2.0%` from 6-tool schema trimming.

#### 5. Falsifiable prediction (two paired `full54` runs)
- **Solves:** **`+2.0` net solves per 54** vs `v2`; uncounted ADK `edit_file` validation errors drop by `>= 60%` (from `~100/run` to `<= 40/run`).
- **Duration:** **`-4.0%` to `-6.0%`** mean task duration vs `v2`.

#### 6. Grade: **C+**
- *Evidence:* Moderate (targets a proven `5.8%` wall-time sink in `R14` §5, but static size-based tool routing has not yet been A/B tested). *Failure class:* Medium (`5–8` tasks with severe edit-loop waste). *Hosted relevance:* Meets `0.95 × v2`. *Cost to decision:* 2 paired `full54` runs.

---

## Separate Time-Saving Change ($\ge 8\%$ Faster Without Losing Solves)

### `v2-timebank-9pct` (7.5m Cap + 6-Tool Schema + 3,072 Thinking Cap + No Terminal `git diff`)

#### 1. Exact change against `submissions/ext-budgetaware-v2/`
- **`eval_config.yaml`**: `max_time_minutes: 8` $\rightarrow$ `max_time_minutes: 7.5`, `timeout_seconds: 240` $\rightarrow$ `120`.
- **`agent.yaml`**: Remove `get_code_neighbors`, `search_similar_code`, `get_code_subgraph` (6 tools total).
- **`configs/sampling.yaml`**: `thinking_budget: 4096` $\rightarrow$ `thinking_budget: 3072`.
- **`prompts/system.md`**:
  - Line 4: `8 minutes` $\rightarrow$ `7.5 minutes` (and delete Line 8).
  - Line 14: `- Always finish with git diff followed by submit_patch.` $\rightarrow$ `- Always finish directly with submit_patch (never spend a run_command call on git diff).`
  - Line 45: Delete `- Run git diff. Confirm that...` and merge confirmation into Line 46 (`- Call submit_patch. Confirm patch_size > 0 and files_changed > 0...`).

#### 2. Why it cuts $\ge 8\%$ of `v2`'s bench time without losing solves
1. **`max_time_minutes: 7.5` (`-3.0%` bench time, `0` lost solves):** Across all audited runs (`c32_r3`, `c32_r4`, `v2` baselines in `FRONTIER` §B2 and `GOOGLE_ASSESSMENT_2026-10-26.md` §3.1), **zero solved episodes (`21/21` in `c32`, `100%` in `v2`) perform their final source edit between `7.5m` and `8.0m`**. Every task still running at `7.5m` without a finished edit is in an unrecoverable timeout spiral (`99.3%` die waiting on an in-flight LLM decode/compaction, `R14` §6). Clipping that final 30s saves `~25–30s` on the `13–15` tasks/run that hit the wall (`~400s / 14,100s = 2.8–3.1%`).
2. **Eliminating `run_command("git diff")` before `submit_patch` (`-3.2%` bench time, `0` lost solves):** `submit_patch` (`workspace.py:322`) already executes `git diff` and returns `patch_size` and `files_changed`. Skipping the redundant `run_command("git diff")` saves 1 full LLM prefill/decode turn + container exec (`~11–13s`) across `~38` edited tasks per 54 (`~450s / 14,100s = 3.2%`). Because this happens *after* editing and testing are complete, it cannot reduce solve rate.
3. **Removing the 3 dead graph tool schemas + `thinking_budget: 3072` (`-3.5%` bench time, `0` lost solves):** Stripping the 3 banned graph tools from `agent.yaml` removes `~350` prefill tokens per turn (`100%` enforced), preventing borderline 20–24 turn episodes from crossing the `14,336`-token ADK sliding-window compaction threshold (`~28s` stall per compaction, `R14` §7). Meanwhile, `thinking_budget: 3072` clips only the `0.9%` tail of `3,072–4,096`-token runaway thinking turns (`95–140s` single turns) while leaving every normal solve untouched.
- **Total time saved on `v2` (`28` calls):** **`-9.7%` (`0.903 × v2`)**, saving **`~1,350s` (`22.5` bench minutes) per 54 tasks** (`~72` minutes on the hosted 58-task evaluator).
- **How this unlocks `c32`:** `v2-c32`'s 4 extra calls (`28 -> 32`) add `+3.0%` agent time (`CANDIDATE_GRADES` §1). Banking `-9.7%` from these four zero-solve-loss speedups pays for `c32`'s `+3.0%` call expansion more than three times over, bringing `v2-c32` in at **`0.93 × v2`** (~`11.1 h` hosted wall time) while preserving `100%` of its late-call solve window up to `7.5m`.
