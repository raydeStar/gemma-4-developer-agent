# Confidence pass 01: localization architecture screen

Recorded 2026-09-26. This pass uses the frozen rubric in
`CONFIDENCE_RUBRIC.md`; its SHA256 before candidate grading was
`7a9219d616884509440f47a70a0613fcff3de9b9a9f3ef1cb7c8bc425d2ce5ee`.

## Verdict

**STOP — no untested candidate remains hot-run eligible.**

The strongest remaining idea was to expose the official code-graph tools, with
or without the official analyzer `AgentTool`. Both variants are declaratively
shippable, but the CPU-only resource probe falsified the assumed entry path:
the bundled similarity lookup cannot embed arbitrary issue text. It only
returns results for a string already resolvable to a graph node.

No model server, task container, GPU inference, Kaggle operation, security
workflow, download, submission, or holdout evaluation was run in this pass.

## Frozen evidence

- Task: consumed public development task `fastapi_14482`.
- Repository/commit: `fastapi/fastapi` at
  `71a17b5932e38bcf798fcd05c5bb384e6d4db5bf`.
- Graph: 3,931 nodes and 2,662 edges.
- Graph SHA256:
  `44433b12f6fe0d99292fec00e22c7bc4f2b64050b53fe256e734b6d0229171af`.
- Embeddings SHA256:
  `65306f317b48335e6d38bd11664a22077be18839068f7d2fad1439ee33e2fb92`.
- Exact issue-derived queries `arbitrary_types_allowed` and
  `arbitrary types allowed Pydantic model schema` resolved to no graph node and
  returned zero similar-code results.
- Closely related library terms `ConfigDict` and `TypeAdapter` also resolved to
  no graph node and returned zero results.
- `ModelField` resolved to `fastapi._compat.v2.ModelField`, produced 16 useful
  structural neighbors, and included `fastapi._compat.v2.get_model_fields`.
  This query is not available from the issue text; ordinary repository
  diagnosis must discover it first.
- The ten nearest embedding results for `ModelField` were mostly unrelated and
  tightly clustered from 0.9949 to 0.9971. Structural neighbors are useful
  after localization; similarity search is not a demonstrated localization
  mechanism here.
- Source inspection explains the zero results: `embedding_utils.embed()` only
  retrieves a precomputed vector by exact/suffix node key and returns `None`
  for unseen text. It does not compute an embedding for a free-form query.

The task record inspected during resource lookup also contains reference patch
data. Those contents are quarantined: they were not used in candidate design,
prompts, acceptance criteria, or a model run. To keep the evidence boundary
plain, this task is no longer eligible for additional behavioral candidate
qualification in this campaign.

## Rubric grades

Each dimension is scored 0–5. Hot-run eligibility requires at least 18/25 and
no dimension below 3.

| Candidate | Direct evidence | Corroboration | Shippability | Risk/value | Generalization | Total | Decision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| E07 root graph tools plus symbol-aware instruction | 2 | 3 | 5 | 2 | 3 | **15/25** | Static-only; no hot run |
| E07 analyzer `AgentTool` topology | 1 | 3 | 5 | 2 | 3 | **14/25** | Static-only; no hot run |
| Another declarative path-warning prompt | 1 | 1 | 5 | 1 | 1 | **9/25** | Already contradicted by E04 |
| Custom callback/path sanitizer | 3 | 2 | 0 | 2 | 1 | **8/25** | Hard-disqualified as nonshippable |

The root graph variant loses direct-evidence and risk/value points because the
issue-derived entry queries return nothing and the similarity ranking is noisy.
The analyzer variant scores lower because its tool set has no `run_command` to
discover an exact symbol before invoking the graph tools; nested budget and
compaction behavior also remain unqualified locally.

## Precise unresolved problem

The retained B00 can solve this task, but its successful trajectory is long and
can leave scratch files. Removing `write_file` produced a clean but wrong fix.
The official graph resources cannot presently map free-form issue language to a
starting symbol, so they do not yet provide a trustworthy replacement for the
diagnostic exploration that E06 removed.

## Research brief for the next job

Find one shippable, single-mechanism localization improvement that clears the
frozen 18/25 threshold without using reference patches or evaluator internals.
The highest-value questions are:

1. Can the official graph/search contract accept free-form issue text at all,
   or must the prompt explicitly perform repository search first and pass an
   exact discovered symbol?
2. Across at least five unconsumed non-holdout development tasks, what fraction
   of issue-derived queries resolve, and how often do the top structural
   neighbors contain the eventual edited source file?
3. Does the official analyzer `AgentTool` preserve the parent tool/turn budget,
   compaction, and clean termination in the local Python evaluator?
4. Is there a declarative way to preserve legitimate diagnostic file creation
   while excluding scratch artifacts from the submitted patch, without a
   competitor-only harness callback?

A new candidate should name its frozen disjoint tasks before inspecting their
reference patches, remain YAML/package shippable, and present static evidence
strong enough to score at least 18/25 before any GPU run.

## Safe boundary

Ports 8001 and 8002 were free after the probe. No owned server or evaluator
process was started. The unrelated `marketing-business-hire` container remained
running and untouched.
