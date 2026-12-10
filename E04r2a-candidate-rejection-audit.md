# E04r2a: archived candidate rejection classification

Status: frozen before execution. Lane: offline result classification only.

E04 revision 2 candidate trial 2 completed with clean transport, qualified
compaction and owned cleanup, but failed its agent-quality gates. The live
runner used the umbrella label `infrastructure-or-contract-failure` because its
final condition grouped argument-quality errors with transport errors. This
audit does not edit the historical receipts or rerun inference. It determines
whether the preserved evidence supports the more precise predeclared outcome
`candidate-quality-rejected`.

Frozen inputs:

- Parent receipt
  `runs/e04r2-required-args-20260926T132951604837Z/receipt.json`, SHA256
  `3df8f577a1a6bc4af830c5a4bf999f0cf8b40517498ced98360611b09926f3e4`.
- Candidate arm receipt
  `runs/gguf-bench-e04r2-tool-discipline-fastapi_14482-r2-20260926t132951604837z/receipt.json`,
  SHA256
  `a2779108ec76d6cf63ce5eec96085cb96f1935c96e5a567c58d8d1c860caae6f`.
- Candidate patch SHA256
  `17dde31197ff80e6083068baed419bd53dacfba22c7fb719964eb4eee91feca8`.
- Candidate agent SHA256
  `4344c047a5ba4f111057dc3d485e9fa823834fda993607805cc7c5e50f5a8954`.

Classify as `candidate-quality-rejected` only if every infrastructure boundary
is healthy: zero contract and HTTP errors, zero fatal/blocked-after-fatal state,
official evaluator exit zero with one terminal task result, raw compaction
qualified, prompt maximum within 32,768, and complete owned cleanup with both
base images preserved. In addition, the candidate failure must be affirmative:
four captured path-pollution argument errors at sequences 30, 34, 41 and 43;
an unresolved verifier result with turn-budget exhaustion and test exit one;
three contaminated patch paths; failed strict/argument gates; no admitted
repeat; and unchanged frozen sources.

Any mismatch is `inconclusive`. This audit performs no inference and makes no
claim about hosted scoring, official-checkpoint behavior, or other tasks.

