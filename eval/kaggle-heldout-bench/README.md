# Kaggle 4xL4 held-out bench (prepared 2026-10-15, NOT launched)

> **2026-10-16 update: now offline.** Kaggle grants 4xL4 only to kernels with the competition attached, and those
> must run with internet off (without it, two pushes got 2x T4). `kernel-metadata.json` now has
> `competition_sources: ["gemma-4-developer-agent"]` and `enable_internet: false`, and attaches
> `raydestar/gemma-offline-wheels-20261016` (staged in `eval/offline-wheels-20261016/dataset`, not yet published).
> `setup_install.py` is no longer run. Instead `offline_runtime.py` from that dataset (sha-pinned in the runner)
> installs the competition wheelhouse the way the starter does, adds uv and py-spy, and sets `UV_OFFLINE` and
> `UV_FIND_LINKS` so every per-repo `uv pip sync` resolves from the staged wheels. The "Needs internet" statements
> below are superseded. Publish the wheel dataset before pushing.
>
> **2026-10-17: harness-only runtime.** v3 and v4 broke grading: v3 had no harness in the task envs, and in v4 the
> image's ~970 packages, including pytest11 plugins like langsmith, leaked into the test sandboxes, so 100/108 test
> runs exited 1. `offline_runtime.py` now mirrors Colab's layout:
> - a standalone CPython 3.12.13 (shipped in the wheel dataset) is the root interpreter;
> - `/content/py312` is a venv whose site-packages is a symlink farm of exactly Colab's 246 harness distributions,
>   taken from the image, plus pytest-timeout;
> - the bench code is linked unchanged.
>
> Before vLLM starts, the kernel builds every task env and runs pytest collection in a swegemma-style sandbox
> venv. It aborts with `ENV_SMOKE_FAILED` if a foreign path or plugin appears.

Runs the Colab full54 queue from the bench dataset `raydestar/gemma-day-20261014` on Kaggle's free 4xL4, the
scorer's hardware: vLLM TP=4, task_parallel=1, concurrency=2 (paired arms), time_scale=1,
`google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2`. Nothing was pushed, versioned or run.

## Contents

| Path | What |
|---|---|
| `pulled/notebook-a`, `pulled/notebook-b` | `kaggle kernels pull -m` of notebooks A and B (both status COMPLETE, last run 2026-10-11 ~05:13 UTC). Summary: `pulled/PULLED_METADATA.json` |
| `kernel/` | **Ready to push.** New private script kernel `raydestar/gemma-heldout-bench-l4` |
| `kernel-notebook-a-fallback/` | The same runner as a new version of notebook A, only if the new kernel cannot get the pinned image |
| `cpu_check.py` | CPU-only checks (no Kaggle calls). `--build-fallback` regenerates the fallback notebook from the runner |

## Pulled notebooks A and B

Both are identical: GPU on, **internet off**, `machine_shape: NvidiaL4`, pinned by
`docker_image: gcr.io/kaggle-private-byod/python@sha256:37c64f7d...d461` (Python 3.12.13). Sources: wheelhouse
`metric/gemma-4-developer-agent-wheelhouse`, `raydestar/gemma-dev-bench-files` (A) or `-b` (B),
`raydestar/gemma-lora-adapters`, competition `gemma-4-developer-agent`, model `google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2`.
Cells: the starter wheelhouse install into system Python, the sample_submission copy, and the `exec` of `bench_entry_gemma.py`.

**You don't need to push a new version of A or B to keep the pinned image.** The pin is the
`docker_image` digest in kernel-metadata. The `kaggle kernels push` path honours it for new kernels too:
`raydestar/gemma-env-freeze` was a new script kernel pushed 2026-10-11 with this digest, and it ran Python 3.12.13
(`eval/kaggle-bench/env-freeze/output`). That one was CPU-only. The GPU + `NvidiaL4` combination on a new kernel is
untested, so the fallback directory is there in case it fails.

## Design

- **Inputs are attached, not downloaded.** Attached: the bench dataset `raydestar/gemma-day-20261014` (latest version
  at push time), `raydestar/gemma-heldout` (3.5 GB, mounted at `.../gemma-heldout/heldout/heldout/`, which `bench_heldout.data_directory`
  already handles), the wheelhouse, the model and the competition. The heldout run doesn't read the competition data. It is
  attached for parity with A/B and the wheelhouse terms. The model mounts at `/kaggle/input/models/google/gemma-4/other/...`.
  This is the path the scorer used in our earlier Kaggle traces.
- **The bench logic is reused, not copied.** The runner builds `/content/{kaggle_input,working}` as symlinks to the Kaggle mounts.
  That gives the Colab paths the bench files expect without rewriting a file. It then:
  1. checks `members.json` hashes (as `launch.py` does);
  2. runs the held-out completeness check from `setup_download.py`;
  3. `exec`s `setup_install.py`. This builds the same uv Python 3.12 venv `/content/py312` as on Colab and asserts the pinned
     vllm 0.19.1 / swegemma 0.2.11 / adk-submission 0.2.13 package versions and source hashes. One line is changed: the
     `apt-get install python3.12-venv` step is skipped if `ensurepip` already exists, otherwise it runs non-fatally after
     `apt-get update`. The outcome is recorded;
  4. runs `run_bench.py` unchanged (stall watchdog, then `bench_main_gemma.py` in heldout mode). That builds the per-repo
     held-out uv venvs in `/content/heldout-runtime` and runs one interpreter group per repo (and per sqlfluff task);
  5. uses `launch.py`'s loop and verdict rules. Execution is capped at `queue.json`'s 520 min from session start. The
     infrastructure-row rules (exception, skipped, exit 2, conftest/collection errors) are the same.
  `launch.py` and `setup_download.py` themselves aren't used, because they import `google.colab` and download inputs that Kaggle mounts.
- **Held-out env building on the pinned image works on paper, but nobody has run it there.** The image has `/usr/lib/python3.12`
  (3.12.13). It has no `uv`, and `setup_install.py` pip-installs it. `uv venv` doesn't need `ensurepip`, and swegemma's
  sandbox falls back to a pip-less venv if `ensurepip` is missing. The runner records `ensurepip` before and after.
  **Internet is required.** `uv`, the vLLM dependency set (torch cu128 index) and the held-out `requirements.lock`
  syncs all come from PyPI. That is why `enable_internet: true`, unlike A/B.
- **Outputs** go to `/kaggle/working/kaggle-l4-<bundleA>-vs-<bundleB>/`: `kaggle-run.json` (host, GPU, layout,
  install minutes, ensurepip, per-phase result, verdict), `structural-full54.log`, `working/full54/**` (summary,
  groups, traces, `runtime-identity.json`, `pip_freeze.txt`), plus a zip of the same. The script always exits 0 so Kaggle
  keeps the output. Success or failure is in `verdict` (`COMPLETE_AWAITING_READOUT`, `...incomplete/infrastructure...`, or `ERROR` + `error.txt`).
  Python envs and sandboxes stay outside `/kaggle/working`, which has a 20 GB limit.

## Launch steps (owner)

1. Make sure `raydestar/gemma-day-20261014`'s **latest version** holds the `queue.json`/bundles you want to run. The
   kernel attaches whatever is latest at push time. Today that is full54 v5d-heredit2 vs v5e-early. On Kaggle that run
   would repeat the Colab run on new hardware. It would not add a new comparison.
2. Check the weekly GPU quota in the Kaggle editor. You need at least about 17 h free, see the costs below.
3. `python eval/kaggle-heldout-bench/cpu_check.py` should print `ALL CPU CHECKS PASSED`.
4. Push (this starts the run):
   `dev/kaggle.sh kernels push -p eval/kaggle-heldout-bench/kernel`
5. Monitor: `dev/kaggle.sh kernels status raydestar/gemma-heldout-bench-l4`. Expect GPU and install failures in the first
   ~20 min and the first `PROGRESS` line by ~35 min.
6. Pull: `dev/kaggle.sh kernels output raydestar/gemma-heldout-bench-l4 -p eval/kaggle-bench/<stamp>-heldout-l4`
   and read `kaggle-run.json` → `verdict` first.

Fallback, only if step 4 lands on a non-3.12 image or a non-L4 machine (the runner aborts in its first minute on
a GPU mismatch, and the identity assertion fails on package drift): `dev/kaggle.sh kernels push -p
eval/kaggle-heldout-bench/kernel-notebook-a-fallback`. This writes a new version of notebook A with the same runner and
different attached datasets. Notebook A's earlier versions stay in its history.

## Cost and runtime

- **Quota.** L4x4 burns **2 GPU-quota hours per notebook hour** (STATUS, confirmed in the competition overview). The
  quota is 30 h/week and resets Saturday 00:00 UTC, which is 15 notebook hours. No money is spent.
- **Runtime estimate for one 54-pair run, about 6.5–7.5 notebook hours (13–15 quota hours).**
  - Colab A100 (tp=1, conc 2) bench time was 5.39 h and 5.66 h over the last two full54 runs.
  - Model latency on Kaggle L4 at concurrency 2 was 9.99 s/request (run 16), against 8.61 s on the A100 at parity. That
    is about 1.16x, so roughly 6.2–6.6 h of bench time.
  - Setup adds about 25–40 min: uv/vLLM install about 10–15 min, held-out envs (4 repo envs + 21 sqlfluff metadata envs)
    about 10–15 min, and vLLM startup on L4 TP=4 at 6–7 min (runs 16–18: 355–428 s).
  - **Hard ceiling:** 520 min of execution plus capture, about 8.8 h (17.5 quota h). That fits the 12 h session but
    takes most of a week's quota. Realistically you get **one full54 per weekly quota**, not two.

## Known risks / blockers

1. **Not yet run on Kaggle, so treat it as unproven** until one run returns `COMPLETE_AWAITING_READOUT` with no infrastructure rows.
   Unverified pieces:
   - `/content` must be writable (Kaggle runs as root);
   - a new GPU kernel must take the pinned digest with `NvidiaL4`;
   - internet must be available in a GPU session (the account needs phone verification);
   - PyPI/cu128 downloads (~5–8 GB) must succeed.
2. **The parity caveat is the one to remember.** With `time_scale=1` on L4 at concurrency 2, each call is about 15%
   slower than hosted (9.99 vs ~8.7 s). Sessions therefore get fewer calls within the 10-min cap than on hosted or on
   Colab at parity, which biases toward timeouts. Run 16 used `time_scale` 1.25 for this reason, and about 1.15 would
   match per-call speed. As requested, the queue's 1.0 is kept. Changing it means a new `queue.json` in the dataset (a separate decision).
3. **The bench dataset version is not pinned.** Kaggle attaches the latest version. `members.json` only checks that the
   version is self-consistent. The run records every member hash in `kaggle-run.json`.
4. **The Kaggle image's own packages are visible to tests, which is not the case on Colab.** swegemma's sandbox venvs use
   `system_site_packages=True` (swegemma 0.2.11 `sandbox/subprocess.py`). Their base interpreter is the image's
   `/usr/bin/python3.12`, so the image's 932 dist-packages sit *behind* the held-out env and `/content/py312`. Pinned
   repo packages still win. Extra packages, including any pytest plugins that load through entry points, become importable.
   On Colab the Python 3.12 dist-packages are nearly empty. This is closer to the hosted scorer, which runs in this image,
   but it is a Colab/Kaggle difference. **If the first Kaggle run shows collection or conftest errors that Colab never
   showed, suspect this first.** The runner flags such rows as infrastructure.
5. **An overrun past 12 h would lose output.** The 520-min internal cap prevents it, provided setup does not stall.
   Install steps have no internal timeout, but a stall still ends at Kaggle's 12 h. One retry is not automatic (AGENTS.md).
6. **Policy.** This is a dev-loop test on held-out tasks under `DEV_LOOP.md`. It is not validation, promotion or upload
   evidence. Record it in the run log like the Colab full54 runs.

## CPU check (2026-10-15)

```
runner compiles
local dataset matches members.json: 30 files
setup_install.py rewrite + bench files compile
phase full54 ['v5d-heredit2', 'v5e-early'] 54 tasks; cap 520 min
kernel metadata ok
notebook-A fallback embeds the current runner
ALL CPU CHECKS PASSED
```
The local copy `eval/dev-loop/full54-v5e-vs-v5d-20261015/dataset` matches the published `gemma-day-20261014` file
sizes (listing of 2026-10-15 11:44 UTC).
