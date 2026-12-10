# Held-out Colab bench preparation — 2026-10-11

Task 1 is complete. `dataset/` is a prepared **private**, unpublished Kaggle dataset for `raydestar/gemma-heldout`: 54 frozen v1 tasks (SQLFluff 18, pvlib 18, pydicom 15, Marshmallow 3), snapshots, validated environment locks/shim, manifest, and bench code. No upload, model call, GPU use, or submission occurred. `package-receipt.json` binds the archive and original inputs; `runtime-code-receipt.json` binds the final packaged bench code. The archived v1 release was not modified.

## Use after owner publication

The owner or Claude publishes this prepared folder privately. Put `heldout_bench_config.json` in the usual bench-files dataset as `bench_config.json`; it sets `task_source: heldout`. The generated notebook is `dev/colab/gemma_heldout_bench.ipynb` (and `.ipy`). The generator accepts an optional config path, run label, and output path; the notebook's `BENCH_DATASET` and `HELDOUT_DATASET` variables select the two datasets. Fetching the held-out dataset and launching the notebook remain separate future actions.

`bench_heldout.py` builds repository environments atop `/content/py312`, preserving the pinned v1 repository dependencies and the exact workspace shim. The core swegemma wheel comes from that Colab base, not a Windows-specific lock URL. SQLFluff gets the same per-task metadata environments generated from each base snapshot. Each interpreter group runs the ordinary bench evaluation; one parent vLLM server is shared. Group results merge into `summary.json`, including failures and missing results. The competition default and its evaluation/server configuration are unchanged.

## CPU evidence

`cpu_config.json` exercised three tasks from each repository in WSL's `/content` Colab layout through the actual bench entry point. The unmodified swegemma subprocess verifier ran under `unshare -Urn`: all 12 gold patches passed, and all 12 empty patches failed with test assertions, with no test collection errors. The maximum grading duration was 6.42 seconds. There were zero model calls. Full group logs, JUnit output, and merged summaries are in `heldout-dryrun/`; `heldout-dryrun-verification.json` records the checks and summary hash. `paired_readout.py --a empty --b gold` successfully read all 12 pairs; these are grader controls, not agent wins.

The default competition-source branch passed a synthetic gold/empty smoke (2 verdicts) in `competition-smoke/`, with its own verification receipt. No actual competition reference/test patches were read for that smoke. Five CPU unit tests verify default routing, SQLFluff grouping, early model-free dispatch, and AST equality of the pre-existing evaluation functions and model-server configuration. The package archive, all 54 snapshot entries, private metadata, and final source hashes were checked.

This proves dependency routing, patch grading, and summary interoperability. It does not claim that an inference run has executed on vLLM or that model performance matches hosted scoring. That evidence awaits the separately launched Colab run. The butler has laid the table, not tasted the future results.
