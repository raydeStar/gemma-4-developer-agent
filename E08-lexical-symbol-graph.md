# E08 revision 1: lexical bootstrap to symbol graph handoff

Status: frozen before reference-patch inspection and before behavioral
inference. Lane: harness capability through a shippable declarative root-agent
localization policy.

## Falsifiable hypothesis

Ordinary repository text search can cheaply identify a concrete code symbol
from public issue language, after which the official structural graph adds
relevant files or symbols often enough to justify its schema and tool-call cost.

The candidate is eligible for one B00-paired hot run only if a six-task,
CPU-only localization screen—frozen before gold edit locations are exposed—
raises it to at least 18/25 on the unchanged confidence rubric with no dimension
below 3.

## One mechanism

E08 adds one generalized **lexical-to-structural handoff** to B00:

1. retain all six B00 tools and behavior;
2. add the three official graph tools;
3. instruct the root agent to search repository text first, inspect hits, and
   invoke graph tools only with a concrete function, class, or method;
4. fall back to lexical search immediately when graph resolution is empty or
   irrelevant.

No sub-agent, embedding implementation, callback, path sanitizer, scratch-file
cleanup, sampling change, budget change, model change, or evaluator change is
part of E08.

## Frozen cohort

`experiments/e08-localization/selection.json` selects six unused tasks from the
existing `screen` split: exactly two each from FastAPI, Requests, and Rich. The
rule is deterministic: exclude every task identity referenced by current runs,
experiments, or probes; require exact-commit snapshot/graph/embedding resources;
then take the two lowest SHA-256(instance_id) keys per repository.

Selected tasks:

- `fastapi_11355`
- `fastapi_14512`
- `requests_7505`
- `requests_7427`
- `rich_3535`
- `rich_3278`

The HTTPX singleton, confirmation split, dev-v2 tasks, and all previously
referenced tasks remain excluded. No reference patch or test patch for the six
selected tasks was inspected before this freeze.

## Frozen CPU screen

The generic screen may use only each public problem statement and repository
snapshot during prediction:

1. derive exact/code-like terms and meaningful lexical tokens from the issue;
2. rank source files by deterministic exact-token and phrase matches;
3. inspect the top lexical files and choose a concrete class/function/method;
4. resolve that symbol in the exact-commit graph and collect structural
   neighbors plus their source files;
5. freeze every prediction, query, rank, failure, and cost before gold scoring;
6. only then parse reference patch headers/hunks to score file Recall@K, symbol
   Recall@K when a changed symbol is mechanically recoverable, bootstrap rate,
   graph expansion usefulness, and extra cost.

Gold exposure retires all six tasks from future behavioral qualification.

## Primary metric and admission

Primary metric: graph-added gold-file recall beyond the lexical top five.

Report additionally:

- issue-to-graph direct resolution rate;
- lexical-search-to-symbol bootstrap rate;
- symbol-to-graph resolution rate;
- lexical gold-file Recall@1/3/5;
- combined lexical-plus-graph gold-file Recall@1/3/5/10;
- graph-only incremental task wins and regressions;
- source files scanned, lexical candidates inspected, graph calls, returned
  neighbors, and wall-clock time.

Static admission requires all of:

1. every resource and frozen artifact hash matches;
2. predictions are durably written and hashed before gold is read;
3. at least 5/6 tasks obtain a concrete symbol from lexical search;
4. at least 4/6 tasks resolve that symbol in the graph;
5. graph expansion adds a gold source file not present in lexical top five on
   at least two tasks;
6. combined Recall@5 is not lower than lexical Recall@5;
7. the unchanged rubric re-grade is at least 18/25 with every dimension at
   least 3.

If any gate fails, reject E08 without inference. If all pass, freeze a separate
B00-versus-E08 hot-run plan before any server launch. The CPU screen itself does
not authorize inference.

## Controls and boundaries

- Baseline agent SHA256:
  `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`.
- Baseline evaluation SHA256:
  `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`.
- Confidence rubric SHA256:
  `7a9219d616884509440f47a70a0613fcff3de9b9a9f3ef1cb7c8bc425d2ce5ee`.
- Task source SHA256:
  `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6`.
- Repository commit is `null` because the local repository remains an unborn
  `master`; artifact SHA-256 identities are authoritative.
- Holdout remains unconsumed and unopened.
- No model server, GPU inference, task verifier, Kaggle operation, upload,
  security workflow, network research, or unrelated-process mutation is
  allowed during this screen.

## Rollback

Rejection leaves B00 unchanged. E08 candidate YAML, frozen inputs,
predictions, scoring receipt, and report remain as archived evidence; no E08
package is built or uploaded.
