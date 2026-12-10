# Independent advisor brief — Gemma strategy reset, 24 October 2026

Please assess this evidence independently before reading another adviser's recommendation. We want one defensible next research direction, not a list of twenty optimizations. Research only: do not run experiments, train, upload, or change candidates. The owner is consulting Google, OpenAI and Anthropic separately.

## Objective

The live public leader is .24. Our development reference is Igor Zharov's imported Budget-Aware Coding Agent v2, historically scored .22 by its author. Target: match/beat .24, preferably improve the reference by .03 absolute to at least .25. Our latest reviewed private-account evidence, from 22 October, records a .15 hosted high and a .12 repeat of the same budget-fit archive. Do not attribute the external .22 to our account.

Three percentage points is not three tasks on a 54-task panel: 3/54 is 5.56 points. No small-panel result guarantees transfer to the hidden public or private score. Approximately half the test data determines the public leaderboard; its exact current denominator was not independently established this morning.

## Actual constraints

- Submission is a declarative ADK agent archive with prompts/configuration, optional subagents, sandboxed skills and optional LoRA. All agents must use one permitted Gemma base model. No stronger external model can be inserted as the deployed critic.
- Our current v2 is 31B W4A16-CT, temperature .2, top_p .95, thinking 4096, output cap 8192, 28 tools/eight minutes per task, timeout_seconds 240, max_turns 80. Nine tools are registered, including the graph tools.
- Official total is twelve hours including sandbox setup, excluding patch validation. Final deadline is 2 December 2026, 23:59 UTC. A slower solution must pay for its cost somewhere in the actual workload.
- Archived compiler/runtime work found no usable scorer callbacks or enforced per-agent tool budgets. Any proposed host intervention requires fresh proof that it is supported, not just parseable YAML.
- Real compaction can discard exact source/tool observations. A supported recovery skill has been implemented, but it was unused in the tested live synthetic pair.
- Local GGUF/MTP and API behavior are screening evidence, not proof of scorer parity. Preserve exact runtime, sampling, concurrency, evaluator and budget identity in comparisons.
- B00 remains the policy control. v2 is the practical development comparator. Published eligible training tests follow DEV_LOOP.md; uploads/promotion/reserved validation follow PROMOTION_POLICY.md. Current work is expressly research only.
- Do not inspect hidden tests, raw reference/test patches, quarantined tasks, reserved confirmation/sentinel content, or linked answer-location datasets. Existing exclusion/consumption metadata comes first. Repeatedly inspected full54 is development evidence.

## Evidence you must account for

| Direction | Observed result |
|---|---|
| Earlier-edit / no-prototyping prompt | 20 vs 25 solves over two full54 trials; 4 paired wins/9 losses. |
| Scout/fixer split | Scout consumes shared allowance; both screen copies lose six tasks to controls. |
| Locator skill | 12/54 vs 14/54, despite actual activation; 2 wins/4 losses. |
| Temperature 1.0 | Tied v2, about 7% slower. Smaller thinking/model screens lost. |
| v2 success-only RFT | 15 vs 20 over two full54 trials, 3 wins/8 losses; serving/timing penalties remain material. |
| Tidy | 9/54 vs 10/54; about 5.1% faster, but 3 wins/4 losses and unresolved flags. |
| Extra-call rationale | Seven bounded denied-mutation replays gave no new passing repair. |
| Compaction source recovery | Scripted benefit; supported live synthetic pair was a tie, same final patch, no skill activation. |
| Independent review | Eight-pair follow-up caught 3/8 vs 2/8, two invalid independent finals; failed its frozen gate. Good controls: zero observed false alarms out of eight, not a calibrated low error rate. |
| Issue-word public-test selector | 48 invocations across eight pairs/seven repos. No added separation versus existing heuristic; both flag the same one patch. Common environment failures remain. |
| Existing verify-fix | Already compares original/edited checks and nearby tests. Archived usage demonstrates one concrete source-repair response, but labels can be misleading and bundles differ. Generic advice to verify or inspect failures is not new. |

Older failure audits show substantial no-edit/cap exhaustion and plausible-but-wrong patches. These are different cohorts and definitions. Early editing correlates with success; forced early edits did not improve it. The old ±2–3 baseline spread mixes runtimes; do not use it as a clean variance estimate or a significance threshold. A file-location proxy cannot prove a capability ceiling.

An existing unexecuted design isolates printed diagnostic versus real assertion feedback on two certified exposed good/bad patch pairs: eight short continuations, at most sixteen generations. It measures response to supplied evidence only. It is not a runnable candidate, autonomous check discovery, or full-task evidence. You may reject this proposed diagnostic if a different test has greater decision value.

## Requested response

Please provide:

1. **One recommended mechanism and one fallback**, with the precise failure stage they address.
2. The strongest local evidence against your recommendation, and why it is still worth considering.
3. Exactly what is new relative to the failed versions above; what stays fixed; and how it fits the supported submission surface.
4. The cheapest experiment whose possible outcomes would change the next decision. Specify control, unit of analysis, good-state protection, outputs, resource ceiling and stop rule.
5. Separate evidence availability, validity, model action, and final repair success. State which your test measures and which it cannot measure.
6. Whether the affected task fraction could plausibly support .03 net gain after regressions and runtime cost. Use explicit assumptions, not invented probability estimates.
7. At most three primary sources, with exact relevant sections and limitations. Different models, verifier access and budgets must be disclosed.
8. What evidence would make you abandon the recommendation. Distinguish confidence in the next experiment from confidence in reaching .25.

Do not recycle a rejected idea under a new name, presume that a successful helper is naturally used, equate falling training loss with autonomous repair, or present agreement among models as experimental confirmation. A proposal to stop is acceptable when it identifies the missing evidence.

The full workspace evidence register is `research/strategy-reset-20261024/SOURCES.md`; exact local file hashes are in `source-manifest.json`. For independence, write your first recommendation before reading `ASSESSMENT_AND_SPRINTS.md` or the other advisers' replies.
