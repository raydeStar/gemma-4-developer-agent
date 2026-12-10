# Targeted correction-opportunity review

**Research answer: the failure account is sharper, but no candidate is qualified.** The review finds a dropped known-failing probe and temporary input corruption in Rich 4006's repeat. It also finds a real attempted final recheck blocked by the turn budget in Rich 3934. Those facts do not establish that an early budget checkpoint would produce a correct repair. The prior highest admission grade remains 13/25; no score was inflated, candidate edited or task run spent.

User authorization for this targeted research was “Awesome, let's go” after the no-go handoff. This is a new dated study of six consumed runs across four already-exposed tasks. Focus: Rich 4006 first/repeat and Rich 3934. Retrospective counterexamples: Rich 4077 first/repeat and FastAPI 14786. The 91 protected files, 69 runtime-audit artifacts, 35 downstream-study artifacts and prior manifest are rechecked unchanged. All selected task IDs are consumed and outside the 13 current exclusions. No new task was inspected.

## What changed in our understanding

**Rich 4006 first:** two agent-authored probes reported 60-second timeouts before the successful source edit at step 10. Both then completed at step 11, and step 12's local suite passed 56 tests. The returned source patch still failed the preserved verifier. A final-verification phase already happened; requiring that phase alone does not explain a repair. The trace's late edit marker (about 221 seconds) suggests pressure, but is not a certified agent-clock headroom measurement.

**Rich 4006 repeat:** the first timeout (step 7) was followed by a rewritten reproducer (step 8) that left the timing-out function defined but omitted it from the executed main call path. Step 9's successful exit therefore checked a different case. After the source edit at step 16, a temporary script revision at step 18 passed literal backslash escape text rather than the intended Unicode input. Step 19 printed success for those altered inputs. A later revision restored Unicode literals; the static export deliberately leaves ambiguous local-variable bindings unresolved instead of assigning the wrong value across functions.

The repeat also initially used surrogate code points in one printed diagnostic, later replacing them with ordinary Unicode characters. This is another reason a plausible-looking diagnostic label cannot establish that the intended input ran. Finally, step 24 creates a genuine-input probe whose argument hash matches a first-run baseline timeout case; step 25 reports a seven-second timeout after the repeat source edit. This is consistent with an unresolved member of the same nontermination family, but a finite timeout alone does not prove an infinite loop, isolate its cause, or certify interpreter/sandbox overhead.

**Rich 3934:** the agent-visible command at step 40 produced a runtime exception. The agent made a successful source edit at step 41 and issued the identical command at step 42, but the tool rejected it with BudgetExceeded. This is a concrete unfinished recheck, not a completed failing diagnostic on the final patch. The error is also not automatically a task bug: the recorded task goal is terse and does not establish which renderable inputs must be accepted. A legitimate rejection of unsupported input remains an alternative explanation.

The original three failure runs remain three runs on **two distinct Rich tasks**. Repeated Rich 4006 supplies reproducibility of some diagnostic weaknesses, not an independent repository or disjoint validation win.

## Completed rechecks versus final outcomes

| Run | Last successful source edit | Later completed Python/test invocations | Rejected or timed-out recheck | Recorded outcome |
|---|---|---|---|---|
| Rich 4006 first | 10 | 11, 12 | none after final edit | FAIL |
| Rich 4006 repeat | 16 | 17, 19, 21, 23 | 25: timeout | FAIL |
| Rich 3934 | 41 | none | 42: BudgetExceeded | FAIL |
| Rich 4077 first | 31 | 32, 34 | later edit attempt 42 is rejected; final successful edit remains 31 | PASS |
| Rich 4077 repeat | 40 | 41 | none | PASS |
| FastAPI 14786 | 9 | 10, 17 | none | PASS |

“Completed” means an exit code is observed. It does not mean the program asserted the required behavior, passed, or checked the same predicate. All three Rich 4077/FastAPI 12942 saturation counterexamples from the broader audit remain valid; this narrower review does not erase them. No reviewed run calls get_status, so actual agent-visible remaining time was not captured through that tool.

The Rich 4006 scratch scripts inspected here contain no assertions. Some catch exceptions without re-raising or forcing a nonzero exit. Their printed success/output can demonstrate completion or expose a value, but is not a semantic correctness oracle. By contrast, FastAPI 14786 supplies a visible formal suite pass followed by task PASS. Rich 4006 first supplies the equally important opposite: visible formal suite PASS followed by task FAIL. These are retrospective controls, not a controlled intervention.

## What the predicates can establish

The consumed curated task prompts were reviewed in a limited addendum after the tool-only AST export. The Rich 4006 goal supports **termination relevance** for a bounded reproduction, but provides no complete semantic acceptance contract. Rich 3934's recorded goal is underspecified; its visible exception cannot be promoted to a faithful task-failure predicate from the title alone. No external issue discussion, reference patch, hidden predicate or raw task dataset was opened to fill that gap. `goal-review.json` binds the existing prompt/statement hashes without copying their text.

No remaining budget is reconstructed from thinking-event elapsed markers. They may use a different start reference from the agent budget. The current v28 tool implementation computes command timeout from active agent-clock remaining time, with a small floor, rather than treating trace thinking elapsed_s as that clock. `research-decision.json` records wheel/member hashes and the reviewed source ranges. Current implementation is independent accounting context, not proof of a historical clock mapping or a checkpoint's task benefit. Root counters still do not prove complete physical/summary request accounting.

The strongest supported inference is that **predicate coverage and fidelity drift can make apparently successful diagnostics misleading**. The strongest procedural observation is that **a final correction can be left unrechecked by a turn limit**. What remains unproven is that a shippable instruction or structure reliably prevents either failure without sacrificing late baseline wins. There is no candidate-level controlled target-model evidence or complete fresh-validation attestation.

## Deliverables and verification

`review.json` stores only derived AST features, hashes, event references, observed statuses/errors and recheck lineage. It does not copy issue text, source/test snippets or patch bodies. Reachability is syntactic possibility, not an executed-code proof. Ambiguous argument wrapping, syntax errors, surrogate inputs, conflicting variable bindings and budget rejection remain explicit. `research-decision.json` contains five bounded findings with causal limits and source references; the old audit and 13/25 admission decision remain untouched.

**13 synthetic CPU checks pass** for assertion-versus-print distinction, swallowed exceptions, disabled/called functions, malformed Python/shell text, real Unicode versus literal escape text, surrogate code points, conflicting bindings, heredoc extraction, rejected rechecks and final-edit lineage. No historical program was executed. The final manifest binds this study and verifies all prior preservation boundaries.

The next evidence request is concrete in `EVIDENCE_REQUEST.md`: a safe acceptance-contract summary for these consumed failures; independent support for a useful correction/predicate checkpoint; and a metadata-only eligibility/opaque holdout attestation. More retrospective counting on this same cohort would not supply candidate-benefit evidence. The no-go remains in force for candidate execution, packaging, validation and upload. No inference, service start, Docker task, fresh task, evaluator, dependency change or unrelated-project edit occurred.
