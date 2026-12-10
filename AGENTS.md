# Gemma competition workspace operating rules

**Start with `STATUS.md`.** It names the current lane and next action.

**Dev-loop amendment (owner, 2026-10-07):** Test runs on published training
tasks follow `DEV_LOOP.md` and need no rubric score, attestation or per-run
approval. The rules below still govern uploads, final selection, promotion and
the reserved validation tasks. Where they conflict with `DEV_LOOP.md` about
testing, `DEV_LOOP.md` wins.

Read `PROMOTION_POLICY.md` before recommending, testing, packaging, uploading, or
promoting a candidate. Its machine-readable defaults are in
`experiments/process-v1/policy.json`. `CONFIDENCE_RUBRIC.md` remains frozen and
necessary, but a rubric score is not validation or upload authorization.

- B00 is the retained control. Keep its six tools, model, sampling, limits,
  evaluator, and archived submission unchanged unless a new task explicitly
  authorizes a separately versioned comparison.
- Keep distinct tasks, repeated runs, repositories, and wins/losses separate.
  A repeated win on one exposed task is not evidence of broad improvement.
- No promotion or normal upload recommendation without the exact candidate's
  complete paired screen, exact repeat, and disjoint validation. Run the offline
  `official/probes/promotion_gate.py` on the evidence, then use
  `official/probes/submit_qualified_candidate.py` for a separately authorized
  upload. A passing gate is not permission to invoke it.
- Old single-use upload scripts and frozen `bench_*` campaigns are historical
  reproductions, not current launch paths. Do not reuse them to evade admission.
- `BENCHMARK_TIERS.md` and the pre-audit status report are historical. In
  particular, their old quick panel contains a subsequently quarantined task.
  The current exclusions always override an old schedule. Never reopen
  `fastapi_14482` material, raw reference/test patches, hidden tests, or holdout
  content. Consult metadata-only consumption/exclusion records first.
- No automatic retries, candidate edits after seeing validation outcomes,
  hidden-answer inspection, final-submission selection, or threshold relaxation.
  Record negative and infrastructure outcomes separately; never discard them.
- A hosted public score can reject a candidate. It does not prove a mechanism,
  private-set lift, or automatic promotion. Exploratory exceptions require a
  separate explicit decision naming the exact archive, missing gates, cost and
  learning question; calling a run exploratory is not an implicit bypass.
- Do not run inference, start model services or Docker tasks, consume fresh
  tasks, or upload merely to check process code. Use synthetic CPU-only tests.
- Preserve historical reports/receipts/ledgers and unrelated work. Create new
  dated evidence rather than rewriting earlier conclusions. Do not change the
  separate coding-manager project or its running jobs from this workspace.

Communicate plainly, with Sir Thaddeus's restrained wit. No amount of polish
turns a small denominator into a large one.
