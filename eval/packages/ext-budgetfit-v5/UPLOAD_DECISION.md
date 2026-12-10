# Upload decision: external 0.18 bundle (exploratory exception)

Recorded 2026-10-08 ~17:10 UTC.

**Owner approval (chat, 2026-10-08):** asked whether to spend a daily upload on the 0.18 bundle
or our version of it if it holds up, and whether building on someone else's Apache-2.0 bundle
with credit is OK, the owner replied: "1) approved, 2) im ok with that, if it helps me win".

## Exact archive

- `eval/packages/ext-budgetfit-v5/submission.zip`
- SHA-256 `99155bc8cb5ba45d2c6d30ca8c91508fa737fa65ffb7bcf11e4b3a25e05985c8` (3,031 bytes)
- Members (byte-identical to the FILES dict of the scored notebook version):
  - `agent.yaml` `680799291cc7d156d06fb7bfb5577f683ccc0d555b00e8ddb662d577f9bfa5e4`
  - `configs/sampling.yaml` `571a934e89911734927533f1d36cbcc7b8d493592febe63b217e911cf7ed4926`
  - `eval_config.yaml` `916cf6cb34a6cc3de39837fa72cac681599b9ac2a3ee0b893adadfd36474c531`
  - `prompts/system.md` `475cc9b7fcc0dc295532f5cb5e1928f26a491f501837ad08b1c79bdbe1a3eaa4`
- Source: Wilmer E. Henao, "Gemma 4 Agent: Budget-Fit Single Agent",
  [Version 5, Public 0.18](https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent?scriptVersionId=355310852),
  Apache 2.0. Not our work; credit the author in any writeup.

## Gates skipped (PROMOTION_POLICY.md)

No exact paired repeat or disjoint validation of the kind the policy requires for a normal
upload, and no `promotion_gate.py` run. Evidence at decision time: local time-scaled dev24
7/24 vs B00 4/24 (4 wins, 1 loss); Kaggle bench run 4 4/8 vs 2/8 (2 wins, 0 losses);
author's public score 0.18 vs B00's 0.12. Kaggle run 5 (8 disjoint tasks) and local repeats
of both arms are the go/no-go check: upload only if they do not show the bundle worse than B00.

## Cost

One of one daily submissions. The hosted run takes hours. Many teams report
"Kaggle Error: A system error" results on 2026-10-07/08; an error would spend the slot
without a score.

## Learning question

Does our account reproduce the bundle's ~0.18 on the current hosted scorer? That sets the
hosted baseline our derivatives must beat (B00's 0.12 predates the 2026-09-30 runtime), and
tells us whether the recent system errors hit a known-good bundle too.

## Not implied

No final-submission selection, no promotion of B00's replacement as "ours", no automatic
retry on error. B00 stays archived unchanged.
