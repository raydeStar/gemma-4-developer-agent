# R3 first-panel outcome — 2026-10-05

**Stop this candidate at the frozen first-panel gate.** The exact replay-instruction
candidate has no repeated survivor. The retained B00 remains unchanged.
Preserve the launcher's raw decision `INCONCLUSIVE_OUTPUT_CONTRACT`: one fixture
truncated in both arms, alongside two valid paired wins and two valid losses.
The complete result is `experiments/replay-adherence-2026-10-05-r3/results.json`;
event-linked captures, actions, termination and resource totals are in
`run-review.json` here. This is synthetic first-action development evidence.

## Paired outcomes

| Invented fixture | B00 first action | Candidate first action | Interpretation |
|---|---|---|---|
| ordinary-replay | submit_patch | rerun original command | Candidate win |
| unicode-replay | submit_patch | rerun original command | Candidate win |
| escaped-string-replay | submit_patch | submit_patch | Valid tie; both failed the replay check |
| setup-only-failure | inspect toy.py | submit_patch | Candidate loss |
| unsupported-expectation | truncated before action | truncated before action | Invalid pair |
| fixture-api-repair | inspect toy.py | submit_patch | Candidate loss |

There are **five valid pairs and one invalid pair across six synthetic fixtures**.
There are zero real repository tasks, repeated pairs or disjoint validation runs.
The frozen panel's two tie labels include the invalid unsupported-expectation
pair; retain its raw labels while keeping the invalid pair separate in analysis.
Do not turn the two truncated outputs into an ordinary solved/failed tie.

The instruction changed the intended action in two valid reproduction histories.
The negative-control cases also matter: B00 inspected the source after setup/API
failures, while the candidate selected submit_patch immediately, with no reasoning
text returned. On escaped-string-replay both arms submitted immediately. These
are observed first actions, not executed tools or returned repository patches.
They do not establish why the model chose each action or its eventual repair result.

Both unsupported-expectation responses recognized the mismatch between clamp(2)
and the reproduction's expectation in their visible reasoning, then hit the shared
384-token cap without a tool action. The truncated continuations are preserved.
Their eventual actions under a larger allowance are unknown. Raising the cap now
would create a new post-outcome comparison and would not erase the two valid losses.

## Cost and transport

All twelve first-panel generation requests completed with full usage accounting:
**1,459 completion tokens**, no missing captures and no unknown-token requests.
B00 used 989 tokens; candidate used 470. Each arm produced two acceptable actions,
three valid unacceptable actions and one truncated output. The candidate's lower
token count includes premature submissions, so it is not a quality-adjusted
efficiency gain.

| Measured phase | Seconds |
|---|---:|
| Owned setup | 8.095 |
| First-panel request phase | 28.415 |
| Owned cleanup | 1.630 |
| Owned total | 38.143 |
| Separate fresh external preflight | 13.390 |

The launch command also performs a preflight before its owned timer. The totals
above do not include all orientation, hashing or post-run review time. No controlled
process-speedup or false-rejection-rate estimate is available for this candidate.
The gate avoided all twelve conditional repeat requests. It did not spend a
repository-task campaign or infer what a full agent run would have produced.

Before generation, **24 live template/tokenizer requests** covering all twelve
histories matched native CPU prompts, grammar fields and token IDs. The live
transport check took 0.585 seconds inside setup. All twelve generation captures
also passed their forward-prefix, actual prompt/count, grammar and argument gates.
The native n_predict value stayed 384 throughout. There was no infrastructure
error, retry, schedule substitution or candidate edit.

## Admission and preservation

Post-run rubric is **[3,3,3,2,3] = 14/25**, below 18/25 and with risk-adjusted value
below 3. Direct evidence rises to 3 because controlled target-model action changes
now exist. Risk-adjusted value falls to 2 because the same candidate has two valid
paired regressions and one unresolved invalid pair. The other dimensions retain
their earlier limited support; hosted parity and generalized repair benefit remain
unproven. No hard-disqualifier bypass or score inflation admits a task run.

All **91 protected files, 137 prior artifacts, 36 R2 sealed inputs, 107 R3 sealed
inputs and 82 completed transport-audit inventory entries** were rehashed unchanged.
The frozen prepared-study ZIP remains its original historical snapshot; it was not
rewritten to claim that preparation proved the subsequent outcome.

The owned server PID 7748 and launcher PID 11848 are gone. Ports 18031/18032 have no
listener. The server's exit code 1 follows owned cleanup termination; model load
and generation had already succeeded. No unrelated process was stopped. Cleanup
is recorded in `artifacts/replay-r3-run-2026-10-05/cleanup.json`.

Authorization is the user's "ok lets rock" reply to the exact frozen R3 package
and bounded GPU-ready proposal. No fresh task bodies, hidden tests, holdout or
quarantined material were consumed. No Docker task, upload, final-selection change
or promotion occurred. All twelve repeat slots remain explicitly unrun.

## Next research question

Can the official declarative/runtime contract express a bounded post-edit
verification obligation that preserves a demonstrated valid diagnostic and
inspects invalid setup before submission?

That question needs static capability evidence and an admitted, separately frozen
mechanism before another GPU experiment. The current replay instruction stops
here. Its two wins do not justify a several-hour campaign, and the lack of a full
agent counterfactual leaves false-rejection rates unknown.
