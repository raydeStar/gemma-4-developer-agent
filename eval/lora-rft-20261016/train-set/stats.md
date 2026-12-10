# RFT training set — attempt B only (2026-10-17)

This set was built on CPU only: no inference and no uploads. Its only input is attempt B (`v5l-b`): 202 runs, of which 57 resolved, covering 57 tasks. Attempt A is still running.

**Rebuild once A lands.** Pass both generation dirs; every output in this folder is rewritten:

```
wsl -e bash -lc "cd '/mnt/c/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp' && \
  /home/raydestar/gemma4-recon/.venv-harness-0213live-20261011/bin/python3 dev/lora/build_rft_set.py \
  --gen eval/lora-rft-20261016/gen-a/full/working/generation eval/lora-rft-20261016/gen-b/full/working/generation"
```

Adjust the gen-a path to wherever A is downloaded. The run takes about 3 minutes per 60 runs. Tokenizing needs transformers 5 (the Windows Python has 4.57, which cannot load the Gemma 4 tokenizer). For speed stats without rendering, add `--stats-only`.

## Files

| File | Content |
|---|---|
| `train.jsonl` / `val.jsonl` | `train_qlora.py` rows: `input_ids`, `labels` (-100 = no loss), plus task, run, repo, window and token counts |
| `runs.jsonl` | Every generation run, resolved or not, with its speed metrics |
| `lengths.jsonl` | One line per selected run: full length, windows, masked turns, how the run ends |
| `build_report.json` | Counts, validation tasks and mask reasons |

## Counts

| | Runs (trajectories) | Rows | Tokens | Loss tokens |
|---|---|---|---|---|
| Train | 51 | 122 | 1.81 M | 360 K |
| Val (6 tasks, one per repo) | 6 | 15 | 0.22 M | 47 K |

- **Validation tasks:** RDT_963, jinja_2022, narwhals_1914, polyfactory_522, pystac_1361, werkzeug_2864. The split is by task, never by row. It is chosen by sha256 rank, with at most one task per repo.
- **Selection:** all 57 resolved tasks are kept. Cap=2 per task, fewest LLM calls first; with B alone this has no effect. Nothing was excluded as held-out or reserved.
- **Masks:** 1,321 assistant turns, of which 40 are kept in context with no loss:
  - budget-refused calls: 16;
  - identical repeats: 15;
  - tool errors: 7;
  - thoughtless calls: 2.
- **Endings:** 54 runs end with submit plus a final reply. 3 runs ran out of time with no submit; the harness auto-submitted their patch, and their last call is trained.
- **Submit turns:** one repeated `submit_patch` (attrs_1319) is masked as a repeat; its first submit is trained.

## Rendering fidelity

- **Template and tools:** rows use the served Gemma 4 tokenizer and chat template from `official/model/weights-v2`. Tools come from `eval/lora/tools_v5l-bflimits.json`, freshly exported with ADK 1.36.1 from `submissions/v5l-bflimits`; they are byte-identical to the 10-14 compiled binding.
- **System prompt:** rebuilt as ADK sends it: the identity line, then the bundle prompt, then the SkillToolset instruction.
- **Time allowance:** the bench's "12.8 minutes" is restored to the hosted "8 minutes".
- **Check:** each request prefix was re-rendered and compared with the trace's `prompt_tokens`. The first 12 calls of RDT_942 and of flask_4575 match to within a constant 1 token. Without the ADK additions the gap was 323 tokens.

## Length and truncation

Full uncompacted conversations, in tokens:

| min | p25 | median | p75 | p90 | max |
|---|---|---|---|---|---|
| 10.4K | 16.5K | 19.4K | 23.5K | 29.2K | 41.7K |

- **Over the limits:** 43/57 runs exceed 16,384 tokens, and 57/57 exceed 8,192.
- **Served prompts stay short.** The largest prompt any call actually saw was 16.9K tokens. The runtime compacts at 14,336, and the median run compacts once (max 4).
- **The trace cannot reproduce a compacted request.** It records no summary text, and the per-request token captures that `export_onpolicy_examples.py`'s file path needs were not collected by the bench.
- **How the builder handles this:**
  - Each run is one conversation. Calls before the first compaction see exactly their served context.
  - If the conversation is over `--max-len`, it is split into windows. Each window keeps the system prompt and the task prompt, drops the oldest turns until it fits, and puts loss only on turns not yet trained.
  - Every assistant turn is trained exactly once. The CPU check fails the build otherwise.
  - Post-compaction windows lack the summary that the runtime would insert. This mismatch is small, and it is the price of the missing capture.
- **Verdict at 16,384: no example loses its final edit, submit or reply turns.** Rows have a maximum of 16,375 tokens and a median of 15.4K. `train_qlora.py` will skip none of them.
- **At 8,192 (the 40 GB A100 with `--base w4a16`), not usable:**
  - 100% of runs need windowing.
  - 11/57 runs fail outright, because system + task prompt (about 4.4K) plus one turn and its tool output exceed 8K.
  - The rest become 288 rows with little history each.
- **Use the 80 GB card.**

## Speed

These numbers are not parity: they were run at time_scale 1.6 with 6 streams. Tokens are cumulative prompt + completion over all calls.

| | Runs | LLM calls, mean (median) | Completion tokens, mean | Total tokens, mean | Wall s, mean |
|---|---|---|---|---|---|
| Resolved | 57 | 23.2 (24) | 7,334 | 221 K | 445 |
| Unresolved | 145 | 25.3 (29) | 8,508 | 250 K | 500 |
| All | 202 | 24.7 | 8,177 | — | 485 |

- **Resolved runs, quartiles:**
  - LLM calls: 9 / 19 / 24 / 29 / 33;
  - completion tokens: 1.7K / 5.1K / 7.1K / 9.2K / 14.3K;
  - wall seconds: 81 / 308 / 441 / 563 / 861.
- **Budget use:** 17 of the 57 successes used the whole 28-call budget, as did 77 of the 145 failures. Failures consume 74% of all wall time.
- **Per call, successes and failures are about equally expensive:** 321 vs 349 completion tokens. The difference is the number of calls.

Selection variants, compared with the all-runs mean:

| Train on | Runs | Calls | Completion tokens | Wall |
|---|---|---|---|---|
| All successes (R5) | 57 | -6% | -10% | -8% |
| Successes ≤ median (24 calls) | 30 | -28% | -28% | -20% |
| Successes ≤ 20 calls | 22 | -36% | -33% | -25% |

**Recommendation.** Keep every success (R5: below about 1,000 examples, quantity beats filtering, and we have about 57–115), but weight toward short ones:

- **Duplicate successes at or below the median call count once (2×).** Do not drop the long ones. The builder does this with `--dup-short 24`; the files here are unweighted.
- **Expected effect, if the adapter fully imitated its training mix:**
  - all-success: about -6% calls;
  - 2× short: about -14%;
  - short-only: about -28%.
- **Realistic effect is perhaps half that,** because short successes are mostly easy tasks. Selecting them partly selects tasks, not habits.
- **So neither variant reliably pays the ~20% LoRA decode tax on its own.** The gap would have to come from:
  - a tighter bundle budget alongside the adapter (for example 24 calls, which 17/57 current successes exceeded); or
  - masking or down-weighting the post-call-20 exploration turns.
- **Short-only (30 tasks) should not be the main set.** It halves an already tiny set, which is exactly what R5 warns against.

**Check once A lands.** For tasks both attempts solve, compare A and B call counts. If the faster copy is not clearly faster on the same task, efficiency is a property of the task, not the trajectory, and weighting will buy little.
