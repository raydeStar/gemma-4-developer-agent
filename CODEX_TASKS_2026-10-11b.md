# Codex follow-up tasks (2026-10-11, second batch)

These follow `HELDOUT_REPOS_SPEC_2026-10-11.md`; its section 7 rules apply to every task here:
- no model inference and no GPU (a held-out agent run is using the 4090);
- no uploads or Kaggle submissions;
- nothing in `submissions/`, B00 or the official wheels changes;
- history is preserved (add files, never rewrite reports);
- downloads are limited to what each task names.

Do the tasks in order and stop after any one if blocked. Add one dated `STATUS.md` line per finished task.

## Task 1. Run the held-out set on the exact scoring engine (Colab bench)

**Why.** Today's local runs use llama.cpp, whose tool-call parsing differs from the scorer's vLLM 0.19.1. Two of
today's biggest findings were vLLM-parser failures, which local runs cannot show:
- an infinite loop on malformed array arguments;
- `old_string` split at a `:`, causing repeated "mandatory input parameters are not present" errors.

Held-out results must come from the exact engine to count.

**What.** Make `dev/colab/make_bench_notebook.py` plus `dev/kaggle-bench/dataset/bench_main_gemma.py` able to run
`eval/heldout/` tasks:
1. Package `eval/heldout/tasks.jsonl`, the snapshots and the env recipes so the Colab notebook can fetch them. Use a
   new private Kaggle dataset, e.g. `raydestar/gemma-heldout`; **prepare the folder and `dataset-metadata.json`, but do
   not upload**. The owner or Claude publishes it.
2. On Colab, build one environment per held-out repository on top of the existing `/content/py312` venv, using the
   pinned `env/<repo>/requirements.lock`. Reuse `workspace_sitecustomize.py` and SQLFluff's per-task metadata envs
   exactly as validated.
3. Run the bench once per repository group, each with that group's interpreter as the host Python, because the
   subprocess sandbox imports dependencies from the host. Merge the summaries into one `summary.json` that
   `dev/loop/paired_readout.py` reads.
4. Add a config key, e.g. `"task_source": "heldout"`. The default behaviour (competition tasks) must be unchanged.

**Done when.** A CPU-only dry run reproduces the gold and empty validation for 3 tasks per repository through the bench
code path with a supplied patch and no model, in WSL under the Colab directory layout. This mirrors
`eval/heldout/grade_one.py`. The existing competition-task bench path also passes a smoke check that changes nothing.

## Task 2. Rebuild the local FastAPI/Rich harness to the live wheelhouse versions

**Why.** The local runner's `0213` interpreter (`/home/raydestar/gemma4-recon/.venv-harness-0213`) has swegemma
0.2.10 and LiteLLM **1.102.1** (found during the held-out build). The scorer uses swegemma 0.2.11 and LiteLLM
1.82.4. Participants also report tool behaviour changing between wheelhouse builds that share a version number
(discussion 748323).

**What.**
1. Build a **new** venv (leave the old one alone) from `eval/heldout/env/base-requirements.lock` / `rebuild_base.sh`.
2. Record its full `pip freeze` and the SHA-256 of each wheelhouse wheel it installed.
3. Add it to `dev/loop/run_local.py` as a new `--harness` value, e.g. `0213live`. Make it the default only after the
   checks below pass.
4. Make `run_local.py` write the interpreter's package versions and wheel hashes into each run's record. Every future
   result then names its exact build.

**Done when.**
- The new venv imports `swegemma.evaluate`, `adk_submission`, `google.adk` and `litellm`, with versions matching the
  Colab bench's `pip_freeze.txt` for those packages.
- The gold and empty grading of 2 FastAPI and 2 Rich competition tasks gives the same verdicts as the old venv. No
  model is involved: patch-only verification, like `eval/heldout/grade_one.py`.
- The unit tests pass.

## Task 3. Measure and reproduce the edit-argument failure (CPU only)

**Why.** In v4's 46 exact-engine runs (`eval/colab-bench/colab2-lookup2-panel`, `colab3-cov-panel`, arm
`bf-verifyskill4`), 29 of 146 `edit_file` calls failed with "mandatory input parameters are not present: old_string",
all in 2 runs. In those calls, code text from `old_string` arrived as an argument *name*. The model then resent the
identical call up to 28 times.

**What.**
1. **Parser repro.** Extract `_parse_gemma4_args` / `_parse_gemma4_array` / `_parse_gemma4_value` from the
   wheelhouse's `vllm-0.19.1` wheel (`vllm/tool_parsers/gemma4_tool_parser.py`) into a standalone test harness. Find
   which `edit_file` argument texts get mis-split. Cover JSON-quoted vs `<|"|>`-quoted values, `:`, `,`, `{`, `}`,
   quotes, backslashes, regexes and multi-line code.
   - Deliverable: a table of trigger patterns, plus a `tools/parser_repro/` test file that runs offline.
   - Do not modify vLLM.
2. **Trace metric.** Add retry-waste measures to `dev/loop/trace_stats.py` (or a new `dev/loop/retry_waste.py`) that
   work on both Colab bench traces and local run traces:
   - rejected-call rate per tool;
   - runs containing a spiral (≥3 identical consecutive failing calls);
   - calls wasted in spirals;
   - whether the run still resolved.
3. **Probe contexts.** In the style of `dev/lora/probe_contexts.py`, cut each spiral trace right after the first
   missing-parameter error, writing `eval/probes/edit_spiral_contexts.jsonl`. A later probe can then test whether a
   prompt rule ("after a missing-parameter error, never resend the same call; use a one-line `old_string` or
   `write_file`") makes the next call valid. Do not run the probe.

**Done when.** The trigger table, the offline test, the metric run over all exact-engine traces under
`eval/kaggle-bench/` and `eval/colab-bench/`, and the contexts file all exist.

## Task 4. Widen the held-out set with fresher repositories

**Why.**
- The current set is effectively 3 repositories: pvlib 18, sqlfluff 18, pydicom 15, marshmallow 3.
- It comes from a public 2023-era benchmark, so contamination is likely.
- More repositories give per-repository breadth and more statistical power. Fresher tasks reduce memorization.

**What.** Using the same pipeline, validation contract and release rules, build `eval/heldout-v2/` (a new directory;
v1 stays frozen) from **SWE-rebench** (`nebius/SWE-rebench` on Hugging Face):
- Python repositories the competition does not use and our training data does not contain. Check every repository
  and instance against the LoRA data under `eval/lora/` (Nebius/SWE-rebench trajectories were used for training) and
  against `eval/heldout/training-exclusions.json`.
- Prefer the most recent tasks and repositories with light test dependencies.
- Target 80–120 tasks across at least 8 repositories, none above 20%, each validated gold ×2 / empty ×2 offline,
  under 5 minutes each.
- Reserve every considered instance in the LoRA exclusions, as v1 did.

**Downloads allowed:** the SWE-rebench dataset rows, GitHub clones of the selected repositories, and PyPI packages for
their environments.

**Done when.** `eval/heldout-v2/` meets the v1 release checks scaled to these targets (`finalize.py` thresholds
updated in the new copy only), with a README report like v1's.
