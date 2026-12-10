# LoRA for the Gemma 4 agent: starting brief (2026-10-09 evening)

Owner is researching in parallel; this is what we know, what we have, and what to find out.

## Facts (competition docs: `official/competition/HARNESS_README.md` §3; our run 14)

- Submissions may include PEFT LoRA adapters: `adapters/<name>/adapter_config.json` + `adapter_model.safetensors`
  (safetensors only). Any agent or sub-agent in `agent.yaml` can pick one with `adapter: <name>`.
- vLLM serves them with `enable_lora`, up to **8 adapters**, **max rank 128**. Whole submission **< 3 GiB unpacked**
  (rank 16 ≈ 110–220 MB, rank 64 ≈ 450–900 MB per adapter).
- Single-model rule: base stays `gemma-4-31b-it-qat-w4a16-ct` (QAT int4 weights, 16-bit activations).
- **Run 14 (Kaggle GPU, vLLM): adapters are really applied.** The sample `main_lora` ships with lora_B = 0 (a no-op;
  identical output). Filled with noise, log-probs shift. So the serving path works; the question is purely whether a
  trained adapter helps.
- Thinking with adapters: the docs say to use `include_thoughts: true` + `thinking_budget` (not `thinking_level`).

## What we already have (possible training data)

- **304 successful agent trajectories** (local runs, same harness and official chat template, Gemma 4 31B Q4 GGUF),
  across **37 distinct solved tasks** (FastAPI 220, Rich 84), plus 609 failed ones. Traces in
  `eval/dev-loop/*/*/traces/`. Narrow: only 37 tasks; heavy repetition of the same tasks.
- 129 published training tasks (FastAPI + Rich). `official/competition/experiment-split-v1.json` marks reserved
  splits that must stay out of training.
- Cheap trajectory generation: CoreWeave via OpenRouter ~$0.03/task; Kaggle AI allowance ~$0.02/task.

## The approach with the best published evidence (to verify)

**Trajectory SFT / rejection-sampling fine-tuning:** run the agent many times, keep trajectories that pass the tests,
fine-tune on them (the model learns the harness's tool-calling rhythm, when to edit, how to verify). Reported for
open 32B-class models in SWE-Gym, SWE-smith, R2E-Gym-style work: sizeable SWE-bench gains from a few hundred to a
few thousand successful trajectories. Unknown for Gemma 4 31B and for this harness.

Other angles: tool-call format fidelity (we already see ~12–31% malformed `edit_file` calls), "edit earlier" behavior
(late first edits pass far less often), budget awareness.

## Questions for research

1. Which papers show the biggest gains from LoRA (not full fine-tune) on SWE-agent trajectories for ~30B models, and
   with how many trajectories / distinct tasks / repositories? How much does task diversity matter vs count?
2. Does training on a bf16 base and serving on a QAT int4 base (w4a16) keep the gain? Or must we train QLoRA-style
   against the quantized weights? Any Gemma-specific notes (QAT checkpoints, chat template with thinking channel)?
3. Overfitting risk: the hidden test set is ~120 tasks from **different private repos**. What protects
   generalization (repo diversity, synthetic tasks like SWE-smith, small rank, few epochs)?
4. Practical recipe: rank, target modules, LR, epochs, sequence length (our contexts reach ~24K tokens), loss
   only on assistant turns, how to include reasoning ("thinking") text.
5. Compute: hours/cost to LoRA-train a 31B on ~1–5K trajectories × ~15K tokens (A100/H100 on GCP trial $300?
   Kaggle 4×L4?). Any participant reports on this competition (forum) about adapters actually scoring?
6. Has any participant reported a hosted score with a trained adapter? (Leaderboard notebooks, forum.)

## Risks / costs

- Data: 37 solved tasks is narrow → likely overfits; would need more distinct tasks (generate on all non-reserved
  training tasks, possibly synthetic tasks).
- Our local model is Q4 GGUF, not the QAT checkpoint: trajectories come from a slightly different model (fine for
  SFT targets, but note it).
- Evaluation: local llama.cpp can load LoRA (convert PEFT → GGUF) for screening; Kaggle GPU bench can serve PEFT
  directly (vLLM) for confirmation.
- One upload at a time and multi-day scoring: a LoRA candidate competes with prompt/skill candidates for slots.

## Measured (2026-10-09 19:36, `dev/lora/extract_trajectories.py` → `eval/lora/trajectories.jsonl`, 6.7 MB)

- **106 training examples** (max 4 per task, shortest successes first) from **37 distinct tasks**, 2 repos
  (FastAPI 70, Rich 36); 2,186 assistant turns. 195 more successes dropped by the per-task cap; 608 failures unused.
- Reserved tasks excluded automatically (confirmation 24 + sentinel + quarantined fastapi_14482); none of our
  successes came from them.
- Size per example (full, uncompacted transcript): **median ~15K tokens, p90 ~28K, max ~44K**. What the model
  actually saw per call (with compaction): median ~14.6K, max ~21K. Total ≈ **1.8M tokens**.
- Format per line: `{"task", "run", "tool_calls", "messages": [system, user, assistant{reasoning_content, tool_calls},
  tool, ...], "est_tokens", "final_context_tokens"}`.

## Specs we ought to hit (proposal; verify in research)

| Area | Spec | Why |
|---|---|---|
| Data volume | 500–2,000 successful trajectories | published trajectory-SFT gains used hundreds to thousands |
| Diversity | ≥ 150–300 distinct tasks, ideally ≥ 10 repos | hidden set = different private repos; we have 2 repos, ~104 usable tasks |
| Where more data comes from | (a) rerun our best bundle on all usable training tasks on the cheap engines; (b) public trajectory sets (SWE-Gym, SWE-smith, SWE-agent trajectories) converted to OUR tools (`run_command`, `read_file`, `edit_file`, `write_file`, `submit_patch`) | (a) cheap but still 2 repos; (b) diversity, needs license + format conversion |
| Filtering | resolved only; prefer fewer calls; consider dropping turns with failed tool calls | teach efficient, valid behaviour |
| Rendering | exactly the official Gemma 4 chat template (tool-call tokens, thought channel) | template drift breaks tool calling (we saw this fragility) |
| Loss | assistant tokens only (reasoning + tool calls); mask system/user/tool | standard SFT |
| Sequence length | 32K (drop or compact > 32K) | hosted window 32,768 |
| LoRA | rank 16–32, alpha 2×rank, dropout 0.05, attention + MLP linear layers (check vLLM's Gemma 4 LoRA module support) | fits easily in 3 GiB; rank ≤ 128 |
| Optimizer | LR ~1e-4, 2–3 epochs, cosine, 3% warmup, effective batch 8–16 sequences, bf16, gradient checkpointing | common LoRA SFT defaults |
| Base for training | QLoRA on the QAT checkpoint if tooling allows; else bf16 `gemma-4-31B-it` then serve on QAT | adapter must match the served base |
| Compute | one 80 GB A100/H100 class GPU; rough guess 1–2 h per epoch at today's 1.8M tokens, ~10× that at 1,000 trajectories | GCP trial credit would cover many runs |
| Evaluation | held-out non-reserved training tasks never trained on; Kaggle GPU bench (vLLM serves PEFT) + local llama.cpp (LoRA → GGUF); metrics: pass rate vs same bundle without adapter, malformed tool-call rate, first-edit timing | avoid fooling ourselves on trained tasks |

## Progress 2026-10-09 ~21:00 (CPU only)

- `dev/lora/export_tool_schemas.py` → `eval/lora/tools_<bundle>.json`: the exact OpenAI-format tool list ADK sends to
  vLLM (bf-tools36 / budgetfit: 9 tools; bf-verifyskill4: + 4 skill tools).
- `dev/lora/render_sft.py` → `eval/lora/rendered.jsonl` (22.5 MB): every example rendered with the local official
  tokenizer + chat template through `apply_chat_template(..., tools=...)` (vLLM's path), with loss labels.
  Self-test 7/7 (thought channel and tool-call markup rendered; reasoning and tool calls in the loss span; tool
  results and user text not). `<|tool_response>` (id 50) is one of Gemma 4's three EOS ids (1, 106, 50), so ending
  each tool-call span with it is correct. Exact sizes: **103 of 106 examples ≤ 32K tokens** (3 over: 36K, 35K, 42K);
  median **15,934**, p90 26,999, max 31,239; **1.77M tokens total, 669K assistant (trained) tokens (38%)**.
- **Nebius SWE-rebench-OpenHands-Trajectories** (CC-BY-4.0, not gated): one `trajectories.parquet`, **2.08 GB**;
  generated with **Qwen3-Coder-480B-A35B-Instruct** (open weights, Apache-2.0) via OpenHands v0.54; 67,074
  trajectories, 32,161 resolved, 3,792 issues, 1,823 repos; **average 64 turns** (max 100), so filter to short
  successes (≤ 36 tool calls, ≤ 32K tokens after conversion). Tools: `execute_bash`, `str_replace_editor`
  (view/create/str_replace/insert/undo_edit), `think`, `finish`, `task_tracker`.
  Mapping: bash → run_command; view(file) → read_file; str_replace → edit_file; create → write_file;
  think → reasoning; finish → submit_patch; drop trajectories needing insert/undo_edit/task_tracker/dir-view unless
  exactly convertible. Re-wrap tool results into our harness's JSON result format. Exclude fastapi/fastapi and
  Textualize/rich instances (our evaluation repos). Plan: stream the parquet remotely with pyarrow + HfFileSystem
  (column projection, row-group filtering), store only filtered rows. **Waiting for owner OK to stream it.**

## Data pipeline v1 (2026-10-09 ~21:20, CPU only; all outputs under eval/lora/, 227 MB)

```
own runs   → extract_trajectories.py → trajectories.jsonl ─┐
Nebius     → nebius_stage1.py (stream) → nebius_stage1.jsonl → convert_openhands.py → nebius_converted_2per.jsonl ─┤
                                                                                                   sanitize_sft.py → *_clean.jsonl
                                                                          validate_sft.py (0 problems) → render_sft.py → rendered_*.jsonl
```

| Set | Examples | Tasks / repos | Tokens (rendered) | Trained tokens | Notes |
|---|---|---|---|---|---|
| Own (Gemma, our harness) | 96 within 32K (98 clean) | 37 / 2 | 1.57M | 577K | 148 malformed calls folded away, 14 double submits, 30 scratch renames, 8 no-submit dropped |
| Nebius (Qwen3-Coder via OpenHands, converted) | 166 | 111 issues / 104 repos | 3.54M | 1.11M | 421 of 32,161 successes pass stage 1 (≤ 36 calls is the binding filter: 26,537 longer); 115 dropped for test edits in the patch, 33 for a first edit after call 20; ≤ 2 per issue; 337 scratch renames |
| **Total** | **262** | **148 / 106** | **5.1M** | **1.68M** | |

Spot-check sheet for the owner: `research/lora-spotcheck-2026-10-09.md`.
Next iteration: strip OpenHands-voice openers ("I'll help you implement…", "each phase"); decide own:Nebius mix
(oversample own so our exact prompt/tool grammar dominates); consider allowing up to 45-call Nebius trajectories
only if truncated at 36 is unacceptable (currently excluded); grouped-by-task train/validation split + held-out repo
diagnostic; then the first training pilot (rank 32, 1 epoch) once compute is chosen.

## Quality judge (2026-10-09 ~21:30; owner approved OpenRouter for this, ≤ $5)

- `dev/lora/judge_sft.py`: **classify/score only, never rewrite** (rewritten text would carry the rewriter's output
  terms and blur reproducibility). Fixed judge **deepseek/deepseek-v3.2** (open weights, MIT; not the Qwen3-Coder
  model that generated the Nebius data), temperature 0, strict JSON, spend through the shared ledger.
- v1 rubric ("coherent / fits harness / 1–5") gave every example 5/5: it graded the fix, not the training value.
  v2 rubric extracts EVIDENCE against our harness rules (foreign instructions, missing context, wasted steps,
  whole-suite test runs, first source edit step, verified, final reply accurate, strict 1–5). Calibration: Nebius
  examples 2–3 (OpenHands voice, 7–15 wasted steps, suite runs, first edit at step 15–18); ours mostly 4–5.
- Owner suggested `typesafe/jev-router` (OpenRouter): it is a per-request model router, so verdicts would come from
  varying underlying models: not consistent across examples or reproducible. Decision: fixed DeepSeek V3.2.
- `sanitize_sft.py` now also drops whole sentences that only fit another scaffold ("I'll help you…", "as you
  outlined", "each phase…"); deterministic, nothing rewritten.

## Iteration 2 (2026-10-09 ~22:10)

- Sanitizer additions: numbered outline headers ("### 5.1 …"), "next phase", "the user's instructions…", and a
  deterministic **whole-suite test-run rule** (pytest with no `.py`/`::` target, or `unittest discover`; 12/12 unit
  cases incl. `grep pytest …` not counted). Judge v2 on the new sets ($0.25; total judge spend tonight $0.74).
- Own: 98 clean; 0 whole-suite runs (the judge's earlier 8% were false flags). Scores 1/2/3/4/5 = 2/29/19/9/31
  (8 judge errors). Keep (≥3, no missing context): **59**.
- Nebius: 118 of 168 dropped for whole-suite runs (`pytest tests/ -v` style: the OpenHands "be thorough" prompt);
  49 left. Foreign phrasing 100% → 11%, missing context 51% → 6%. Scores 2/3/4 = 15/14/7 (13 judge errors).
  Keep: **21**.
- **Current high-quality pool: ~80 examples** (59 own + 21 Nebius). Enough for a pilot (does training work end to
  end, does the adapter change tool-call validity / first-edit timing), not for a strong adapter.
- Next: two more phrase rules ("I've already taken care of … test files", "outlined phases"); retry judge errors with
  more output tokens; re-extract own data after tonight's fresh63 runs (new distinct tasks); consider SWE-Gym
  OpenHands trajectories (491 / 11 repos; license check) and the older Nebius SWE-agent set (CC-BY, text actions,
  harder conversion); then the train/validation split by task + held-out repo and the mix.

## Iteration 3 (2026-10-10 morning)

- **Own data:**
  - `extract_trajectories.py` now also reads Kaggle GPU bench traces, which come from the exact hosted engine.
  - `trajectories_v3.jsonl` has 131 solved sessions, 27 of them from Kaggle. After cleaning, `own_clean_v3.jsonl` has 123 over 40 tasks.
- **New sanitizer rules:**
  - Drop examples that quote OpenHands' hidden instructions ("I've already taken care of all changes to any of the test files", `<issue_description>`, "DON'T have to modify").
  - Drop checklist sentences ("Requirements Met", "non-test files").
  - Strip emoji.
  - Remove outline numbers before bold items.
- **Nebius:** 44 clean.
- **Judge round 3:** 53 examples, $0.086 (owner-approved). Max tokens went to 1200 and the rubric now says overall must be an integer from 1 to 5. Three examples still returned -1.
- **Selection (`dev/lora/select_sft.py`):**
  - Keep rule: judge ≥ 3 and no missing context.
  - At most 3 examples per task.
  - Task-grouped split: validation = the coinflip8 tasks for our own data, plus every 8th public repo.
  - Result: **85 train (45 tasks, 20 repos; 62 own including 18 from the Kaggle exact engine, 23 Nebius) + 21 val.**
  - Rendered: all within 32K tokens; the earlier 54-example version came to 887K tokens.
- **Training is ready:**
  - `dev/lora/train_qlora.py`: QLoRA with a custom loss over assistant tokens only, using chunked, checkpointed logits and softcap 30. Adapter names are checked against the sample adapter. CPU checks pass.
  - Colab notebook: `dev/colab/gemma_lora_train.ipynb`.
  - Training base: `google/gemma-4-31B-it-qat-q4_0-unquantized`. It's public and not gated, and the served W4A16 model was made from it.
- **Kaggle LoRA probe 2 (staged, not run):** does vLLM serve a rank-32 all-linear adapter (245M params, 490 MB), and at what decode cost?
- **License check:** `research/lora-datasets-license-2026-10-10.md`.
- **Scale-SWE (owner-approved stream):**
  - `dev/lora/scale_stage1.py` streams it and `convert_openhands.py` converts it (headerless views, `<think>` unwrapped, `--run-prefix scale:`).
  - On the first 400 rows: 224 convert, **54 survive strict cleaning**.
  - Drops: parallel tool calls 156, whole-suite test runs 95, OpenHands instruction quoting 75.
  - DeepSeek-V4-Pro reasoning is included. Median 19 calls.
