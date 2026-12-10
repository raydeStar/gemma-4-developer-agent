# Block 1 Diagnostic & RFT Dataset Audit (`2026-10-21`)

## 1. Executive Summary
1. **`v2` On-Policy RFT Generation Pool (`v2gen-a` + `v2gen-b`, 404 runs across 202 training tasks):**
   - `v2gen-a` (`raydestar/gemma-bench-932f2eeddc`, job `4038424922270203904`): **`63 / 202` (`31.2%`)** resolved, `0` exceptions.
   - `v2gen-b` (`raydestar/gemma-bench-37978f828b`, job `4173532911091318784`): **`55 / 202` (`27.2%`)** resolved, `0` exceptions.
   - Combined (`pass@2`): **`72 / 202` (`35.6%`)** unique training tasks solved across **`118` resolved runs** (`46` solved in both A & B, `26` split tasks solved in one and lost in the other, `130` solved in neither).
2. **Wrong Patches Are `66%–80%` of All `ext-budgetaware-v2` Failures (Not "No Edit"):**
   - Across all 6 Full54 runs of `ext-budgetaware-v2` (`324` runs, `77` solved, `247` failed): **`164 / 247` (`66.4%`)** produced a non-empty code patch (`patch_chars > 0`) that failed evaluation; only `83 / 247` (`33.6%`) had `patch_chars == 0`.
   - Across the 202-task training pool (`404` runs, `118` solved, `286` failed): **`229 / 286` (`80.1%`)** produced a non-empty code patch (`patch_chars > 0`) that failed evaluation; only `57 / 286` (`19.9%`) had `patch_chars == 0`.
3. **Why `v2`'s Submitted Patches Fail (`26` Split Training Tasks + `286` Unresolved Runs):**
   - **Missing post-edit `pytest` verification (`57.0%` of all training failures, `76.8%` of submitted Full54 failures):**
     - On the 202 training pool (`286` failures): `86` (`30.1%`) never ran any test after their last edit, and `77` (`26.9%`) only ran a self-written `python -c` / `repro.py` snippet and **never ran `pytest` on the repository's existing test suite** after their last edit (`163 / 286 = 57.0%` total).
     - On Full54 (`95` submitted failures): `42` (`44.2%`) ran no test after their last edit, and `31` (`32.6%`) only ran `python -c` (`73 / 95 = 76.8%` total).
   - **Same-file incomplete fixes & regressions on the `26` split training tasks:**
     - On `17 / 26` split tasks, the losing run also produced a non-empty patch (`12` of which called `submit_patch` normally).
     - On **`15 / 17` (`88.2%`)** of those patched split tasks, the losing run edited the **exact same source file** as the winning run, but:
       1. Fixed only one occurrence in the file and missed a sibling function/branch in the same file (e.g. `werkzeug_2995` editing `MultiDict.__init__` at line 194 of `datastructures.py` while missing `iter_multi_items` at line 33; `sqlfluff_2849`, `sqlfluff_2862`, `pydicom_1633`, `jinja_1654`), or
       2. Broke an existing test in the repo's test file because it only ran a narrow `python -c` snippet instead of running `pytest` on the nearest test file (`RDT_970`, `flask_4575`, `cfn-lint_2670`), or
       3. Left untracked scratch files (`repro.py`, `reproduce_issue.py`, `test_repro.py`) in the working tree (`72 / 286 = 25.2%` of unresolved training runs left untracked files in their diff vs `11 / 118 = 9.3%` of resolved runs).

---

## 2. Three Masking & Selection Fixes Applied to [`dev/lora/export_onpolicy_examples.py`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/dev/lora/export_onpolicy_examples.py) and [`dev/lora/build_rft_set.py`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/dev/lora/build_rft_set.py)
While auditing the `118` resolved `v2` trajectories in `eval/lora-rft-20261020-v2gen/train-set/`, we uncovered three training-target contamination bugs that previously leaked bad turns into positive SFT loss:

1. **Unmasked ADK missing-parameter tool errors (`16` turns in `v2gen`):**
   - When Google ADK rejects a tool call for missing mandatory parameters (e.g., `edit_file` missing `old_string`), it returns `{"error": "Invoking \`edit_file()\` failed as the following mandatory input parameters are not present:\nold_string..."}` (top-level `"error"` key without `"status": "error"`).
   - Previously, `_tool_output_errored()` in [`dev/lora/export_onpolicy_examples.py`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/dev/lora/export_onpolicy_examples.py) only checked `parsed.get("status") == "error"`, leaving the first occurrence of every missing-`old_string` `edit_file` error (`16` turns across the resolved set) **unmasked (`train_target = True`)**.
   - **Fix:** `_tool_output_errored()` now checks `bool(parsed.get("error"))` and `ARGUMENT_ERRORS` includes `'mandatory input parameters'`. Unmasked ADK tool errors dropped from `16` to **`0`**.
2. **Unmasked trailing-turn `BudgetExceeded` / `tool_error` when a trace ends on a tool call:**
   - When a resolved run ends on a tool call (auto-submitted by the harness without a final text reply, such as `cfn-lint_4023` turn 28 hitting `BudgetExceeded`), `idx + 1 < len(examples)` was `False` for the final assistant turn, so its tool output was never checked.
   - **Fix:** `train_flags()` in [`dev/lora/build_rft_set.py`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/dev/lora/build_rft_set.py) now appends a trailing sentinel when `msgs` ends with a tool result so the final assistant turn's tool output is classified.
3. **Premature `submit_patch` calls (`20` turns) and the 72-call `jinja_1444` (`gen-a`) `submit_patch` loop:**
   - Across `18` resolved runs, the agent called `submit_patch` prematurely (upon seeing `budget_warning`), then continued running commands/edits before calling `submit_patch` a second time. Training on the earlier `submit_patch` calls teaches premature submission and post-`submit_patch` tool spinning.
   - On `jinja_1444` (`gen-a`), the agent called `submit_patch` **50 times in a row** (`72` total LLM calls), whereas `jinja_1444` (`gen-b`) solved the same task cleanly in `31` calls.
   - **Fix:** `train_flags()` now masks earlier `submit_patch` calls when a later trained `submit_patch` exists (`premature_submit`), and `--max-calls 45` excludes the 72-call `jinja_1444` (`gen-a`) runaway loop while retaining `jinja_1444` (`gen-b`, `31` calls).

---

## 3. Rebuilt `v2` RFT Training Set & Staged Launch (`eval/lora-rft-20261020-v2gen/`)
- **Rebuilt dataset ([`eval/lora-rft-20261020-v2gen/train-set/build_report.json`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/eval/lora-rft-20261020-v2gen/train-set/build_report.json)):**
  - `selected_runs`: **`117`** across **`72` unique training tasks** (`0` held-out/reserved tasks, `0` render failures, `1` runaway loop skipped: `jinja_1444` `gen-a` at 72 calls).
  - [`train.jsonl`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/eval/lora-rft-20261020-v2gen/train-set/train.jsonl): **`303` rows** (`104` runs across `65` tasks; runs with `<=24` LLM calls duplicated 2x via `--dup-short 24`; zero-loss trailing windows dropped).
  - [`val.jsonl`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/eval/lora-rft-20261020-v2gen/train-set/val.jsonl): **`22` rows** (`13` runs across `7` tasks, 1 per repository).
  - `masked_turns_by_reason`: `{"tool_error": 138, "budget_exceeded": 19, "premature_submit": 17, "missing_thought": 12, "repeat_tool_call": 10}` out of `3,067` assistant turns (`0` unmasked ADK tool errors).
- **Staged W4A16 LoRA training launch ([`eval/lora-rft-20261020-v2gen/train-launch/`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/eval/lora-rft-20261020-v2gen/train-launch/)):**
  - Base: exact served `w4a16` (`google/gemma-4-31b-it-qat-w4a16-ct`), rank `32`, alpha `64`, `lr=1e-4`, `2` epochs (`76` steps at `grad_accum=8`, `~4.5 h` on Colab 80GB/96GB, costing **`$0` of Vertex AI budget**).
  - Launch dataset: `raydestar/gemma-lora-rft-train-v2-20261021` (`launch_sha256: 0e0c987cebdef4738f48c4b3b17c6d54211e6de77acd9f7eb5cbc660a51cc790`).
  - Results dataset: `raydestar/gemma-lora-rft-adapters-v2-20261021`.
  - Paired candidate bundle: [`submissions/ext-budgetaware-v2-rft/`](file:///c:/Users/Ayric/Documents/ChatGPT/Gemma%204%2031B%20harness%20comp/submissions/ext-budgetaware-v2-rft/).

