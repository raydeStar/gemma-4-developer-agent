# Gemma fast iteration tier — repaired owner

All inference results are **TIER1-PROXY**. This runner has no Kaggle submission command.

The frozen v2 batch stopped because its wrapper treated normal tool-budget exhaustion as plumbing failure. This separate v3 copy repairs only terminal-result classification and adds an explicit budget-origin option. Time, tool and turn exhaustion preserve the returned patch for grading; transport/kernel exceptions remain errors. The v2 code and all its receipts remain unchanged. No v3 inference batch has run.

By default, `batch --hours 12` retains the original October 6 23:14:22 UTC origin and October 7 11:14:22 UTC deadline. A future separately authorized batch can provide `--budget-origin <ISO-UTC-timestamp>`; there is no silent time reset. Reusable base/control files remain cached, while every new control and solver attempt receives its own dated receipt.

From the project root in PowerShell:

```powershell
.\.venv-kaggle\Scripts\python.exe -B tools\fast_tier_v3\runner.py tier0
.\.venv-kaggle\Scripts\python.exe -B -m unittest discover -s tools\fast_tier_v3 -p test_fast_tier.py
.\.venv-kaggle\Scripts\python.exe -B tools\fast_tier_v3\runner.py batch --hours 12
```

A batch freezes code, control files, variants, dataset identity, runtime EXE/DLLs and both GGUFs once. Tier 0 runs before every batch. The amendment stops only for Tier 0 failure, episode plumbing failure, frozen-file change or budget cap. Parallelism, draft-load and speculative-decoding probe errors are recorded FALLBACK events. Gold/empty qualification starts independently in a CPU owner thread. Each qualification error remains a task classification and excludes that task from scoring. The original 12-hour deadline and prior crash receipts are preserved.

The amendment measures A: one slot, MTP on, 32,768 context, versus B: MTP off with the largest ready slot count among 2, 3 and 4. Both arms use the same first three qualified eligible tasks and seeds 17/29. The faster complete-episode arm wins. The observed two-slot MTP `invalid vector subscript` is retained as a known limitation; no runtime upgrade is attempted. Probe ceilings are lower bounds, not proof of the hardware maximum.

Windows inference and the WSL client communicate through a byte-preserving CPU relay. Both listeners bind to loopback; Windows interop forwards only the three permitted API paths. A CPU stub verifies the actual pinned ADK/LiteLLM request path before the freeze, with no inference or fresh task consumed.

Tier 0 replays all 143 saved Phase 18 C01/C02 solver responses through the pinned ADK compiler, agent loop and six real tools, including all 31 missing-old-string edits. Recorded shell text goes to mock I/O and never runs on the host. Separate synthetic cases exercise real file edits, explicit submission and fallback recovery. Replay uses mock source bodies and expanded mock turn limits to consume all saved responses; compaction is disabled only for mock replay. It does not reproduce task patches or repair scores.

Tier 1 retains B00's six-tool instruction, temperature 0.2, top-p 0.95, top-k 64 and output cap 16,384. The official generation defaults supply thinking budget 4,096. The official sample evaluation configuration sets 50 turns, 10 counted tools, one minute per task and 60 seconds per command. The historical C01/C02 diagnostic used 40 turns/60 tools/four minutes; those limits are only used in Tier 0 fixture plumbing. B00's archived submission is unchanged.

Each llama.cpp slot has 32,768 tokens; total allocated context is slot count × 32,768. KV stays f16. Q4_0 target, Q4_0 MTP draft, speculative draft-mtp, draft length 3, prefix caching, eager local GGUF rendering and isolated local Docker tasks are proxy deviations. The exact local Jinja template is carried by the hashed GGUF; compiled transport modifications are bound by every runtime DLL hash. Each real model request/response is retained with its exact system prompt and tool declarations. Request auditing asserts seed, sampling, output budget, thinking budget and caching before forwarding.

The fixed **SWE-bench/SWE-bench dev** revision contains 225 tasks. Only dev Parquet is fetched. Dataset SHA-256 is checked before any public projection. Gold/test fields are read only in separate grader workers and never included in solver tasks. Solver archives contain `git archive` of the exact base, with no Git history; grading snapshots are separate. Existing pinned `verify_task` runs gold and empty controls, with exact finite required-test identity reconstruction using each image's actual pytest XML formatter. Qualification requires gold pass, empty fail, every required test executed, no errors/skips/ambiguous identities, empty F2P failed and empty P2P passed. Metadata and masked receipts are retained; raw oracle bodies are not printed.

Four previously solver-exposed tasks are excluded from validation: Marshmallow1343, Pydicom1256, Pydicom1694 and Astroid1196. They may receive authorized controls but never enter the baseline validation set. Two B00 seeds (17,29) classify each qualified eligible task ALWAYS/NEVER/SOMETIMES. UNKNOWN stays explicit for missing or infrastructure outcomes. SOMETIMES defines an exploratory dev comparison panel; it is not disjoint validation.

MTP calibration uses the first three qualified eligible task IDs in frozen dataset order, both seeds, on versus off. Patches and outcomes are compared separately. Its completion is cached by all llama.cpp EXE/DLL hashes, so it repeats only after a runtime change. The 6+6 calibration episodes remain separate from baseline episodes. MTP and slot count both differ between arms, so outcome differences cannot be attributed solely to MTP.

Optional variant queue:

```json
[
  {"name": "V01", "submission": "C:/absolute/path/to/versioned/submission"},
  {"name": "V02", "submission": "C:/absolute/path/to/another/submission"}
]
```

```powershell
.\.venv-kaggle\Scripts\python.exe -B tools\fast_tier_v3\runner.py batch --hours 12 --queue variants.json
```

Variants pair on exact task+seed keys. The predeclared halfway margin is a **10 percentage point paired deficit** after the first ceil(N/2) tasks, with both seeds completed. It is recorded but does not stop the amended batch, whose stop conditions are exhaustive. Remaining tasks are NOT_RUN, not losses. The report contains per-task pairs, resolved counts, discordants, exact two-sided McNemar p, paired delta with a 95% task-cluster bootstrap CI, invalid-call rate, turns, submitted/recovered patches and wall time. McNemar is descriptive with two dependent seeds per task; no promotion claim follows from it.

`eval/fast-tier/calibration.csv` is a single append-only submission calibration log. It starts with a header and no invented historical Tier 1 numbers. After an independently authorized hosted submission, pass a complete receipt to `calibration-append --submission-receipt file.json`; duplicate submission IDs are rejected. This command records a receipt only, and cannot submit.

Batch evidence, partial controls, capacity attempts, request traces, scores and cleanup receipts remain under `eval/fast-tier/<batch-id>`. Reusable dataset, base archives and control snapshots stay in WSL at `/home/raydestar/gemma4-fast-tier/data`. Owned server PIDs and task containers are removed by exact receipts; there is no global process kill or Docker prune. A little ceremony is useful when it keeps the butler from sweeping away somebody else's experiment.
