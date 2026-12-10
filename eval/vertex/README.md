# Colab bench on Vertex AI (Spot A100-40GB)

The existing Colab bench (hash-pinned `launch.py` from `raydestar/gemma-day-20261014`) runs unchanged as a
Vertex AI CustomJob in `us-central1`, using the project's "Custom model training preemptible Nvidia A100 GPUs per
region: 8" quota. Nothing here has been submitted. Every spend step below is the owner's to run.

| File | Role |
|---|---|
| `bootstrap.sh` | Container entry, embedded in the job as `bash -c`: apt python3.12/venv/dev, build-essential, git, procps; `/opt/boot` venv; unpacks and hash-checks the runner. |
| `run_bench_vertex.py` | The runner. Reads the Kaggle token from Secret Manager, shims `google.colab`, runs preflight, downloads `launch.py` and checks its hash, refuses a label that already has evidence, then `exec`s it. `--launch-file launch_X.py` (2026-10-20) runs another pinned launcher from the same dataset, so parallel jobs can share one dataset (`submit_job.py spec --stage DIR --launch-file launch_X.py` reads the pin from `DIR/boot_X.py`). |
| `submit_job.py` | `spec` / `submit` / `status` / `cancel` / `costs`. Prints the cost before submitting. `submit` and `cancel` need `--confirm`. |
| `test_vertex.py` | CPU-only tests, 33 in all. 29 run on Windows; the 4 end-to-end runner tests need POSIX, so run them in WSL. |

## Price (us-central1, list prices read 2026-10-18)

| Item | $/hour | Source |
|---|---|---|
| Compute Engine Spot `a2-highgpu-1g` (12 vCPU, 85 GB, 1x A100-40GB) | 2.20401 | [Spot VMs pricing](https://cloud.google.com/spot-vms/pricing), [accelerator-optimized pricing](https://cloud.google.com/products/compute/pricing/accelerator-optimized) |
| Vertex management fee, `NVIDIA_TESLA_A100` | 0.44009 | [Vertex AI pricing](https://cloud.google.com/vertex-ai/pricing), custom training > Accelerators |
| Vertex on-demand `a2-highgpu-1g` (GPU included) / Compute Engine on-demand | 4.42525 / 3.67339 | same pages |
| Boot disk, pd-ssd, 300 GiB x $0.000267808 | 0.08034 | Vertex AI pricing > Disks |

According to the Vertex pricing page, Spot custom training is "billed according to Compute Engine Spot VMs pricing",
plus management fees. The page does not list a machine-level management fee for A2, so the estimate is a range:

- **Low: $2.72/h.** CE Spot, plus the A100 fee, plus disk.
- **High: $3.04/h.** CE Spot, plus the whole Vertex on-demand premium over Compute Engine ($0.75), plus disk. Every guard uses this figure.
- **On demand, for comparison: $4.51/h.**

| Run | Expected | Hard cap (expected + 1.5 h) |
|---|---|---|
| full54 pair, 4.5 h | **$12.26–13.66** | 6 h, at most **$18.22** |
| swing20 screen, 2.5 h | **$6.81–7.59** | 4 h, at most **$12.14** |

At the high rate, the $340 of credit buys about 25 full54 pairs or 45 swing20 screens. That assumes the credits
apply to Vertex and Compute Engine; check under Billing > Credits.

How billing works:

- Usage is charged in 30-second increments with no minimum ("No minimum usage duration for Training… charged in
  30 second increments").
- The clock starts when the job starts running. Queueing and Spot waits are not billed ("You don't pay for the time
  that the job is in a queue or preempted"). Image pull, apt and pip time are billed: roughly 10–15 minutes of
  setup, about the same as on Colab.
- Spot prices "can change up to once every day". Before a big batch, re-read the Spot page and update
  `PRICES['ce_spot_machine']` in `submit_job.py`.
- Kaggle downloads are ingress, which is free. Evidence uploads are a few MB. Cloud Logging stays inside its free
  50 GiB.

## Container choice

The image is `nvidia/cuda:12.8.1-devel-ubuntu24.04`. Its index digest is
`sha256:520292dbb4f755fd360766059e62956e9379485d9e073bbd2f6e3c20c270ed66` (5.2 GB compressed, from Docker Hub,
which Vertex accepts).

- **Ubuntu 24.04** ships python3.12 as its system Python. `setup_install.py`'s `uv venv -p 3.12` and its
  `apt-get install python3.12-venv` therefore work as they do on Colab. If you pass a 22.04 image with `--image`,
  `bootstrap.sh` falls back to deadsnakes.
- **devel** includes nvcc and CUDA headers, as Colab does, so a FlashInfer or Triton JIT path cannot fail on a
  missing toolkit. `build-essential` and `python3.12-dev` cover Triton's C launcher and any sdist in a task's
  `requirements.lock`. The `runtime` tag would be 3 GB smaller but has no nvcc.
- torch 2.10+cu128 and vLLM 0.19.1 bring their own CUDA user-space libraries. Only the host driver matters. The
  preflight logs the driver's CUDA version, and if it is older than 12.8 it puts the image's
  `/usr/local/cuda/compat` forward-compatibility libraries on `LD_LIBRARY_PATH`.
- The Vertex/Deep Learning prebuilt PyTorch images were rejected because they use Python 3.10 or 3.11 and older
  torch. The wheelhouse needs 3.12, and the venv installs its own torch anyway.

## What the runner changes, and what it does not

`launch.py`, `setup_*.py` and the bench files run byte-for-byte as staged. Hashes are checked twice: once by the
runner and once by `members.json`. Only the environment differs:

- **`google.colab` shim.** `userdata.get(k)` returns `os.environ[k]` or raises `SecretNotFoundError`.
  `runtime.unassign()` returns when called from the main thread (the end of `launch.py`). From the 530-minute cap
  thread it flushes and exits with code 3. `google` stays a namespace package, so `google.auth` and
  `google.protobuf` still import.
- **`/content` on the 300 GB boot disk**, with cwd `/content`. Preflight requires 200 GB free, one A100, and the
  expected `TIME_SCALE`. It also logs CPU count, RAM and `/dev/shm`.
- **Token handling.** The token is read from Secret Manager using the job service account's token from the metadata
  server. The job spec contains no token, only the runner (base64 plus its sha256) and plain arguments. In-process
  stdout and stderr are redacted.
- **No automatic retries.**
  - The job sets `disableRetries: true` and `restartJobOnWorkerRestart: false`.
  - The Vertex docs say a preempted Spot job "fails with a STOCKOUT error and Compute Engine tries to restart the
    job up to six times". As a second guard, the runner exits with code 4 before `exec` if the label's per-run
    evidence dataset already has files.
  - Consequence: re-running an already-run label (including the staged `full54-v5lrft-vs-v5l-hostedcap-r2` example)
    is refused. Stage a new label.
- **Soft deadline.** 20 minutes before the Vertex timeout, the runner sends SIGTERM to the bench process group.
  `launch.py` then runs its own `capture()` and uploads evidence before Vertex kills the container. Periodic
  20-minute snapshots cover a Spot preemption.

Exit codes:

| Code | Meaning |
|---|---|
| 0 | complete |
| 1 | `launch.py` raised, or the run was incomplete |
| 3 | 530-minute cap |
| 4 | refused: evidence already exists for this label |
| 5 | secret unavailable |
| 6 | `launch.py` hash mismatch |
| 7 | apt failed |
| 8 | preflight failed |

## One-time owner setup (about 10 minutes)

Work in a free CPU Colab notebook. You can also use local gcloud later.

```python
from google.colab import auth; auth.authenticate_user()
!gcloud config set project <gcp-project>
!gcloud services enable aiplatform.googleapis.com secretmanager.googleapis.com
!gcloud iam service-accounts create gemma-bench-runner --display-name="Gemma bench Vertex jobs"
```

1. **Create the secret in the console, so the value never touches a command line.** Go to Security > Secret Manager
   > Create secret. Name it `kaggle-api-token`, paste the Kaggle API token as the value, and leave everything else
   at the defaults.
2. **Let the job's service account read that one secret, and nothing else:**

   ```python
   !gcloud secrets add-iam-policy-binding kaggle-api-token \
       --member=serviceAccount:<service-account> \
       --role=roles/secretmanager.secretAccessor
   # Recommended, so container logs are never blocked by the custom account:
   !gcloud projects add-iam-policy-binding <gcp-project> \
       --member=serviceAccount:<service-account> \
       --role=roles/logging.logWriter
   ```

Why a dedicated service account, and not the default "Custom Code Service Agent"? Vertex's access-control page says
that code needing a `cloud-platform`-scoped OAuth token "must use a custom service account". Secret Manager REST
needs exactly that scope. As project Owner, you already hold `iam.serviceAccounts.actAs`, which is needed to attach
the account. Vertex `containerSpec.env` has no secret-reference field (checked against the v1 discovery document), so
the metadata server plus Secret Manager REST is the documented path.

## Spend guard: set this before the first job

Use three layers, because no single one is complete.

1. **Spend cap on Vertex AI: $100.** Billing > Budgets & alerts > Create budget > select **Spend cap enforcement**,
   name it `vertex-cap-100` > Next. For the scope, choose project `<gcp-project>` and service
   **Gemini Enterprise Agent Platform (formerly Vertex AI)** (`aiplatform.googleapis.com`) > Next. Set the target
   amount to $100 > Next > Finish. Alerts go automatically to billing admins and project owners at 50%, 80% and
   100%. Source: [Manage spend cap budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps).
   Caveats from that page:
   - The cap is monthly only.
   - It uses gross, list-price estimates before credits, which suits a credit-funded account.
   - Enforcement "isn't instant".
   - In-flight usage and "persistent resources (such as compute…)" keep running, so treat it as a block on new jobs,
     not a kill switch.
   - Vertex documents that Spot and reservation usage is billed on the Compute Engine SKU plus a Vertex management
     fee SKU. If training follows suit, an `aiplatform`-only cap may see only the fee. That is why layers 2 and 3
     exist.
2. **Alerts-only budget on the whole project: $100.** Create budget > Alerts only. For the scope, select this
   project and all services. Under Credits, **untick** the credit types; otherwise credits make spend look like $0
   and no alert ever fires. Set the amount to $100, with thresholds at 25, 50, 75, 90 and 100% actual plus 100%
   forecast.
3. **The script's own ledger.**
   - `submit` refuses when the worst-case cost of all `cost-tag=gemma-bench` jobs, plus this job's hard cap, exceeds
     `--ledger-cap` (default $100).
   - It also refuses while another tagged job is still active, unless you pass `--allow-concurrent`.
   - Each job has a hard Vertex `timeout`.
   - `costs` lists jobs with start, end, billed hours and dollars. The Billing report, filtered to the
     `cost-tag:gemma-bench` label, is the authority.

## Time-scale calibration

- `launch.py` selects `time_scale` from the unique key of `time_scale_by_gpu` contained in
  `nvidia-smi --query-gpu=name,memory.total`. On `a2-highgpu-1g` that string is
  `NVIDIA A100-SXM4-40GB, 40960 MiB`, so the key is `40GB` and the scale is **0.61**. A test asserts this, and the
  preflight prints `expected_time_scale` before any spend.
- Colab's A100 runtime looks like this same machine shape: 12 vCPU, about 85 GB RAM, the A100-SXM4-40GB part. The
  0.61 calibration should therefore transfer.

Risks:

- **Different hosts.** Spot VMs may land on another host or CPU generation. The driver version also differs.
- **Disk throughput.** pd-ssd throughput scales with size: 300 GB is about 144 MB/s and about 9k IOPS. That slows
  model load (setup only) and possibly the per-task venv and test I/O that counts against the agent's time. If the
  smoke run is slow on I/O, `--boot-disk-gb 500` costs about $0.05/h more.
- **Different OS.** Ubuntu 24.04 instead of Colab's 22.04, with apt python3.12 3.12.3.
- **A failed match stops early.** If the GPU string ever lacked `40GB`, `launch.py` would stop with
  "No unique time_scale" before the model loads. That costs about 10 minutes of setup, not the run.

Check after the first run: `screen_report.py` prints the per-call latency against Colab's reference (ITL 25.4 ms,
prefill 0.63 s at N=2). Keep 0.61 only if they agree within about ±5%.

## Each run

1. Stage a new label with the usual tool, then publish it with the usual
   `kaggle datasets version ...` command it prints.
2. Locally, run `python eval/vertex/submit_job.py spec --stage eval/dev-loop/<stage> --out job.json`. This prints
   the estimate and writes the JSON.
3. Upload `eval/vertex/submit_job.py` and `job.json` to the Colab Files pane, then:

   ```python
   !python submit_job.py submit --spec-file job.json             # shows $, refuses
   !python submit_job.py submit --spec-file job.json --confirm   # creates the job
   !python submit_job.py status JOB_ID      # or: costs
   !gcloud ai custom-jobs stream-logs JOB_ID --region=us-central1
   ```

4. Read the results exactly as for Colab: `python eval/dev-loop/screen_report.py --fetch <label>`. Add the dev-loop
   row to `STATUS.md` with the denominator visible.

If a Spot job sits in PENDING for more than an hour, no capacity is available. Pending time is free, but run
`cancel JOB_ID --confirm` rather than leaving it queued indefinitely.

## First smoke: swing20, about 2.5 h, $6.81–7.59, cap $12.14

The point is to calibrate Vertex against Colab, not to test a new idea. Use a pair that already has Colab numbers,
under a new label:

```
python eval/dev-loop/prepare_screen.py --baseline ext-budgetfit-v5 --candidates v5l-bflimits \
    --tasks swing20 --out 20261018/vertex-smoke-swing20 --label vertex-smoke-swing20-v5l-vs-bf5-20261018
kaggle datasets version -p "eval/dev-loop/20261018/vertex-smoke-swing20/dataset" -m "vertex-smoke-swing20-v5l-vs-bf5-20261018"
python eval/vertex/submit_job.py spec --stage eval/dev-loop/20261018/vertex-smoke-swing20 --out job.json
```

Then submit from Colab as above. Pass if all of the following hold:

- `VERTEX PREFLIGHT` shows one A100-SXM4-40GB, the expected time scale `["40GB", 0.61]`, and at least 200 GB free.
- Setup completes: `Pinned scorer packages and sources matched`.
- 40/40 rows return with 0 infrastructure rows.
- Evidence uploads.
- Per-call latency is within about ±5% of Colab's.

Solves on 20 tasks are noise-level evidence. This run checks plumbing and speed, not which candidate is better.
