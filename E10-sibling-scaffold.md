# E10 revision 1: bounded same-file sibling-symbol scaffold

Status: frozen before reference-patch inspection and before behavioral
inference. Lane: root-agent localization policy using only B00 tools.

## Falsifiable hypothesis

After ordinary text search finds plausible files, a bounded list of definitions
inside those files exposes the relevant sibling function, method, or class more
often than selecting one salient symbol directly from lexical matches.

The candidate is eligible for one separately frozen B00-paired hot run only if
a six-task CPU screen, sealed before gold locations are exposed, clears every
gate below and earns at least 18/25 on the unchanged confidence rubric with no
dimension below 3.

## One mechanism

E10 changes only the B00 instruction. It tells the root agent to:

1. use ordinary exact-term repository search;
2. choose at most three plausible source files;
3. list class, async-function, and function declarations with line numbers in
   each chosen file using one bounded `run_command`;
4. compare anchors and nearby sibling symbols before reading exact ranges;
5. patch, run targeted tests, and submit as normal.

E10 adds no tool, child agent, graph, embedding, callback, scratch policy,
sampling change, model change, budget change, evaluator change, or custom
runtime code. The command is an existing `run_command` capability, so the
candidate remains directly packageable.

## Frozen cohort

`experiments/e10-localization/selection.json` selects six fresh tasks from the
existing screen split, exactly two each from FastAPI, Requests, and Rich. The
deterministic rule excludes all already referenced task identities, requires a
snapshot, and takes the two lowest SHA-256(instance_id) keys per repository.
Task type is not filtered; consequently the cohort includes release or CI work
where a Python symbol scaffold may correctly offer no advantage.

Selected tasks:

- `fastapi_14953`
- `fastapi_15661`
- `requests_6757`
- `requests_6644`
- `rich_4076`
- `rich_3905`

The HTTPX singleton, confirmation split, prior dev tasks, and all previously
referenced screen tasks stay excluded. Neither `patch` nor `test_patch` has
been read for these identities before this freeze.

## Frozen CPU screen

Prediction may use only public issue text and exact-commit snapshots:

1. rank Python source files by deterministic exact terms and phrases;
2. retain at most the top three files;
3. parse their complete definition skeletons without retaining function bodies;
4. mark at most two issue-linked anchors per file;
5. add at most three nearest same-file siblings per file;
6. rank a maximum twelve scaffold targets across the task;
7. freeze predictions, hashes, timing, and estimated command/read cost;
8. only then read the reference `patch` field to score gold files and symbols.

The control is the single highest-scoring symbol selected from the same lexical
ranking. The test patch is never read. Gold exposure retires all six tasks from
future behavioral qualification.

## Metrics and static admission

Report lexical gold-file Recall@1/3/5, single-symbol Recall@1, scaffold-symbol
Recall@4/8/12, the definition-skeleton upper bound in the top three files, task
wins/regressions, files scanned, skeleton commands, candidate targets, targeted
reads, and wall time.

Every gate must pass:

1. frozen artifact and snapshot hashes match;
2. predictions are durably written and hashed before gold is read;
3. lexical top three intersects a gold file on at least four of six tasks;
4. at least five of six tasks produce a non-empty bounded scaffold;
5. at least four tasks expose a mechanically recoverable gold symbol; otherwise
   the result is inconclusive and the candidate is rejected without inference;
6. scaffold Recall@12 hits a gold symbol on at least three eligible tasks;
7. scaffold wins over the single-symbol control on at least two eligible tasks;
8. scaffold has zero eligible-task regressions against the control;
9. the candidate compiles with exactly B00's tools, model, sampling, and limits;
10. the unchanged confidence score is at least 18/25 with every dimension at
    least 3.

Any failed gate rejects E10 without inference. Passing the CPU screen does not
itself authorize inference; it permits a separately frozen B00-versus-E10 hot
plan with paired tasks and an exact repeat after any apparent win.

## Controls and boundaries

- B00 agent SHA256:
  `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`.
- B00 evaluation SHA256:
  `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`.
- Confidence rubric SHA256:
  `7a9219d616884509440f47a70a0613fcff3de9b9a9f3ef1cb7c8bc425d2ce5ee`.
- Task source SHA256:
  `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6`.
- The local repository is an unborn `master`; artifact SHA-256 identities are
  authoritative.
- Holdout remains unopened and unconsumed.
- No server, GPU inference, verifier, Kaggle operation, upload, network
  research, security workflow, or unrelated-process mutation is allowed.

## Rollback

Rejection leaves B00 unchanged. Preserve the candidate, frozen inputs,
predictions, score, and report as negative evidence; build and upload nothing.
