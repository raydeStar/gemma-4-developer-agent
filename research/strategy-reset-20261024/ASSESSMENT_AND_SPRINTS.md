# Strategy reset: earn a narrow improvement before another broad run

24 October 2026 — Codex assessment. Research and documentation only.

## Recommendation

Make the next research objective **a repeatable source repair caused by valid public-behavior evidence, obtained and acted on inside v2's existing budget**. Keep imported Budget-Aware v2 as the practical development comparator and B00 as the unchanged policy control.

First close the small, already-designed R19 action diagnostic. If it earns further work, investigate autonomous evidence quality; only then integrate one bounded behavior into the solver. Do not begin with another full54 sweep, adapter, reviewer, retrieval system, or combined prompt rewrite.

This is the best next *question*, not a claim that we have a .25 candidate. The strongest objection is reach: many failures have no useful patch or arrive too late for correction. A recovery mechanism can work perfectly on selected examples and still affect too few real tasks. Opportunity coverage and honest negative controls are therefore first-class gates.

The week's failures narrow the tested implementations, not the model's theoretical ceiling. They also do not justify shrinking final evaluation to a handful of favorable cases. Narrow the mechanism; retain diverse evaluation.

## 1. Targets and evidence boundaries

| Item | Status on 24 October |
|---|---|
| Public leader | Live rendered leaderboard: four teams at .24. [Source](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard). |
| Development reference | Imported Budget-Aware v2, historically tied to the author's .22 notebook; the author still displays .22 on the live team leaderboard. This is not our account's score. |
| Our hosted record | The 22 October authenticated readout records a .15 high and an exact budget-fit archive repeat at .12. This session did not refresh private account submissions. |
| Owner's target | Match/beat .24; preferably improve the .22 reference by .03 absolute, reaching at least .25. That is three percentage points, about 13.6% relative improvement. |
| Development arithmetic | Three additional solves on 54 tasks equals 5.56 percentage points, not three. On 54 tasks, two net solves equals 3.70 points. Neither translates directly into leaderboard gain. |
| Hidden denominator | Earlier notes report 58 public tasks; the live page confirms approximately half the test data, not that exact count. If 58 is correct, two net repairs are 3.45 points. Treat this as conditional arithmetic, not verified scorer granularity. |
| Time and deadline | Official overview: twelve hours including sandbox setup, excluding validation; final deadline 2 December 2026 at 23:59 UTC. [Source](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview). |

Current local v2 configuration was read directly: 31B W4A16-CT; 28 tool calls; eight-minute task cap; timeout_seconds 240; max_turns 80; temperature .2; top_p .95; output cap 8192; thinking budget 4096. It registers nine tools, including three graph tools. Those are candidate settings, not all mandatory competition limits. Do not silently substitute the six-tool B00 or R19 diagnostic surface for the exact v2 bundle.

Local GGUF/MTP and API screening are useful but do not establish W4A16 scorer behavior. The old 11.9-hour workload report is not a current verified timing guarantee. Compute balances from 22 October are stale; refresh them before any later execution. No new spending is authorized by this document.

## 2. What the last week actually rules out

| Tested direction | Evidence | Decision |
|---|---|---|
| Force earlier edits / anti-prototyping prompt | v2-act: 20 solves versus v2's 25 over two full54 trials; 4 wins, 9 losses. | Park this formulation. Earlier editing correlating with success did not make forced early editing beneficial. |
| Scout then fixer | Small paired screen: both two-phase arms lost six tasks to their controls; scout consumed shared calls. | Park. More roles do not create enforceable per-agent budgets. |
| Locator skill | 12/54 versus 14/54, 2 wins/4 losses; activation observed. | Park. A used helper still needs net task benefit. |
| Temperature / shorter thinking / smaller model | Reviewed screens show ties or losses; temperature 1.0 tied but ran about 7% slower. | No new parameter sweep without a specific new explanation. |
| Success-only v2 RFT | Adapter 15 versus base 20 across two full54 trials; 3 wins/8 losses; heavier-than-planned timing and more adapter timeouts. | Park this adapter/recipe. Lower loss and fewer calls did not pay the serving cost. Not proof that all training fails. |
| Tidy / denied-call cleanup | Tidy 9/54 versus 10/54, 3 wins/4 losses, about 5.1% faster; an exposure flag and two unresolved evaluation flags remain. Seven bounded denied-edit replays yielded no new passing repair. | Park; preserve all flags. Efficiency alone did not establish a better agent. |
| Source recovery after compaction | Real source-loss mechanism and scripted CPU benefit; live supported-skill pair solved both arms and never invoked the skill. | Park deployed version. One synthetic tie cannot establish activation or solve gain. |
| Independent patch review | Eight-pair follow-up: 3/8 catches versus 2/8; zero observed false alarms in eight good controls; two invalid independent finals. | Failed its gate. Do not pool it with the earlier pilot to manufacture a pass. |
| Lexical public-test selection | 48 CPU invocations, eight pairs/seven repos; both selectors flag the same one patch, alternative adds zero separation. | Park lexical selector. Passing tests often miss the requested behavior. |
| Existing verify-fix | 32 archived traces; older v5l used it in 14/16, v2 in 0/16. One task demonstrates concrete source correction after regression evidence. | Useful precedent, not controlled efficacy evidence. Labels alone do not certify checks. |

Sources: [local evidence register](SOURCES.md). These rows mix development screens, fixed-patch diagnostics and CPU audits intentionally, with their different outcomes labeled. They must not be totaled into one success rate. Full54 is repeatedly exposed development evidence, regardless of old folder names.

Two especially misleading claims are retired: pooled scores from different runtimes are not a clean estimate of stochastic variance; a file-match proxy on previously solved tasks cannot prove a capability ceiling on never-solved tasks. Nor does the leaderboard establish that leaders merely got lucky.

## 3. What the research adds

The useful convergence is **feedback quality, rather than additional feedback volume**. ExecCritic reports that weak generated tests can hurt repair while stronger tests help. SCoRe cautions that offline correction training does not automatically teach recovery. These findings support diagnosing the bottleneck before committing to training. [ExecCritic](https://arxiv.org/html/2609.09133v1), [SCoRe](https://arxiv.org/abs/2409.12917).

Teaching Agents to Code Reliably strengthens the case for distinguishing incorrect from correct patches, but its two-tree verification is not new to this workspace. Our next contribution would have to be better contract coverage, valid failure signaling, or successful corrective action. Its broader search and training recipe is not directly portable. [Paper](https://arxiv.org/html/2610.03984v1).

Recovery RL, independent review and trajectory branching remain scientifically plausible, but their papers do not establish gains under our model, supported submission interface and budget. Detailed transfer limits and counterevidence are in [SOURCES.md](SOURCES.md). Current public LoRA reports also fail to supply a reproducible superior recipe; those are participant reports, not a universal verdict on fine-tuning.

**One falsifiable mechanism:** replace an existing weak verification action with a check tied to a distinct public requirement; retain its expected behavior while repairing source; obtain additional completed repairs without harming working controls or expanding the original workload budget.

This has four separable links: the opportunity exists early enough; valid evidence is obtained; Gemma recognizes and acts on it; the final task passes. Failure at any link blocks the end-to-end claim. A reviewer verdict, changed line, passing process, or persuasive explanation is not a repaired task.

## 4. Reach must justify the .03 ambition

Let q be the fraction of all tasks containing a targeted baseline failure while useful budget remains; a the fraction of those where the deployed mechanism activates and obtains valid evidence; r the fraction then rescued; and h the fraction of all tasks lost through regression or added cost. A planning decomposition is:

**net gain = q × a × r − h**.

Illustration only: q=.10, a=.75 and r=.40 produce .03 before any harm. If reachable failures are only .03 of tasks, even perfect conversion provides no margin for losses. None of these values is currently estimated for the hosted workload.

The archived 404-run census has 69 runs/48 distinct tasks with a named post-edit check by call 20; 43 of those runs were unresolved. It was collected under relaxed generation timing, uses event heuristics, and does not establish valid evidence or remaining hosted time. It is an intake index, not q. Measure opportunity on eligible, already exposed traces under the relevant runtime, counting all tasks and distinct repositories, before funding a larger repair lane.

## 5. Proposed sprints and stopping rules

These are sequential decision units, not booked jobs. Today remains research only. `DEV_LOOP.md` governs later eligible development tests; promotion policy remains unchanged. No automatic retries, fresh validation consumption, training, or uploads follow from a diagnostic pass.

### Sprint 0 — shared evidence and independent recommendations

**This morning; research only.** Deliver this assessment, the neutral advisor brief, source register, and evidence hashes. Have each adviser respond to the same facts before seeing the others' recommendations. Resolve contradictions in evidence and submission feasibility before choosing work. Preserve one recommendation per adviser, including the strongest objection and a decisive cheap test.

Next preparation should also reconcile exact candidate/runtime identity and metadata eligibility. Use existing audit indexes rather than opening raw task files. No new failure-taxonomy project is needed. Budget at most one hour for opportunity/coverage accounting; report missing fields instead of fabricating a clean denominator.

### Sprint 1 — can explicit failure evidence change source repair?

**Preferred next experiment, after research is resumed into execution:** finish R19's existing design unchanged. Two already exposed tasks, defective and working state for each, diagnostic versus assertion feedback: eight continuations, at most sixteen model generations. Both arms receive the same public check and observations; only the assertion/failure signal differs.

Preparation cap: 30 minutes for the twelve existing CPU admission replays and tool/state bindings. No dependency campaign or new checkpoint-resumption system. Later model allocation cap: ten minutes including startup, at most two model turns/four tool calls per continuation and 32,768 total completion tokens. Refresh GPU availability because Unreal shares the machine. Exact design: [R19 ACTION_TEST_DESIGN.json](../r19-20261023/ACTION_TEST_DESIGN.json).

Preserve R19's gate: asserted feedback repairs both defective states, preserves both working states, adds at least one repaired task over diagnostic feedback, and has no invalid/truncated or unbound outcomes. These are two tasks, not eight independent observations. A pass buys only a reason to plan the next diagnostic.

- Both arms repair: no evidence for an assertion-format improvement; do not advance that candidate.
- Neither repairs: park this two-turn formulation; do not conclude universal inability to recover.
- Working state harmed: reject the formulation.
- Setup cannot be certified within the cap: stop preparation; no infrastructure expansion.

This is a constructed fixed-state task, not native checkpoint restoration. It does not measure autonomous test discovery, natural triggering, whole-task solve lift, or hosted parity.

### Sprint 2 — can Gemma obtain a discriminating check without hints?

**Conditional design, not yet frozen or ready.** Only consider this after Sprint 1's decision and explicit review of opportunity coverage. A proposed maximum is eight eligible exposed tasks across at least four repositories; two matched check-generation arms, at most two generations per arm/task: 32 generations total. CPU evaluation uses base, archived working and archived defective states: 48 primary replays. Cap preparation at one hour and local model allocation at twenty minutes; inability to fit means stop and re-plan before outcomes, not silently drop cases.

The comparator follows ordinary v2 verification. The treatment selects a public behavioral requirement before seeing the proposed repair, then constructs a bounded check anchored to that requirement and the repository's actual API/input shape. Both receive the same public base context and equal call/token allowances. Neither sees counterpart patches, certification witnesses, historical outcomes, hidden tests, or repair hints. Freeze generated checks before evaluating the archived states; no regeneration after results.

This differs from the parked one-test R17 proposal by making requirement provenance and omitted-behavior coverage explicit. It differs from the failed lexical selector by testing behavior instead of matching words. It must still earn its cost. If the proposed distinction reduces to another generic instruction to be thorough, do not run it.

Tentative spending gate, to freeze beforehand: at least two additional valid bad/good separations across two repositories, no lost control separations, no rejection of working controls, and all scheduled cases interpretable. Count operational errors separately; an import failure is not detection. A working archive passing a focused witness is not universal semantic ground truth—check expectations against public requirements and record ambiguity.

Bug reproductions may legitimately fail on base and pass on a repair. Compatibility requirements may correctly pass on base and the working repair while failing on the defective repair. Never impose fail-on-base as a universal rule: that would discard the Flask regression evidence already identified.

If evidence generation fails, stop this deployment route. Do not use hidden answers or manually written target-specific checks to make it appear autonomous. Training remains a separate hypothesis requiring demonstrated repair capacity, affordable serving and a lawful data plan.

### Sprint 3 — natural use and full-task effect within unchanged limits

**Only for a survivor of the earlier decisions.** Implement one deployable change through the existing allowed tools/skill surface. No callback or host-only injection. Replace existing verification work; do not add a reviewer pipeline. Include evidence-generation and repair time in the original 28-call/eight-minute allowance.

Proposed first panel: twelve eligible development tasks across at least four repos, with four historical successes as regression controls and eight opportunities selected by a predeclared public-event rule. Exact roster is not selected here. Two arms means 24 complete episodes; the eight-minute allowance alone permits up to 192 agent-minutes before setup/grading. This is not a ten-minute experiment. Price and schedule it from the actual backend before launch; use free/local resources first when adequate.

Report real activation, valid check acquisition, successful repair, paired final wins/losses, distinct tasks/repos, all errors, tokens/calls and complete workload time. Proposed advance rule: at least two task wins across two repositories, no paired losses, no unresolved errors, and no increase in total matched agent wall time. Repeat the whole panel unchanged only after it passes; require the wins to recur. This is an operational research threshold, not statistical proof.

If the helper is unused, valid evidence arrives too late, or selected cases improve while ordinary controls regress, park it. No new prompt patch is slipped into the repeat.

### Sprint 4 — breadth, runtime confirmation and qualification

Move a repeated survivor to a broader eligible development cohort under the pinned competition stack and matched concurrency/sampling. Remove known exclusions/exposure flags from qualification claims; retain flagged history. A selected twelve-task screen cannot estimate overall .03 gain. Report net wins and losses on the broader denominator, repository coverage and uncertainty; do not infer power from the old mixed-runtime spread.

Measure whole-workload timing including setup. A faster tool or fewer calls does not prove the twelve-hour run fits. A local/API gain remains conditional until target-stack confirmation. Only then prepare the complete B00-paired screen/repeat and disjoint validation/confirmation required by `PROMOTION_POLICY.md`; development comparisons with v2 are additional evidence, not substitutes. Bind every result to exact archive/runtime hashes, run the offline gate, and seek separately authorized upload only when a concrete qualified archive exists. Leave final selection unchanged.

## 6. Research priorities if the main lead fails

1. **Reopen a lane only with new evidence:** an exact public artifact with verified score/provenance, a newly observed target-runtime defect, or an intervention demonstrably different from a failed version. Notebook titles containing .24 do not count; the archived external-bundle audit already found misleading titles.
2. **Training stays parked for now:** distinguish behavior failure from serving overhead; do not collect another large success-only dataset because loss curves look healthy.
3. **Branching/search stays parked:** it needs a demonstrated supported control path and an affordable budget. Strong results with many candidate repairs do not imply room for them here.
4. **Source retention stays a known research mechanism:** a deployed activation failure must be solved and measured before another broad context campaign. Do not assume an unsupported runtime fix can ship.

If no lane earns its next test, stop and preserve the reference. The purpose of a sprint is to retire uncertainty, not to keep the GPU occupied.

## 7. Consensus protocol

Send [ADVISOR_BRIEF.md](ADVISOR_BRIEF.md) first; it omits this recommendation to reduce anchoring. Ask each model for one primary mechanism, one fallback, strongest counterevidence, a supported submission path, the cheapest falsifying test, explicit stop criteria, and what would change its mind. Require sources and separate observed facts from forecasts. No additional agents or external model calls were dispatched here.

Record replies in separate provider-named files, then update [CONSENSUS.md](CONSENSUS.md). Three models agreeing on a paper is not three independent experiments. Prefer agreement on a falsifiable prediction and a decisive test over agreement on an architecture name. If advisers disagree, choose the cheapest test whose possible outcomes would resolve the disagreement; do not run three expensive campaigns in parallel.

Confidence: moderate that this is the best next diagnostic; low that the proposed deployment path will reach .25. No new candidate has earned high-confidence, qualification, or promotion status today.
