# Qualified B00/E01 development campaign (v2)

Frozen at 20:08 UTC on 25 September 2026, before any `dev-v2` agent inference. The original `dev-v1` manifest and campaign remain as historical records. Its first neutral FastAPI run could not receive a valid task judgment: the local verifier failed at collection because required packages were absent. The raw run remains in `experiments/ledger.jsonl`; `experiments/adjudications.jsonl` excludes it from solve-rate denominators. This is an environment correction, not a retry of an agent failure.

## Qualified tasks and sandbox boundary

`benchmarks/dev-v2.json` freezes ten tasks (five FastAPI, five Rich) selected by issue descriptions and repository metadata; each has a pre-agent-inference CPU receipt showing the unchanged snapshot fails a relevant check and the reference snapshot passes. Two known Rich termination bugs use a bounded unchanged timeout as their negative control. `benchmarks/holdout-v1.json` remains disjoint and untouched. No reference patch content was inspected for agent selection or exposed to the agent.

The official tasks, snapshots, original wheelhouse, harness source and `swebench-sandbox:recon` image are preserved. `benchmarks/sandbox-compat-v1.json` pins the derived local-only image and two wheel/cache profiles. FastAPI uses a byte-identical task file beside a curated wheel directory that respects its Starlette version constraint and includes the test dependency absent from the original wheelhouse. Rich uses the original wheelhouse in a separate cache. The local compatibility profile does not establish hosted parity. Every run records its exact image, profile, wheel source, and successful control receipt.

## Arms, schedule and interpretation

- `B00-neutral`: `submissions/e0-neutral/agent.yaml`, `max_output_tokens: 16384`.
- `E01-output-cap`: `submissions/e1-output-cap/agent.yaml`, `max_output_tokens: 2048`.
- The two agent configurations differ only in that limit. Model, sampling, prompts, tools, runner, sandbox profile, task, and four-minute/60-tool/40-turn budgets are otherwise equal.
- `experiments/campaign-v2/plan.json` freezes one adjacent pair per task, alternating which arm runs first. It pins the task, holdout, runtime, runner, supervisor, agent, compatibility and all ten control-receipt hashes. One GPU inference runs at a time; no automatic retry of a partial run.
- The official clean verifier is the primary solve signal. The ledger also records elapsed time, prompt/cached/completion tokens, response lengths, model/tool counts, recovery events, patch size and files, verifier counts, trace paths, and machine provisional failure tags. Raw traces decide causal failure labels.

The sample has only ten tasks and two repositories, so E01 is not promoted from a favorable aggregate alone. A promotion would require preserved solves, at least 20% lower median task time on jointly solved tasks, no new malformed/incomplete tool cycles, repeat evidence on discordant or unstable tasks, and later disjoint validation. A material solve loss can reject it; otherwise the result is inconclusive. The cap cannot be credited for avoiding generation pathologies unless it actually binds in comparable traces. The holdout is not used for tuning.

## Reproducible commands

From this workspace in PowerShell:

```powershell
python official/probes/bench_ledger.py validate-slice
python official/probes/bench_campaign.py status
python official/probes/bench_campaign.py run --max-runs 1
python official/probes/bench_ledger.py summarize B00-neutral
python official/probes/bench_ledger.py summarize E01-output-cap
python -m unittest discover -s official/probes -p test_experiment_system.py -v
```

`run --max-runs N` advances only the next `N` unledgered entries and stops on an infrastructure error. Run artifacts are under `runs/gguf-bench-v2-*`, with all trajectories and provenance archived locally under `trajectories/`. Benchmark metadata, original competition material and trajectories are ignored by Git pending provenance/license clearance. No training, holdout run or Kaggle submission is part of this campaign.
