# B00/E01 development campaign

Historical `dev-v1` plan. Its first inference run was invalidated by local verifier dependency failures; the qualified completed campaign is documented in `BENCHMARK_PLAN_V2.md` and `EXPERIMENT_STATUS.md`.

Declared before any `dev-v1` inference on 25 September 2026. The ten development tasks and four reserved holdouts are frozen in `benchmarks/dev-v1.json` and `benchmarks/holdout-v1.json`. Selection used issue descriptions and snapshot metadata only; reference patches were not inspected. Previously inspected `rich_3894` is outside both sets.

## Arms and order

- `B00-neutral`: existing `submissions/e0-neutral/agent.yaml`, SHA-256 `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`.
- `E01-output-cap`: `submissions/e1-output-cap/agent.yaml`, SHA-256 `71c52f814f4dd27b878d13b2ff28a244e92719e832357ba84302f1fe0efc0abd`.
- Only behavioral difference: `max_output_tokens` 16,384 versus 2,048. Same neutral prompt, tools, thinking flag, temperature, top-p/top-k, runtime, model, task, Docker image, 32K context and four minute/60 tool/40 turn budgets.
- One paired attempt per development task initially. Alternate the first arm by task index, with both arms adjacent for a task. This avoids running all controls before candidates. No holdout runs or automatic retries.
- Exact command/profile and SHA identities are stored in each run. Runtime is Google's 31B QAT Q4_0 GGUF with its matching QAT assistant on the pinned llama.cpp MTP3 profile. The local min-p default and lack of exact token parity with plain decoding remain known limitations.

The machine plan under `experiments/campaign-v1/plan.json` freezes the 20-run order and source hashes before launch. `official/probes/bench_campaign.py run --max-runs N` processes a bounded number of pending entries sequentially, then stops its own server each time. The first invocation must be small enough to validate extraction and Docker behavior. A task failure is a recorded result; an infrastructure failure stops the campaign. An existing run without a terminal receipt is inspected before any restart. The launcher never touches the holdout.

## Measures and interpretation

Primary: independent clean-verifier resolve per task. Secondary: task wall time, completion tokens, prompt/cached tokens, calls, tool breakdown, longest response, continuation nudges, incomplete tool cycles, malformed interactions, patch cleanliness and sampled whole-GPU peak. `official/probes/bench_ledger.py` extracts machine fields from the official result, trace, patch and verifier log. Inspect raw traces to classify failures; machine failure tags are provisional. The repository currently has no initial Git commit, so ledger rows record `git_commit: null` with exact runner/agent/model hashes until a commit exists.

The ten-task sample is small. E01 can be **rejected** for a material solve loss or new interaction failure. It can be **promoted** only after the paired result preserves solves, shows at least a 20% median task-time reduction on tasks solved by both arms, avoids new malformed/incomplete tool cycles, reproduces on discordant or unstable tasks, and passes a later disjoint validation slice. Otherwise it is **inconclusive**. Raw average time alone is not enough, and a cap that never binds cannot be credited with preventing loops. Reserve the holdout for later validation, not tuning.

After initial pairs, repeat selected failures and unstable or discordant successes if resource use remains practical. Freeze that repeat subset and order before execution. Do not promote a candidate based on `rich_3894`, train, change the official harness, or upload to Kaggle during this campaign.

## Commands

From this workspace in PowerShell:

```powershell
.venv-kaggle\Scripts\python.exe official\probes\bench_ledger.py validate-slice
.venv-kaggle\Scripts\python.exe official\probes\bench_campaign.py plan
.venv-kaggle\Scripts\python.exe official\probes\bench_campaign.py status
.venv-kaggle\Scripts\python.exe official\probes\bench_campaign.py run --max-runs 1
.venv-kaggle\Scripts\python.exe official\probes\bench_ledger.py summarize B00-neutral
.venv-kaggle\Scripts\python.exe official\probes\bench_ledger.py summarize E01-output-cap
```

Run receipts are under `runs/gguf-bench-*/`; the machine ledger is `experiments/ledger.jsonl` and local-only trajectory copies are under `trajectories/`. These generated files and the benchmark metadata are ignored by Git because competition data and traces are not publication-cleared. The scripts and this plan remain inspectable workspace source.
