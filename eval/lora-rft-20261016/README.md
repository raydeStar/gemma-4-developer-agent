# LoRA RFT training pool: held-out bench layout (2026-10-16)

This folder turns Codex's 202-task pool (`eval/dev-loop/20261014-morning/lora-inputs/`) into the bench's
`task_source='heldout'` layout. The tasks come from 20 repositories and none of them is one of the 54 held-out
tasks. Everything here was done on CPU. No model calls were made and nothing was uploaded.

## What is here

| File | Purpose |
|---|---|
| `build_pool_dataset.py` | Verifies the staged pool, then writes `pool/`: `tasks.jsonl`, hard-linked `snapshots/`, `env/<name>/requirements.lock` (21), `env/task-environments.json`, `task-metadata.json`, the shim and `pool-manifest.json`. `inspect_pool` re-hashes every byte and re-applies the held-out exclusions. |
| `pool_fetch.py` | Colab assembler. Small files come flat from the launch dataset. Each snapshot is fetched as a separate file from the already-published `raydestar/gemma-lora-cpu-20261014` (`inputs/snapshots/<iid>.tgz`). Every file is checked for size and sha256. |
| `stage_launch_dataset.py` | Writes `dataset/`: 61 flat files, 30 MB, private. It also writes the paste-in cells `boot_controls.py` and `boot_generation.py`, which pin the launcher hashes. |
| `control_launch.py` | Colab **CPU** gold/empty control for every pool task. It is based on the 25/25 `patch-control-20261014` launcher. |
| `dataset/launch.py`, `dataset/setup_download.py` | The full54 v5l launcher with three changes: a new label, a new dataset, and pool assembly in place of the gemma-heldout download. `setup_install.py` and `run_bench.py` are byte-identical to the full54 v5l run. |
| `dry_run_pool.py` → `dry-run.json` | CPU dry run. **PASS**: 202 rows from 20 repos; 227 files and 1,074 metadata files verified; swegemma 0.2.11 `load_tasks` loads 202/202 under the WSL harness venv; no reserved task. |

**Bench changes** are in `dev/kaggle-bench/dataset/bench_heldout.py`. All three are optional; held-out runs behave exactly as before.

- **`env/task-environments.json`** routes a task to a non-prefix environment. Only `mpmath_944` needs it: it goes to `mpmath-r2`, and the other 8 mpmath tasks use r3. No task-ID prefix is shared by two repos, and the builder would route a collision automatically if one appeared.
- **`task-metadata.json`** gives each task its own environment containing Codex's staged `.dist-info` files. This generalizes sqlfluff's `egg_info` env, with no build step. The metadata is confined to `.dist-info` and hash-checked.
- **`group_parallel`** is a new setting with default 1. One task per environment means 202 groups. Without parallel groups they would run one after another at 2 streams. `group_parallel=3` gives the intended 3 tasks × 2 arms = 6 streams.

**Tests:**
- `dev/colab/test_heldout_bench.py`: 4 new tests, all passing.
- `test_pool.py`: 10 tests, all passing, including a round trip that assembles the whole 6.8 GB pool through `pool_fetch` with every hash checked.
- Old held-out, layout and downloader tests: all pass on Windows and under the WSL harness venv.
- `dev/lora/test_onpolicy_remote_controls` has one failure, which predates this work: it fails the same way with the original `bench_heldout.py`.

## Why no 6.8 GB re-upload

The bytes are already on Kaggle in Codex's private `raydestar/gemma-lora-cpu-20261014`. Only its whole-archive download fails. Single-file downloads work: Codex fetched `flask_4575.tgz` back, and its sha matched (`lora-cpu-remote-check/`). So:

- 202 single-file snapshot fetches run 4 at a time, with hash-checked retries of the transfer only.
- A ~30 MB launch dataset carries everything else.

**Fallback if that dataset is gone or single-file fetches fail:** split `pool/snapshots` into private datasets of fewer than 190 files and about 1.5 GB each. Then point `pool-manifest.json`'s `remote_snapshots` at them; `pool_fetch.assemble` does not change.

## Next steps (owner / Claude)

1. **Upload one small private dataset.**
   - Run `kaggle datasets create -p eval/lora-rft-20261016/dataset --dir-mode skip` (it is private by default; never use `--public`).
   - Check that `raydestar/gemma-lora-cpu-20261014` still exists.
2. **CPU control (Colab CPU runtime, `KAGGLE_API_TOKEN` secret).**
   - Paste `boot_controls.py` into one cell and run it once.
   - It runs gold and empty once per task (202 × 2), offline, with `group_parallel` 2.
   - It installs about 21 + 202 environments. Expect roughly 2–3 h of a cheap CPU runtime.
   - Evidence goes to `raydestar/gemma-colab-bench` (`lora-pool-controls-20261016/controls/verdict.json`). The runtime releases itself.
   - **Pass:** gold resolves, empty does not, and tests are collected for every task.
   - **Failed tasks are excluded, not rerun:**
     - Run `python eval/lora-rft-20261016/stage_launch_dataset.py --out eval/lora-rft-20261016/dataset-v2 --exclude-failed <verdict.json>`.
     - Then run `kaggle datasets version -p eval/lora-rft-20261016/dataset-v2 -m "exclude control failures"`.
     - This also rewrites the boot hashes.
3. **Generation (Colab A100, after step 2 passes).**
   - Paste `boot_generation.py` and run it once.
   - Config (`dataset/bench_config.json`):
     - bundles `v5l-a` and `v5l-b`, byte-identical copies of `submissions/v5l-bflimits`, checked against the bytes of the full54 run;
     - `task_parallel` 3, `concurrency` 2, `group_parallel` 3, `time_scale` 1.6;
     - tasks interleaved across repos, so a time cap leaves a balanced sample;
     - `max_bench_minutes` 460, inside the launcher's 520/530-minute caps.
   - Results go to `raydestar/gemma-colab-bench` under `lora-rft-generation-v5l-x2-20261016`.
4. **Cost warning.**
   - Workload: 404 attempts at about 5 min each across 6 streams, plus per-group child start-up. That is about 6–7.5 h of A100 at 6.77 CU/h, roughly **45–60 units**.
   - That is above the plan's 20–35 units, which assumed about 2.5 h of wall time.
   - Any unfinished rows are recorded as skipped and kept, not retried.
   - For more streams, raise `group_parallel` to 4 (8 streams). This is untested for vLLM stability.
