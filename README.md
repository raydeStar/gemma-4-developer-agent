# Gemma 4 Developer Agent: the full workspace, cleaned for publication

This is my working repository from Kaggle's *Google – The Gemma 4 Developer Agent* competition
(September to December 2026): the code, every packaged agent configuration, the experiment plans and
reports, the hosted-run records, the failure analyses and the paper-track writeup. It is published so
others can see the process, reuse what helps and tell me where I went wrong.

**How it ended:** 1,746th of 7,238 teams on the private leaderboard, at 0.15 (about 9 of 58 private
tasks). Best public score was 0.18. Thirteen hosted repeats of the final agent averaged 9.1 of 58, so
the private result is what the repeats predicted. The closing notes in
[`research/winning-solution-20261204/README.md`](research/winning-solution-20261204/README.md) cover the
final board and the first-place writeup.

## Where to start

| If you want | Read |
|---|---|
| The short version | [`research/winning-solution-20261204/README.md`](research/winning-solution-20261204/README.md) |
| The paper (what controlled ablations can and cannot detect) | [`research/paper-20261027/PAPER_DRAFT.md`](research/paper-20261027/PAPER_DRAFT.md), figures in `research/paper-20261027/figures/`, as posted in `research/paper-20261027/posted-20261112/` |
| The day-by-day log of every lane, upload and decision | [`STATUS.md`](STATUS.md) (newest entries first) |
| Experiment status and the failure taxonomy | [`EXPERIMENT_STATUS.md`](EXPERIMENT_STATUS.md), [`FAILURE_TAXONOMY.md`](FAILURE_TAXONOMY.md), `research/r11-v2-failure-taxonomy-20261018.md` |
| How I ran experiments | [`AGENTS.md`](AGENTS.md), [`PROMOTION_POLICY.md`](PROMOTION_POLICY.md), [`DEV_LOOP.md`](DEV_LOOP.md), [`CONFIDENCE_RUBRIC.md`](CONFIDENCE_RUBRIC.md) |
| Competition reconnaissance | [`COMPETITION_RECON.md`](COMPETITION_RECON.md) |
| Every packaged agent that was uploaded, with its receipts | `eval/packages/<name>/submission/` (unpacked from each `submission.zip`), plus `eval/packages/upload-queue-ledger.jsonl` |
| Hosted scores | Each package's `upload-receipt*.json`; `research/strategy-reset-20261027/hosted-metadata-*.json` (all submissions to 27 Oct); `STATUS.md` for every run after that |
| Strategy resets and outside reviews | `research/strategy-reset-*`, `research/r20-*`, `research/r21-reset-20261026/`, `research/ai-briefs-*` |
| LoRA and RFT work | `PLAN_LORA_RFT_2026-10-16.md`, `research/LORA_*`, `dev/lora/`, `eval/lora*/` (summaries and configs) |
| Tooling | `official/probes/` (my evaluation and upload scripts; the name is historical), `dev/`, `tools/` |

Run folders under `eval/` keep their configs (`agent.yaml`, `prompts/system.md`, `configs/sampling.yaml`,
skills), their `summary.json` / `result.json` records and their reports. Pass/fail, durations, tool-call
counts and token counts are intact.

## What was taken out, and why

The competition rules don't allow passing Kaggle's Competition Data to anyone who hasn't accepted them.
That data includes the task problem statements, reference patches and test patches, and the task
repositories themselves. Agent traces and logs carry all of these. So this copy was built file by file
from the private workspace, with a fresh git history, and the following were removed:

| Removed | Files | Why |
|---|---:|---|
| Raw run and console logs | 10,754 | Carry task text, repository code and tracebacks |
| Agent traces, tool outputs, raw model requests and responses | 7,133 | Carry problem statements and repository code |
| Gold/empty control output and junit reports | 5,460 | Test names and test code from the test patches |
| Patches | 1,681 | Diffs against task repositories |
| Package metadata copied from task repos and wheels | 1,277 | Third-party files, not my work |
| Task records, issue text and task-source excerpts | 732 | Competition Data |
| Kaggle's harness code (`swegemma`, `adk-submission`, `adk-eval-core`) | 139 | Provided in the competition bundle, including my patched copies |
| Machine housekeeping | 94 | Names unrelated private projects |
| Copies of other competitors' public notebooks | 34 | Replaced by [`research/external/LINKS.md`](research/external/LINKS.md) |
| LoRA training and judging sets built from trajectories | 10 | Built from traces |

In the files that stayed, 3,815 JSON and JSONL records had fields replaced with
`[removed: competition task data]`: patches, problem statements, test output, tool outputs and any
string that matched task text or contained a diff. Task IDs, outcomes and the numbers are untouched;
the host has said derived labels keyed by instance ID may be published. A cloud service-account
address and a personal email address were replaced with placeholders. Every path in the original
workspace and what happened to it is listed in [`CLEANING_MANIFEST.csv`](CLEANING_MANIFEST.csv).

Some reports still name a file path inside a task repository, or describe in prose what a fix
changed. No problem statement, patch or test file is reproduced.

Things referenced in the docs that were never in the repository: model weights, adapters, the
`experiments/ledger.jsonl` machine ledger, `runs/` and `trajectories/` (all were kept local only).

## Credit

Several agent bundles here are adapted from other competitors' public notebooks, published under
Apache 2.0. Each carries a `SOURCE.md` or `NOTICE.md` naming the author and what changed, and
[`research/external/LINKS.md`](research/external/LINKS.md) links the originals. Much of the code and
many of the reports were written with AI coding assistants under my direction; the reports say which
model wrote them where it mattered.

## License

My own code and writing in this repository are released under the [Apache License 2.0](LICENSE).
Bundles adapted from other competitors keep their original Apache 2.0 terms and the credit in their
`SOURCE.md` or `NOTICE.md`. No Kaggle competition data is included, and nothing here grants any
right to it.
