# Parser and retry-waste report - 2026-10-11

Task 3 is complete. No model, GPU, probe, upload, or submission modification occurred. The original vLLM wheel is unchanged.

## Offline parser evidence

`tools/parser_repro/extracted_parser.py` contains the three original pure functions, copied verbatim from the local official vLLM 0.19.1 wheel. `extraction.json` binds the wheel, member, and function hashes. The 72-case matrix covers both argument orders, JSON values, JSON object keys, Gemma special-token strings, punctuation, quotes, backslashes, regexes, multiline code, and malformed arrays. Six offline unit tests pass. See `tools/parser_repro/TRIGGERS.md` and `KEY_LOSS.md`.

JSON quotes are not string delimiters in this custom format. A colon alone does not split a value. Commas or closing braces can terminate a bare value, leaving later code and parameter names to be consumed as keys; both parameter orders reproduce missing old_string/new_string. Special-token quoting preserves all ordinary tested code strings; embedding the delimiter itself is an exception. The backticked JSON array reproduces a non-advancing loop, killed by the two-second subprocess supervisor. No vLLM package import or modification is involved.

These are exact-byte local-wheel repros. Parsed historical arguments cannot establish the exact raw generation tokens, and a future same-version wheel may have different bytes.

## Archived trace metrics

All 504 JSON trace files currently under `eval/kaggle-bench/` (454) and `eval/colab-bench/` (50) were analyzed. There are 70 distinct task IDs; repeated tasks and bundle runs remain separate. No byte-identical exports or protected-task paths were found. The denominator is trace-bearing archived runs, not every attempted benchmark run.

40 traces contain at least three identical consecutive failing calls. Their spirals contain 631 failed calls, including 570 redundant retries after the initial failures. 11 of those runs still resolved; no spiral run has an unknown final verdict. `retry-waste.json` includes every trace path/hash, per-run verdict, each spiral interval, and per-bundle results.

| Tool | Rejected / calls | Rate | Missing-parameter errors |
|---|---:|---:|---:|
| edit_file | 491/1379 | 35.6% | 288 |
| get_status | 0/46 | 0.0% | 0 |
| load_skill | 0/3 | 0.0% | 0 |
| load_skill_resource | 0/1 | 0.0% | 0 |
| read_file | 95/4229 | 2.2% | 4 |
| run_command | 952/5200 | 18.3% | 0 |
| run_skill_script | 210/395 | 53.2% | 0 |
| submit_patch | 0/454 | 0.0% | 0 |
| write_file | 62/899 | 6.9% | 61 |

Rejected means an explicit error observation, including missing-parameter invocation errors. A command returning a nonzero exit with status ok is tracked separately as a failed command, not a rejected invocation. Unknown observations are counted and break spirals. Exact argument text is preserved; only JSON object key order is canonicalized. The six synthetic metric/cutoff tests pass, including the local task_results.jsonl format.

The specified `colab3-cov-panel` archive is not present locally. The available `colab2-lookup2-panel` v4 arm has 23 traces and 72 edit_file calls, with 29 missing-parameter errors. This report therefore does not assert the requested background denominator of 46 Colab runs / 146 edits. No remote trace download was performed.

## Prepared probe contexts

`eval/probes/edit_spiral_contexts.jsonl` contains 23 conversations from 16 distinct tasks. Each ends immediately after its first missing-parameter error. 14 cutoffs lie inside an identical-call spiral; 9 precede a later spiral and are explicitly marked. The other 17 spiral traces have no missing-parameter error, so the requested cutoff does not exist; their paths remain in the receipt.

Conversations contain no later assistant action. Resolution and spiral metrics remain analysis metadata outside messages/tools. Tool schema templates were filtered against current bundle declarations, with source hashes recorded; these are suitable prepared inputs, not proof of historical schema identity. Verify the desired serving schema before a later authorized probe. No target repair, hidden answer, or model continuation was generated.

Run CPU tests with `python tools/parser_repro/test_parser.py -v` and `python dev/loop/test_retry_waste.py -v`. Run the metric on additional local or hosted archive roots with `python dev/loop/retry_waste.py <root> --out <new-output-directory>`. Existing report directories and probe files are never overwritten.

The same metric also parsed all 23 traces in the completed local run `20261011-2042-ts25-h0213-ot-v4nothoughts-panel-r2`, with three spiral runs and 86 redundant retries; these local results are separate in `local-format-smoke/` and are not added to the 504 exact-engine trace denominator. `context-audit.json` verifies all 23 UTF-8 message prefixes and source hashes.
