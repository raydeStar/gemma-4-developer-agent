# GCP 4×L4 parity rig: quota request (owner action)

## Goal

Run the official evaluator in Docker on 4×NVIDIA L4. That matches the hosted scorer's hardware and per-task sandbox, which Colab and Kaggle notebooks cannot. Paid from the $40 GCP credit using spot VMs, at roughly $1.5–2/h, so ~$12–15 per full 54-task paired run.

## Steps (Google Cloud console, ~5 minutes)

1. **Project and billing.** Go to console.cloud.google.com and pick (or create) a project. Make sure **Billing** is linked to the account holding the $40 credit.
2. **Enable Compute Engine.** APIs & Services → Library → "Compute Engine API" → Enable.
3. **Request quotas.** IAM & Admin → **Quotas & System Limits**. In the filter box, search each name, select the row for region **us-central1** (or the "global" row where noted), click **Edit quota** and request:

   | Quota name | Scope | Request |
   |---|---|---|
   | GPUs (all regions) | global | 4 |
   | NVIDIA L4 GPUs | us-central1 | 4 |
   | Preemptible NVIDIA L4 GPUs | us-central1 | 4 |
   | CPUs | us-central1 | 48 |
   | Persistent Disk SSD (GB) | us-central1 | 500 |

   If us-central1 refuses or has no L4 capacity, us-east4, us-west1 or europe-west4 also offer L4.
4. **Justification text** (paste into the request):

   > Running a 4×L4 benchmark (g2-standard-48, spot) to reproduce a Kaggle competition's evaluation environment for a coding-agent model (Gemma 4 31B). Short batch jobs of about 8 hours each, a few per month, stopped when idle.

5. **Wait for approval.** Google usually answers by email within minutes to a day.

## Once approved

Claude prepares the rest:
- the machine (g2-standard-48, 4×L4, spot, 300 GB SSD, Deep Learning VM image with CUDA and Docker);
- installing the official wheelhouse;
- running the held-out panel with the official Docker sandbox;
- uploading evidence;
- auto-stopping the VM.

Every VM start and spend is confirmed with the owner first.
