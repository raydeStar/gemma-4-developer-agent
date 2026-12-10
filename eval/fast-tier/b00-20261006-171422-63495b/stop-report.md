# TIER1-PROXY — first B00 batch stopped

The frozen batch stopped on a llama.cpp runtime crash during the two-slot MTP capacity probe. No retry or alternate launch followed. The 12-hour limit was not reached: batch execution took 46.843 seconds.

Implemented deliverables are in `tools/fast_tier`: recorded mock replay, finite batch owner, pinned harness/verifier bridge, capacity measurement, gold/empty qualification, two-seed B00 classification, MTP comparison cache, paired variant queue/statistics, and a receipt-driven calibration CSV. CPU checks passed. Qualification and inference episode paths have not been validated in a live task batch.

| Stage | Result |
|---|---|
| Tier 0 | PASS in about 1.7 seconds after imports; all 143 saved responses replayed; all 31 invalid edits rejected; explicit submission and fallback recovery passed |
| CPU tests | 6 passed |
| Pinned compiler preflight | PASS; ADK 1.36.1, swegemma 0.2.7, adk-submission 0.2.12; six tools; thinking 4,096; output 16,384; temperature 0.2, top-p 0.95, top-k 64 |
| Dataset binding | Full SWE-bench dev, 225 tasks; four exposed exclusions; 221 eligible before qualification |
| One-slot capacity | READY at 32,768 tokens, MTP ON; 8.125 seconds including the short generation probe; baseline 516 MiB; physical GPU peak 21,771 MiB |
| Two-slot capacity | CRASH while loading the MTP draft; baseline 507 MiB; physical GPU peak 23,912 MiB |
| Gold/empty qualification | NOT_RUN: 0/450 controls; manifest is unqualified |
| MTP task comparison | NOT_RUN |
| B00 baselines | NOT_RUN: 0 episodes; no resolved rate, tags, discriminative panel or episodes/hour measured |

Exact failure at process log time 6.799 seconds: `llama_model_load: error loading model: invalid vector subscript`, followed by `failed to load draft model` and process exit. This is **SERVER_CRASH**, not a verified memory error. The successful one-slot result is a lower bound on usable parallelism; it does not establish a memory ceiling or MTP equivalence.

The raw `capacity.json` contains an incorrect `maximum_established: true` bookkeeping field because the implementation sets it for any terminal probe error. **That field is invalidated by `capacity-adjudication.json`: maximum not established.** The frozen code and original receipt remain unchanged; this correction does not authorize another batch. A proposed future code correction is recorded separately.

The six-tool B00 control remains unchanged. This separately labelled tier uses the official sample evaluation limits: one minute, 10 counted tools, 50 turns and 60 seconds per command. The historical C01/C02 fixtures used different diagnostic budgets; Tier 0 deliberately expands mock turns and disables compaction to consume every saved response. Mock patches are plumbing artifacts and carry no repair score. Exact model requests are retained by the episode runner, but no task inference request was made in this stopped batch.

Cleanup verified: both owned llama.cpp PIDs (23140 and 29488) stopped, no llama.cpp processes remain, no task containers were started, and Docker has no running containers. GPU returned to 510 MiB used / 23,629 MiB free on a 24,564 MiB device. All frozen files still match their batch fingerprints. Scripts, fixtures, dataset and receipts are retained. No packages, shared base, prior CT receipts, candidates, production services or Kaggle submissions were changed.

Recommendation: **STOP** this batch. Diagnose the two-slot MTP draft-loading crash before claiming maximum parallelism or starting unattended qualification/baselines. A separately frozen future batch could use the proven single slot, explicitly recording that the parallelism ceiling remains unknown. No current comparison demonstrates hosted improvement.
