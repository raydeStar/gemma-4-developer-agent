# Gemma fast iteration tier

All inference results are **TIER1-PROXY**. This runner has no Kaggle submission command.

From the project root in PowerShell:

```powershell
.\.venv-kaggle\Scripts\python.exe tools\fast_tier\runner.py tier0
.\.venv-kaggle\Scripts\python.exe -m unittest discover -s tools\fast_tier -p test_fast_tier.py
.\.venv-kaggle\Scripts\python.exe tools\fast_tier\runner.py batch --hours 12
```

A batch freezes code, control files, variants, dataset identity, runtime EXE/DLLs and both GGUFs once. No per-step approvals or re-freezes occur. Tier 0 runs before every batch. A crash, Tier 0 plumbing failure or the finite budget cap stops the batch. Qualification rejection is retained as a control outcome and excludes that task from scoring. Capacity probes end at a verified allocation failure or the configured slot ceiling. A ceiling result is a lower bound, not proof of the maximum.

Tier 0 replays all 143 saved Phase 18 C01/C02 solver responses through the pinned ADK compiler, agent loop and six real tools, including all 31 missing-old-string edits. Recorded shell text goes to mock I/O and never runs on the host. Separate synthetic cases exercise real file edits, explicit submission and fallback recovery. Replay uses mock source bodies and expanded mock turn limits to consume all saved responses; compaction is disabled only for mock replay. It does not reproduce task patches or repair scores.

Tier 1 retains B00's six-tool instruction, temperature 0.2, top-p 0.95, top-k 64 and output cap 16,384. The official generation defaults supply thinking budget 4,096. The official sample evaluation configuration sets 50 turns, 10 counted tools, one minute per task and 60 seconds per command. The historical C01/C02 diagnostic used 40 turns/60 tools/four minutes; those limits are only used in Tier 0 fixture plumbing. B00's archived submission is unchanged.

Each llama.cpp slot has 32,768 tokens; total allocated context is slot count × 32,768. KV stays f16. Q4_0 target, Q4_0 MTP draft, speculative draft-mtp, draft length 3, prefix caching, eager local GGUF rendering and isolated local Docker tasks are proxy deviations. The exact local Jinja template is carried by the hashed GGUF; compiled transport modifications are bound by every runtime DLL hash. Each real model request/response is retained with its exact system prompt and tool declarations. Request auditing asserts seed, sampling, output budget, thinking budget and caching before forwarding.

The fixed **SWE-bench/SWE-bench dev** revision contains 225 tasks. Only dev Parquet is fetched. Dataset SHA-256 is checked before any public projection. Gold/test fields are read only in separate grader workers and never included in solver tasks. Solver archives contain `git archive` of the exact base, with no Git history; grading snapshots are separate. Existing pinned `verify_task` runs gold and empty controls, with exact finite required-test identity reconstruction using each image's actual pytest XML formatter. Qualification requires gold pass, empty fail, every required test executed, no errors/skips/ambiguous identities, empty F2P failed and empty P2P passed. Metadata and masked receipts are retained; raw oracle bodies are not printed.

Four previously solver-exposed tasks are excluded from validation: Marshmallow1343, Pydicom1256, Pydicom1694 and Astroid1196. They may receive authorized controls but never enter the baseline validation set. Two B00 seeds (17,29) classify each qualified eligible task ALWAYS/NEVER/SOMETIMES. UNKNOWN stays explicit for missing or infrastructure outcomes. SOMETIMES defines an exploratory dev comparison panel; it is not disjoint validation.

MTP calibration runs the first three qualified eligible task IDs in frozen lexical order, both seeds, on versus off. Patches and outcomes are compared separately. Its completion is cached by all llama.cpp EXE/DLL hashes, so it repeats only after a runtime change. The 6+6 calibration episodes remain separate from baseline episodes.

Optional variant queue:

```json
[
  {"name": "V01", "submission": "C:/absolute/path/to/versioned/submission"},
  {"name": "V02", "submission": "C:/absolute/path/to/another/submission"}
]
```

```powershell
.\.venv-kaggle\Scripts\python.exe tools\fast_tier\runner.py batch --hours 12 --queue variants.json
```

Variants pair on exact task+seed keys. The predeclared halfway rejection is a **10 percentage point paired deficit** after the first ceil(N/2) tasks, with both seeds completed. This user-requested performance check is the only performance stop. Remaining tasks are NOT_RUN, not losses. The report contains per-task pairs, resolved counts, discordants, exact two-sided McNemar p, paired delta with a 95% task-cluster bootstrap CI, invalid-call rate, turns, submitted/recovered patches and wall time. McNemar is descriptive with two dependent seeds per task; no promotion claim follows from it.

`eval/fast-tier/calibration.csv` is a single append-only submission calibration log. It starts with a header and no invented historical Tier 1 numbers. After an independently authorized hosted submission, pass a complete receipt to `calibration-append --submission-receipt file.json`; duplicate submission IDs are rejected. This command records a receipt only, and cannot submit.

Batch evidence, partial controls, capacity attempts, request traces, scores and cleanup receipts remain under `eval/fast-tier/<batch-id>`. Reusable dataset, base archives and control snapshots stay in WSL at `/home/raydestar/gemma4-fast-tier/data`. Owned server PIDs and task containers are removed by exact receipts; there is no global process kill or Docker prune. A little ceremony is useful when it keeps the butler from sweeping away somebody else's experiment.
