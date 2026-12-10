# Audited local neutral baseline — dev-v2

**Result label:** “Local dev-v2 baseline using GGUF/MTP proxy. Not a Kaggle leaderboard score or hosted-runtime parity claim.”

**Verdict:** Reuse the already completed, frozen B00-neutral first pass. Its ten task-specific unchanged/reference controls are qualified in the pinned local verifier profile, and all ten first-pass agent receipts match the frozen plan. **5 PASS / 10 valid task evaluations (50%)**, with **10/10 manifest coverage**. No new agent inference or benchmark retry was run in this audit. The historical dev-v1 FastAPI collection error remains an ERROR in its original campaign and is not pooled into dev-v2.

## What was selected and when

Both manifests use the same official `tasks.jsonl` (SHA-256 `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6`) and original task repository snapshots. The table gives each official `base_commit`; a task retained in both versions therefore has the same repository revision, not an updated checkout.

| Membership | Task | Repository | `base_commit` |
| --- | --- | --- | --- |
| Both | `fastapi_14356` | FastAPI | `6cf40df24d1d199fd25d034fc87fcae284fc23a2` |
| Both | `fastapi_14786` | FastAPI | `eacbce24c9d299c6a28110d9fc8ac50f53cddb08` |
| Both | `fastapi_12942` | FastAPI | `27c0f7e75fc0ce26ca75295d455eb36f0ca033d3` |
| Both | `rich_4006` | Rich | `27701029082052c6541031b6f139097230253900` |
| Both | `rich_3935` | Rich | `fe55a131c2780fa856464ad04d7d6dc8a1079b72` |
| Both | `rich_3772` | Rich | `2809954800af15b4027364cebf82390fe23dc194` |
| Dev-v1 only | `requests_7309` | Requests | `7407309c8a8a73aa2f4337184025d440bbedab7a` |
| Dev-v1 only | `requests_7328` | Requests | `cbce031327be4f1b4b5fd041ff4dcaa8efa2ce53` |
| Dev-v1 only | `requests_6589` | Requests | `7a13c041dbef42f9f3feb14110f02626f6892e9a` |
| Dev-v1 only | `httpx_3672` | HTTPX | `4acf5c2c37714cc63b5cf71b3e284fca83c90311` |
| Dev-v2 only | `fastapi_14482` | FastAPI | `71a17b5932e38bcf798fcd05c5bb384e6d4db5bf` |
| Dev-v2 only | `fastapi_14794` | FastAPI | `464c359bb03f7ba72330198cc9f44df36194837d` |
| Dev-v2 only | `rich_4077` | Rich | `58ac15120fe254886c10d6253667733c83604cb4` |
| Dev-v2 only | `rich_3934` | Rich | `6764b24739b580c0c32ff5ef0b971ed4cfcf4f75` |

Dev-v1 was selected before this campaign but its first FastAPI agent attempt could not be graded: the original verifier failed collection on `typing_inspection` and `dirty_equals`. The four removed Requests/HTTPX tasks then failed independent verifier discrimination/reference qualification; they were **not known agent failures** and remain visible in the dev-v1 record. Four replacement candidates were declared at **19:59:12 UTC** using public issue descriptions and snapshot metadata, CPU-qualified, and frozen into dev-v2 at **20:08:20 UTC**, before the first dev-v2 agent inference at **20:08:49 UTC**. There was no prior valid agent success on any dev-v2 task; the one earlier invalid `fastapi_14356` attempt was retained, not selectively erased. This is not fully blind selection, however: that invalid trajectory already existed, and selection by verifier feasibility changed the sample from four repositories to **FastAPI and Rich only**. Do not generalize 50% beyond this ten-task local slice or compare it as a same-task dev-v1 score.

## Verifier and protocol qualification

The original `swebench-sandbox:recon` image is preserved as `sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6`. Dev-v2 uses separately versioned `swebench-sandbox:compat-v1`, image ID `sha256:b0d4e08e372757ee1d90749392d5baceea373dcb1282a90c3da9d05451a3ed8d`. Its Dockerfile adds pinned `typing_inspection==0.4.4` and `dirty_equals==0.11`; FastAPI uses a byte-identical task file beside a curated wheel directory, including Starlette `0.50.0`, and a separate cache namespace. Rich uses the original wheel directory and another isolated cache namespace. This is **local verifier compatibility**, not the hosted environment.

The frozen plan (`experiments/campaign-v2/plan.json`, manifest SHA-256 `887a10c04eddadaa59bb8b0945013ebef82c59c06a6e03c7cfde97a9de2f0cca`) pins each control receipt and manifest hash. All 20 control hashes were rechecked in this audit. Each control used the official task-specific test patch and the official `verify_task` clean verifier in a fresh container: unchanged code failed its intended check and the supplied reference passed. Eight negatives had assertion failures; `rich_4006` and `rich_3772` instead ran tests and timed out on their predeclared termination regressions (their logs show 40 and 22 completed test indicators before the hang). All ten references exited 0 with nonempty passes. The six `fastapi_14356` negative-control errors were inline-snapshot **teardown errors after execution**, not collection errors; its reference passed 41 tests. The one skip in `rich_3772` occurs in both controls; the newly added recursive-exception regression test has no skip and passes in the reference. No required regression test was silently skipped.

The agent used unchanged `submissions/e0-neutral/agent.yaml` (SHA-256 `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`), `max_output_tokens: 16384`, the approved pinned main GGUF `179cfb99212709597eae5929112cfca677e1bbf566178b479ae1da0c4772874b`, draft GGUF `53c6d04fd0d2add103ec63c4122a98e0be57fbf1995038689236481805b4a970`, and llama.cpp server `7b886298b688509ced3e92b420edd57dd3d665da72c1fc207d7a537be5870352` (b11146, 32K, MTP3 profile). All three artifact hashes were rechecked. The runner and supervisor match the frozen plan (`3bc49cf6869ec7c863453479b7bd739d3250534149089b6b94cddd7e0a845afc` and `235d0b8dc0ed849a534d00ef2324e4f82cf6d706e03b2d77ae87de9687625496`). Every first-pass B00 receipt has exactly one agent invocation, a successful synthetic WSL tool round trip, the expected task/control/profile/image binding, and an official CLI result matching the ledger. No run has an infrastructure error. Reference patches remained evaluator-side.

Repository `master` has **no initial commit** (`git_commit: null`), so the SHA-256 identities above, the frozen plan and preserved receipts—not an invented Git SHA—are the provenance. Existing project files are largely untracked or ignored; this audit added only a separate historical-patch verification helper/receipt and this report. Unrelated services and Docker containers were not stopped or changed.

## First-pass B00-neutral results

These are **only the ten trial-1 neutral run IDs in `experiments/campaign-v2/plan.json`**. The generic `bench_ledger.py summarize B00-neutral` command combines the later selective repeats and the historical invalid dev-v1 row, producing a different denominator; it is **not** this first-pass score.

| Task | Outcome | Agent task time | Completion tokens | Clean verifier | Receipt |
| --- | --- | ---: | ---: | --- | --- |
| `fastapi_14356` | PASS | 187.26 s | 7,668 | 41 passed | [receipt](runs/gguf-bench-v2-neutral-fastapi_14356-r1-20260925t20082000/receipt.json) |
| `fastapi_14786` | PASS | 96.37 s | 3,387 | 9 passed | [receipt](runs/gguf-bench-v2-neutral-fastapi_14786-r1-20260925t20082003/receipt.json) |
| `fastapi_12942` | PASS | 160.81 s | 7,212 | 1 passed | [receipt](runs/gguf-bench-v2-neutral-fastapi_12942-r1-20260925t20082004/receipt.json) |
| `fastapi_14482` | FAIL | 189.35 s | 7,794 | 1 failed, 2 passed; 40-turn cap | [receipt](runs/gguf-bench-v2-neutral-fastapi_14482-r1-20260925t20082007/receipt.json) |
| `fastapi_14794` | PASS | 98.36 s | 5,658 | 7 passed | [receipt](runs/gguf-bench-v2-neutral-fastapi_14794-r1-20260925t20082008/receipt.json) |
| `rich_4006` | FAIL | 249.42 s | 9,918 | 6 failed, 61 passed; 4-minute cap | [receipt](runs/gguf-bench-v2-neutral-rich_4006-r1-20260925t20082011/receipt.json) |
| `rich_3935` | FAIL | 249.50 s | 11,105 | 2 failed, 20 passed; 4-minute cap | [receipt](runs/gguf-bench-v2-neutral-rich_3935-r1-20260925t20082012/receipt.json) |
| `rich_3772` | FAIL | 203.51 s | 7,657 | Verifier timed out on the regression | [receipt](runs/gguf-bench-v2-neutral-rich_3772-r1-20260925t20082015/receipt.json) |
| `rich_4077` | PASS | 151.31 s | 7,260 | 4 passed | [receipt](runs/gguf-bench-v2-neutral-rich_4077-r1-20260925t20082016/receipt.json) |
| `rich_3934` | FAIL | 180.65 s | 9,656 | 2 failed, 9 passed; 40-turn cap | [receipt](runs/gguf-bench-v2-neutral-rich_3934-r1-20260925t20082019/receipt.json) |

Scheduled **10**; valid completed **10**; **PASS 5, FAIL 5, ERROR 0, BLOCKED/NOT_RUN 0**. Strict clean-verifier solve rate **5/10 = 50%**; coverage **10/10 = 100%**. Cumulative agent task time **1,766.54 s (29m 26.54s)**; median task time **183.955 s**. Sum of full per-run startup/agent/cleanup time **2,079.531 s (34m 39.531s)**, excluding interleaved E01 work and gaps between runs; this is not a contiguous campaign wall clock. Available totals: **77,315 completion tokens**, **4,296,656 cumulative prompt tokens** including **4,118,032 cached**, **316 model calls**, **294 budgeted tool calls**, and **0 continuation events**. The median completion-token count is **7,662.5**. Prompt tokens are repeated per request, not unique source text.

Trace-backed primary B00 failures were an implementation-path mismatch on `fastapi_14482`; relevant but incomplete/wrong source fixes on `rich_4006`, `rich_3772` and `rich_3934`; and a scratch-only/no-library-source patch on `rich_3935`. Budget exhaustion overlapped four of the five failures. `rich_3934` also introduced an additional failing regression. Some verifier-passing patches had path-quality defects (`rich_4077` had tool-text filename contamination); PASS is strict test resolution, not release-ready patch quality. See `FAILURE_TAXONOMY.md`, each run's saved trace/patch/verifier log, and `experiments/patch-audit-v2.json`.

## Archived command evidence and this audit

The baseline was **reused, not rerun**. This is the literal first historical B00 launcher command; the other nine exact JSON command arrays and their start/end exit records are in `experiments/campaign-v2/<run-id>.*.launcher.log`, indexed by the run IDs in the result table. All ten archived launchers exited 0. The parent campaign's documented serialized entrypoint is `python official/probes/bench_campaign.py run --max-runs 1`; the launcher logs are authoritative for the per-task executable and arguments.

```powershell
& 'C:\Users\Ayric\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.11_qbz5n2kfra8p0\python.exe' 'C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\probes\gguf_harness_smoke.py' --submission e0-neutral --task-id fastapi_14356 --experiment-id B00-neutral --arm neutral --trial 1 --run-name gguf-bench-v2-neutral-fastapi_14356-r1-20260925t20082000
```

Read-only checks this turn included `python official/probes/bench_campaign.py status`, `python official/probes/bench_ledger.py validate-slice`, pinned-file SHA-256 checks, Docker image ID checks, and per-run receipt/control/launcher comparisons. After confirming the pre-existing FastAPI verifier repair, the archived dev-v1 agent patch was **newly verified without inference** using:

```powershell
wsl.exe -d Ubuntu-22.04 -- bash -lc 'set -euo pipefail; export TMPDIR=/tmp/gemma4-compat-v1-20260925; /home/raydestar/gemma4-recon/.venv-harness/bin/python "/mnt/c/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp/official/probes/reverify_historical_fastapi_patch.py"'
```

That old patch (SHA-256 `329333614b30e9244fb5f35c6051dc6c0966b58d68df285e762e5243637ff330`) passed **41 tests**, exit 0, in the qualified compatibility image. New receipt: `runs/historical-reverification-fastapi_14356-20260925T235157521956Z/receipt.json`. It is **a new verification of an old patch**, not a fresh agent run and not a dev-v2 baseline datapoint. The original dev-v1 raw FAIL field and `evaluation_valid:false` adjudication remain unchanged as historical evidence of its original collection ERROR. Its agent execution sandbox differed from the dev-v2 run protocol, so it is not pooled.

No holdout evaluation, E01 run, training, paid service, Kaggle submission, model upgrade, or candidate promotion occurred in this audit. One possible next experiment, **proposed only**, is the frozen `E03-tool-call-fidelity.md` on/off-MTP saved-prompt diagnostic, because malformed tool JSON and tool-text filenames were visible in qualified local traces; it must not be mistaken for a tested improvement.
