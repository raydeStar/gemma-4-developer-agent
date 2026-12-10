# Kaggle research backlog

New reconnaissance belongs here. These leads are not active-plan additions. Previously reviewed candidates remain in the editable candidate CSV under their existing IDs.

## Append-only rules

- Append dated entries and retain stable KRB IDs. Preserve prior entries; add a dated correction or follow-up referencing the old ID instead of rewriting history.
- Each scout run begins with QUESTION and DECISION and has its own DISCONFIRMING EVIDENCE section. Record actual searches, including searches that found nothing against when applicable.
- Deduplicate against active candidates, rejected experiments and earlier backlog entries. A new name is not a new mechanism.
- When enough evidence justifies a bounded Tier 1 test, record READY-TO-TEST with CPU/runtime/GPU scope and any execution blockers. Stop researching that proposal until results exist. This label does not authorize execution or promotion.
- Weekly scouting appends only here. It cannot change the active plan or candidate CSV. No GPU runs, submissions or code adoption follow automatically.

## 2026-10-07 Initial historical seeds

QUESTION: Which broader historical methods or unresolved source gaps merit later scouting beyond the reviewed narrow candidates?

DECISION: Preserve the following as backlog-only leads. No active-plan promotion, adoption or new experiment follows from this seed entry.

These seeds preserve the 7 October historical reconnaissance and its limits. They are not newly executed reproductions or fresh inspections of inaccessible notebooks.

### KRB-001 Full Agentless pipeline

- Status: BACKLOG-ONLY; feasibility not established.
- Lead: hierarchical localization, repair sampling, normalization and executable selection as a complete pipeline.
- Sources: [Agentless v1.5.0 source](https://github.com/OpenAutoCoder/Agentless/tree/b150f28465a77a81a7f4776384957a4271f5bd69), [Agentless paper](https://arxiv.org/html/2407.01489v2).
- Pin: b150f28465a77a81a7f4776384957a4271f5bd69, October 2024.
- Overlap: KRC-001, KRC-003 and KRC-004 already cover narrow extracted mechanisms. This entry asks about broader feasibility; it is not a renamed narrow candidate.
- Next question: Is there a materially different, rules-compatible subset with a bounded fixed-Gemma budget?

#### Disconfirming evidence

Prior reconnaissance checked sampling, postprocessing and model assumptions. Forty historical repair candidates and GPT-4o results do not transfer directly to the current budget/model. The pinned postprocessor handles only the first file in grouped commands and uses eval for filename decoding. Permissive normalization cannot establish atomic matching. Full-pipeline transfer remains unsupported.

### KRB-002 PatchPilot refinement pipeline

- Status: BACKLOG-ONLY; no drop-in port proposed.
- Lead: staged batches, executable reranking, feedback-driven refinement and relocalization as a broader repair workflow.
- Sources: [Pinned PatchPilot source](https://github.com/ucsb-mlsec/PatchPilot/tree/84ec3d3fbc34269078f9f9b62b9d390947344944), [PatchPilot paper](https://arxiv.org/html/2502.02747v1).
- Pin: 84ec3d3fbc34269078f9f9b62b9d390947344944, 5 June 2025.
- Overlap: KRC-002 covers bounded recovery and KRC-004 covers one second location. Keep those distinct from a larger refinement pipeline.
- Next question: Does executable refinement supply new evidence at a defensible total compute cost after current transport/runtime questions are resolved?

#### Disconfirming evidence

Prior reconnaissance checked source ceilings and the robustness population. The stability experiment used 45 selected tasks previously solved by both systems. Claude/API benchmark costs do not price Gemma L4 time. Full integration is substantial and exact harness compatibility remains unknown.

### KRB-003 Bash-only action interface reference

- Status: BACKLOG-REFERENCE; overlaps existing action-route research.
- Lead: mini-SWE-agent's one-command shell interface as a comparison reference for permitted alternate routes.
- Source: [mini-SWE-agent v1.0.0](https://github.com/SWE-agent/mini-swe-agent/tree/a2b0efee5fd9c1d3bc9fdfc6fe88036a2235d74d).
- Pin: a2b0efee5fd9c1d3bc9fdfc6fe88036a2235d74d, 22 July 2025.
- Overlap: KRC-001/KRC-002. Do not count this as a new candidate because its interface name differs.
- Next question: Can any verified alternate route avoid the actual native capture/generation failure without unbounded malformed-output retries?

#### Disconfirming evidence

Prior source review found no separate bad-format circuit breaker in this release; corrective calls still consume budget. Closed-model benchmark results do not establish fixed-Gemma performance. A later call cap cannot be attributed to the exact v1.0.0 configuration. Simplicity alone does not establish prevention of the observed format-loss failure.

### KRB-004 Tree-sitter and traceback context

- Status: BACKLOG-ONLY; implementation verification pending.
- Lead: repository context assembled with tree-sitter or traceback localization, as described in the Konwinski fourth- and fifth-place writeups.
- Sources: [Fourth-place writeup](https://www.kaggle.com/competitions/konwinski-prize/writeups/4th-place-solution), [Fifth-place writeup](https://www.kaggle.com/competitions/konwinski-prize/writeups/5th-place-solution).
- Dates: 4 August 2025 and 3 August 2025; exact notebook implementations were not inspected.
- Overlap: KRC-003 context and KRC-004 localization diversity. Require a concrete mechanism difference before considering a new active candidate.
- Next question: Can a source-pinned context-only mechanism address a specific observed context/location failure without bundled sampling or skip policies?

#### Disconfirming evidence

Prior reconnaissance checked bundled-change and test assumptions. The fourth-place author said many changes lacked thorough ablation. The fifth-place simplified entry ran no tests or environment setup. Their skip-sensitive contest score differs from the current plain-pass objective. Writeups do not establish reproducible implementations or causal context gains.

### KRB-005 Winner implementation source gap

- Status: BACKLOG-SOURCE-GAP; no winner-specific mechanism verified.
- Lead: inspect and pin the actual Konwinski winner notebook before drawing additional implementation lessons.
- Sources: [Winner writeup](https://www.kaggle.com/competitions/konwinski-prize/writeups/eduardo-rocha-de-andrade-1st-place-solution-write-), [Public notebook](https://www.kaggle.com/code/arc144/custom-agentless-fork).
- Date: 28 July 2025 writeup; exact winner code and private inputs remain unread.
- Overlap: narrow Agentless-derived mechanisms are already reviewed in the CSV. Prize placement alone is not a new mechanism or readiness signal.
- Next question: Is the code accessible, reproducibly pinned and licensed, and does it reveal a materially distinct budget-compatible mechanism?

#### Disconfirming evidence

Prior reconnaissance checked public-page access and contest transfer. The notebook body/private inputs were inaccessible, so the public page does not prove a reproducible pinned implementation. The winner's model and penalized skip-sensitive score differ from current Gemma repair evaluation. Do not fill missing code with assumptions from upstream Agentless.

### Cross-entry decision

No active-plan change. These seeds do not establish a new READY-TO-TEST item. The next weekly pass should choose one specific source or feasibility question, seek contrary evidence, and append the decision. Preserve the reviewed CSV and rejected C02/grounded-repro history during deduplication.
