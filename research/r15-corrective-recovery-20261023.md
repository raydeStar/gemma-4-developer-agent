# R15: Feedback quality, recovery, and corrective training

Research date: 23 October 2026 (America/Denver). Status: research and proposed design only.

**Recommendation: investigate whether better diagnosis rescues Gemma's own failed repair states before choosing a training method.** The literature supports this diagnostic. It does not establish that corrective LoRA training will outperform successful-trajectory training for our Gemma checkpoint, or that either will beat the imported v2 bundle under the scorer's time limit.

This session performed literature research and static inspection of existing documentation/code. It launched no model inference, teacher endpoint, training, Docker workload, GPU job, or upload. No fresh task files or protected evaluation content were opened for this study. No cohort has been selected. B00, candidate bundles, policy, and historical evidence are unchanged.

## 1. Changes to the original suggestion

The earlier proposal was too quick to nominate corrective training as the next main investment. Three separate abilities need evidence:

1. **Following feedback:** can Gemma turn an accurate, relevant diagnosis into a correct repair?
2. **Producing feedback:** can Gemma derive that diagnosis from the observations available during its own run?
3. **Learning recovery:** can training improve either ability on different tasks without damaging existing successes or runtime?

A positive answer to the first question does not answer the other two. An expert-assisted improvement is an opportunity signal, not a deployable candidate. Conversely, a negative assisted result is not a mathematical capability ceiling: the diagnosis might be wrong, incomplete, poorly expressed, or too late.

Successful-trajectory training remains a legitimate comparator. Any proposed corrective dataset must earn its place against it at matched training resources. We should also reuse the existing recovery work where its contracts fit; recovery infrastructure is not a new idea in this workspace.

## 2. Primary-source evidence

These are findings reported by the authors, not independent replications here. Different papers change models, tasks, feedback access, training budgets, and inference limits. Their numerical gains must not be added together or converted into a Kaggle score forecast.

### A. Direct evidence for testing feedback quality

**Olausson et al., Is Self-Repair a Silver Bullet for Code Generation? (2023), sections 4–5.** Self-repair often brought modest or absent gains once inference cost was considered. Better feedback helped: in a small study of 40 failing programs, GPT-4 repairs succeeded 33.30% of the time with its own feedback versus 52.60% with human feedback. These were repeated repair samples, not 40 independent demonstrations of repository-agent improvement; human debugging time was not measured. This is a close precedent for separating the quality of diagnosis from the ability to execute a repair. [Paper](https://arxiv.org/html/2306.09896v4)

**RLEF, Grounding Code LLMs in Execution Feedback with Reinforcement Learning (2025 revision), sections 2–3.** The authors trained Llama 3.1 models to revise code using execution feedback. Feedback came from public tests; separate private tests determined final reward. After training, genuine feedback supported more effective correction than randomized feedback. Before training, independent sampling was competitive or better at some budgets. The tasks were competitive-programming/code-synthesis problems, not repository repair. The transferable design lesson is to separate feedback supplied to the solver from independent final assessment, and measure cost as well as recovery. [Paper](https://arxiv.org/html/2410.02089v2)

### B. Evidence that training recovery is possible, with important failures

**SCoRe, Training Language Models to Self-Correct via Reinforcement Learning (2024), sections 4–6.** Offline correction-trace fine-tuning was not reliably sufficient: experiments showed distribution mismatch, minimal-change collapse, and harmful revisions of correct answers. Their stronger results used multi-turn online RL with safeguards against those failure modes. The paper studies Gemini models on math/code tasks; the detailed SFT failure analysis is on MATH. It supports measuring both incorrect-to-correct and correct-to-incorrect transitions, not assuming that supervised correction examples will transfer to our agent. [Paper](https://arxiv.org/html/2409.12917v1)

**Agent-R, Training Language Model Agents to Reflect via Iterative Self-Training (2025), sections 3–4.** This method creates revision trajectories around mistakes from the current policy, mixes them with good trajectories, and iteratively recollects data. It provides a constructive example of supervised recovery training. However, its Llama-3.1-8B evaluation uses WebShop, ScienceWorld, and TextCraft, with substantial tree-search data collection. It does not demonstrate repository-level coding gains or a cheap recipe for our budget. [Paper](https://arxiv.org/html/2501.11425v1)

**SWE-Gym, Training Software Engineering Agents and Verifiers (2024 preprint), section 3.2.** Training Qwen-2.5-Coder-32B on 491 successful teacher trajectories improved SWE-bench Verified resolution from 7.0% to 20.6%. In a different comparison on Lite, adding 868 self-generated successes reduced performance from 15.3% to 8.7%. Thus success-only training can work, and simply accumulating more own-policy successes can fail. The 100-turn allowance and different model/scaffold limit transfer to our 28-tool, eight-minute v2. This paper is a reason to retain a successful-trajectory training control. [Paper](https://arxiv.org/html/2412.21139v1)

### C. Newer methods worth understanding, not immediately adopting

**SDPO, Reinforcement Learning via Self-Distillation (January 2026), sections 2, 4, 7.** A feedback-conditioned version of the current model supplies token-level training guidance to the ordinary policy. This is more specific than saving corrected answers for SFT. Results include competitive programming, not our repository setting. The authors explicitly note dependence on in-context learning and useful feedback; weaker models or poor feedback can underperform. Some experiments use four GH200 GPUs. SDPO is a possible later research path if Gemma demonstrably benefits from feedback, not a drop-in low-cost replacement for our trainer. [Paper](https://arxiv.org/html/2601.20802v1)

**FC-SWE, Failure-Conditioned RL for Long-Horizon Software Engineering Agents (October 2026), sections 4 and appendices A/B/G.** This recent preprint directly studies repository recovery. Qwen3.5-4B improved from GRPO's 38.9%/48.5% first/two-attempt resolution to 41.7%/52.8%. Critical limits: recovery sees official benchmark-test feedback; checkpoint selection uses 100 tasks within the 500-task reported evaluation; total training compute is not matched; controlled agents get up to 100 interactions and 30 minutes per attempt. It supports further investigation of recovery, but its reported advantage does not establish our deployable benefit or independent generalization. [Paper](https://arxiv.org/html/2610.07898v1)

Supplementary negative evidence: intrinsic self-correction without external feedback can degrade reasoning performance in [Huang et al. (2023)](https://arxiv.org/abs/2310.01798). That finding does not say correction with execution evidence can never work.

## 3. What our existing evidence contributes

The following are historical results verified by reading their local records today, not newly executed experiments:

- [October 22 execution readout](../eval/execution-20261022/EXECUTION_READOUT_2026-10-22.txt): denied-edit replay found no new passing repair in its bounded sample; infrastructure and reconstruction limitations remain recorded. More calls alone are not the selected hypothesis.
- [October 22 source-refresh pair](../eval/dev-loop/20261022-2048-source-refresh-local/READOUT_2026-10-22.txt): both arms solved the synthetic fixture, and the candidate never invoked the new skill. Helper availability does not demonstrate useful activation.
- [October 22 planning corrections](../DAY_PLAN_2026-10-22.md): different failure cohorts and definitions must remain separate; a nonempty failing patch does not identify its cause. The frequently reused full54 is development evidence, not a newly untouched holdout.
- [October 13 recovery lifecycle](LORA_LIVE_CPU_PROBE_RESULT_2026-10-13.txt): a scripted toy capture/restore/correction/continuation/fresh-verification cycle passed. This did not establish a live teacher's quality, model benefit, campaign readiness, or a training release.
- [Existing teacher interface](../dev/lora/recovery_teacher.py) requests one corrective action from the full captured learner request. [Existing correction renderer](../dev/lora/recovery_correction.py) keeps the prefix as context and applies supervision only to the new action. This is useful groundwork for a possible later action-distillation study. The historical teacher endpoint/configuration is not selected or invoked by this report.

The old recovery work concerned specific bundle/runtime contracts, including graph tools. It cannot be assumed compatible with current v2 merely because its files exist. Inspect and reuse applicable components; do not revive the old 16-environment campaign or build another general framework for this diagnostic.

## 4. Competition fit

The [official overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview) specifies the fixed Gemma checkpoint for every agent/subagent, optional LoRA adapters, restricted tools/skills, and a 12-hour total patch-generation limit including sandbox setup. A stronger external critic cannot be part of the scored inference path.

Detailed interface evidence is the official README fetched October 22 and the pinned-compiler checks in the [compatibility readout](../eval/dev-loop/20261022-1838-source-ranges/READOUT_2026-10-22.txt). Its archived [README](../eval/dev-loop/20261022-1838-source-ranges/official-HARNESS_README.md) still hashes to 445000219b803942c469391ec8b69791a31e9cec2f934738c767e34b5ca0aa1f. The older official/competition/HARNESS_README.md has different bytes; this research does not silently treat them as the same version.

Consequences for this design:

- Counterfactual prefix intervention belongs to a research runner. Shipping an arbitrary callback that injects a diagnosis is not supported by the examined submission surface.
- Potential submission forms are ordinary agent behavior, a permitted same-Gemma reviewer, or a compatible adapter. Each needs a concrete deployment check and observed activation before expansion.
- Solver feedback must come from issue text, repository material already visible to the agent, its own tools, and permitted existing tests. Hidden evaluator feedback is assessment-only. Never tell a continuation that its patch failed merely because the offline grader knows that.
- A passing visible test is not a certificate of full correctness; an import or collection error is not automatically a repair signal. Baseline evidence is needed before attributing such an error to the edit.
- Training on external materials would require provenance, eligibility, and applicable terms to be checked separately. This report recommends no new dataset download and makes no blanket external-data licensing claim.

## 5. Proposed diagnostic: three conditions at the same observed state

### Hypothesis and alternatives

Hypothesis: for a meaningful subset of eligible development failures, v2 has enough relevant observations but selects an ineffective correction; a grounded diagnosis improves its continuation within the remaining allowance.

Alternatives: observations lack the necessary facts; feedback is misleading; the model cannot execute the proposed repair; useful intervention arrives too late; a change merely induces another random guess; or review harms an already sound patch.

### Cohort and checkpoint

Proposed scope is 12 distinct, already-exposed eligible development tasks across at least three repositories, including four historical successes as regression controls and eight failures. This is a design target, not a selected roster or a power calculation. Use existing metadata/audits to reconcile exclusions, exposure, reserved splits, and available snapshots before opening permitted traces. Do not reuse a protected cohort because its folder happens to be called training or heldout.

Choose one checkpoint per task using a rule based solely on agent-visible events: for example, after the first completed focused check following a real source mutation, while useful time and calls remain. Freeze the exact rule and minimum remaining allowance before selection. Both passing and failing visible checks may qualify. Invalid tool calls and collection failures must be identified separately.

Historical outcome metadata may stratify the diagnostic roster, but must not enter the diagnosis. Do not choose the intervention point by looking ahead to a winning trajectory. Report how many source tasks lack a usable checkpoint; this coverage limits the practical opportunity. A 12-task selected panel cannot estimate the competition-wide prevalence.

### Conditions

| Arm | Continuation | Question |
|---|---|---|
| A: ordinary | Frozen v2 resumes with the original observations | What happens without an added diagnosis? |
| B: Gemma diagnosis | A short, frozen note produced by the same Gemma from that exact prefix is supplied before continuation | Can Gemma formulate and use useful feedback? |
| C: expert diagnosis | An analyst prepares a short evidence-grounded note from the identical prefix; Gemma implements any repair | Does higher-quality diagnosis reveal recoverable opportunity? |

For the first diagnostic, prepare B and C notes separately and inject them through the same research path. Use the same proposed 150-word limit and schema for both. A keeps its ordinary continuation. All continuations receive the same remaining solver allowance; note tokens count against context, and note preparation tokens/time/cost are recorded separately. Thus the injected-note experiment is not an end-to-end efficiency comparison. In particular, B must later pay its real diagnosis cost inside the original task budget before it can be called deployable.

Note schema: observed evidence; suspected contract mismatch; one next check or correction direction; uncertainty or no-change recommendation. No patch, replacement implementation, future outcome, hidden assertion, or direct action execution by the analyst. The analyst receives no filesystem browsing beyond the captured evidence packet, no successful comparison trace, and no final verdict label. If evidence is insufficient, the note must say so.

The same-person analyst may already know project-level history; a restricted packet alone cannot certify perfect blindness. Prefer episodes whose detailed repair traces the analyst has not seen, record prior exposure, and downgrade contaminated notes. No new subagents are required or dispatched by this report.

### Fidelity and accounting

Capture the complete current model-visible context, tool definitions, source state, relevant environment state, and remaining budgets. A guessed reconstruction from a final patch is insufficient. Checkpoint restoration must preserve the solver's elapsed budget while excluding the offline research pause consistently across arms. Compaction and sampling stay fixed.

Rotate arm order by task to reduce warm-cache/order effects. A later repeat runs the entire unchanged schedule with the frozen trial configuration; do not repeat only rescues. Record every scheduled error, timeout, unusable note, and incomplete case. Multiple continuations of one task are repeated measurements, not independent tasks.

Twelve tasks times three arms means 36 continuations. A complete repeat means 72 continuations over the same 12 tasks. With eight minutes as a loose per-continuation ceiling, one panel could consume up to 4.8 hours of agent time, plus prefix acquisition, note creation, setup and grading; actual remaining budgets should make it smaller. This is not a cheap run merely because the cohort is small. Obtain a concrete estimate from usable checkpoints and the chosen backend before scheduling. Refresh resource availability rather than reusing yesterday's balances or allocation grants.

Prefer local/free screening when it can faithfully answer the diagnostic question. GGUF/API evidence still needs exact competition-stack confirmation. No new dollar budget or execution authorization is created here.

## 6. Measurements and decisions

Primary output is final independently assessed repairs, with paired wins/losses/ties, distinct task/repository counts, and errors/incompletes. Record healthy-patch regressions as carefully as rescues. Do not optimize for a persuasive diagnosis, a successful edit command, or a local test alone.

Secondary measurements: diagnosis accuracy and support in visible evidence; whether Gemma acted on it; unsupported assumptions introduced; repeated failed actions; original budget remaining; total model calls/tokens; diagnosis latency; complete end-to-end time once a deployable version exists. Independent assessment returns verdict metadata without feeding hidden diagnostics back to the solver or note author.

Interpretation:

- **B and C improve over A:** test a minimal same-Gemma review behavior end to end, including its actual cost, before considering training.
- **C improves, B does not:** feedback generation is a plausible bottleneck. A small corrective-label feasibility study may be justified; there is no demonstrated autonomous candidate yet.
- **B improves, C does not:** inspect expert-note quality and note-format sensitivity. Expertise is not an oracle.
- **Neither improves:** park this particular intervention. Check note quality and opportunity coverage before making any broader capability claim; do not initiate training to rescue an unsupported hypothesis.
- **Any apparent gain depends on hidden feedback, hindsight, extra unaccounted solver time, or mismatched state:** reject the inference.

Proposed conservative gate for expanding the diagnostic: at least two distinct paired rescues across two repositories, no lost historical-success controls, all planned arms interpretable, and grounded diagnoses actually used. If it passes, repeat the whole panel unchanged; advancement requires those rescues to recur without new losses on the controls. These are research spending rules, not significance claims or replacements for PROMOTION_POLICY.md. Freeze them before a future run; do not relax them after results.

## 7. If recovery is useful, how training should be tested

Start by reconciling existing adapter evaluations and serving overhead. A bad runtime comparison should not be mislabeled a data-method failure.

Possible least-complex training experiment: original Gemma decision prefix as input, verified corrective action/short continuation as the supervised target. Keep failed actions and tool errors as context, mask them from imitation loss, and require the resulting full continuation to pass independent assessment. A tool command succeeding is not enough to admit its label. Existing recovery_correction.py already embodies part of this boundary, but this session has not revalidated its current runtime compatibility.

Do not make a privileged expert note a required student input unless that exact note-production mechanism exists at deployment. Otherwise, the training and scoring inputs differ. Successful assisted continuations are not automatically usable unassisted training examples; labels must be grounded in the original available evidence and checked in the intended input format.

Compare a corrective mixture against a success-only adapter with matched checkpoint, quantization, adapter capacity, optimizer schedule, update count, and approximate supervised-token budget. Preserve success examples and measure regressions, but do not invent an optimal mixture ratio from these papers. Split data by task and preferably repository before label construction. Cap repeated examples per task so a few easy repairs do not dominate.

Keep training, development selection, and reserved final validation distinct. Test trained behavior both at recovery checkpoints and in full unassisted runs: a recovery-only gain can coexist with worse initial solving. Match adapter-enabled serving when isolating training differences, and separately compare the complete candidate to base-only v2 for practical wall-time cost.

RL/SDPO is a later option if this small study establishes an opportunity that simpler training cannot realize. Neither has been shown feasible for our Gemma 31B W4A16 environment and remaining budget. Do not translate their published sample-efficiency numbers into a local cost estimate.

## 8. What is ready, and what remains unresolved

Ready: primary-source rationale, counterevidence, a separation of the three abilities, a proposed diagnostic with honest cost accounting, and pointers to existing recovery components.

Unresolved before execution: eligible checkpoint coverage; exact state restoration on current v2/runtime; an evidence-only diagnosis protocol; backend and budget; and a documented path from a positive diagnostic to a supported submission form. Resolve these narrowly. If the existing runner cannot support the diagnostic without another large infrastructure project, stop and report that limitation.

No expected Kaggle uplift is assigned. The useful next decision is whether grounded feedback produces repeatable net repairs on this model under bounded conditions. The butler recommends examining the diagnosis before commissioning another laboratory.
