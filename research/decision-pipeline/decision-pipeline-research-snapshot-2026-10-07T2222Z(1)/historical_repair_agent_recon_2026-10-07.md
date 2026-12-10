# Historical repair agent evidence for Gemma 4

This evidence bank supports the potential-improvements shortlist and today's 7 October local 8 AM–10 PM plan. The user reports the existing run is still running. This work is research only; no proposed mechanism was adopted and no additional experiment was started.

Submission compatibility of the exact skill-wrapper dispatcher remains UNKNOWN pending V25 bridge inspection. Public rules allowing sandboxed skill scripts do not prove that a particular dispatcher signature or edit-payload route will work. Validate that interface before proposing a submission change.

Research checked 7 October 2026. This is read-only reconnaissance. No competitor code was downloaded to disk or executed, and no new evaluation was launched.

## Recommendation

Prioritize a small edit-serialization and feedback experiment when testing is authorized, followed by explicit failure budgets and termination. The strongest transferable evidence concerns reliable transformations and concise error feedback. Historical success does not establish a better Gemma configuration. Keep B00 as the incumbent until a candidate beats it on a paired, held-out set under the same serving stack and budget.

The closest historical contest is the 2024–2025 Konwinski Prize. SWE-bench methods provide deeper source-code and controlled-ablation evidence, but they are benchmark entries, not prize placements. A second comparably constrained software-repair prize contest was not verified in this pass; unrelated LLM hackathons are not substitutes.

## Evidence table

| Lead and date | Verified result and denominator | Public code evidence | Mechanism worth considering | Limits and estimated adaptation effort |
|---|---|---|---|---|
| Konwinski Prize winner Eduardo Rocha de Andrade; final standings July 2025, writeup 28 July | Final 1st of 617, penalized score 0.058242. Private denominator 120 is independently documented in 4th-place solution counts. Host recap rounds winner resolution to 8%; 9/120 is sponsor-post reporting mirrored by Techmeme, whose original X post was inaccessible | Winner's public Kaggle notebook reports best score on V2, Apache 2.0; notebook body was not accessible here. Underlying Agentless v1.5.0 is pinned and inspected below | SEARCH/REPLACE rather than model-authored unified diff; unit-test context for generated repros; fail-to-pass and pass-to-pass rejection; local/global runtime budgets | Best contest match, different base model and scoring objective. Winner-specific code was not inspected. Minimal edit/repro-context slice: roughly 0.5–1 engineering day before evaluation, estimate only |
| Konwinski 4th Genxxsky; 4 August 2025 writeup | Official final 0.016571; author gives 4 correct, 2 wrong, 114 skipped. Exploratory choose variant −0.008429: 2 correct, 3 wrong, 115 skipped, both 120 issues | Public Kaggle code links in author writeup; body not inspected | Bounded candidate generation, pytest-based checking, tree-sitter context | Two bundled pipelines, not a causal ablation. Author explicitly says many changes lacked thorough ablation. Lower-risk lessons are measurement and budget discipline; no code transplant proposed |
| Konwinski 5th Kenj; 3 August 2025 writeup | Official final 0.008239 on the same private leaderboard; raw solved count not independently verified | Author notebook linked in writeup; format implementation described, body not inspected | Regex traceback localization; 8 SEARCH/REPLACE candidates; apply changes then use git diff; submit first valid patch | Explicitly no test execution or environment setup in final simplified entry. Contradicts summaries claiming every top-five solution used test generation. Traceback-only skipping does not fit Gemma's plain pass metric |
| Konwinski 6th team 1M; notebook source dated 11 March 2025, inspected snapshot 14 August 2025 | Official final 6th, penalized score 0.008237; do not call this a 0.8237% resolve rate | Actual notebook inspected at 7bd0b135773216b01c7cd16de717ef05d48eef6c | 7 candidate generations, 3 LLM judgments each, unidiff parsing and bounded patch dry-run | Useful negative comparison. Specific selection defects found below; root has no explicit license file. Do not copy it on the assumption a medal implies reproducible or licensed code |
| Agentless v1.5.0; 28–29 October 2024 | GPT-4o SWE-bench Lite 96/300 = 32%; historical mean model API cost $0.70/issue | Actual repair, postprocessing, reranking and test code inspected at b150f28465a77a81a7f4776384957a4271f5bd69, MIT | Hierarchical localization; SEARCH/REPLACE; syntax screening; normalized candidate grouping and test-conditioned ranking | Controlled evidence uses GPT-4o and 40 repair candidates. Full pipeline is expensive for local model/harness budget. Extract one mechanism at a time; roughly 1 engineering day for narrow tests, several days for a complete reimplementation |
| PatchPilot; February–May 2025 | Paper Claude 3.5 Sonnet results: Lite 136/300 = 45.33%, $0.97/issue; Verified 268/500 = 53.6%, $0.99/issue | Actual repair and reproduction code inspected at 84ec3d3fbc34269078f9f9b62b9d390947344944, MIT | Small candidate batches; refinement of current best from test feedback; relocalize after no new passing tests; hard sample ceiling | Benchmark result, not contest win. API/cost numbers do not price Gemma L4 time. Full pipeline is large and incompatible as a direct drop-in. Narrow no-progress rule: roughly 0.5 day; full port several days, estimate only |
| Original SWE-agent and July 2025 mini-SWE-agent | Original GPT-4 Turbo: 286/2294 = 12.47%, Lite 54/300 = 18%. Mini July Sonnet 4 official per-instance details: 324/500 = 64.8%; current metadata's 64.93% is inconsistent with those details | Immutable original and mini sources, inspected separately and summarized below | Explicit action syntax, concise parse feedback, rollback on edit syntax failure, bounded bad-format retries | Closed-model benchmark evidence; neither score predicts fixed Gemma success. Mini's simple bash route still consumes step budget on malformed outputs |

Sources: [official final Konwinski leaderboard](https://www.kaggle.com/competitions/konwinski-prize/leaderboard), [winner writeup](https://www.kaggle.com/competitions/konwinski-prize/writeups/eduardo-rocha-de-andrade-1st-place-solution-write-), [winner notebook](https://www.kaggle.com/code/arc144/custom-agentless-fork), [4th-place writeup](https://www.kaggle.com/competitions/konwinski-prize/writeups/4th-place-solution), [5th-place writeup](https://www.kaggle.com/competitions/konwinski-prize/writeups/5th-place-solution), [host recap](https://www.kaggle.com/competitions/konwinski-prize/discussion/609204), [sponsor reporting mirror](https://www.techmeme.com/250724/h2250), [Agentless paper](https://arxiv.org/html/2407.01489v2), [PatchPilot paper](https://arxiv.org/html/2502.02747v1).

## What the rules actually support

Konwinski was offline, open-weight and time-limited: 30 minutes per issue; final forecasting notebook budget 24 hours. Its score was (correct − wrong − skipped/10,000) / all issues. A wrong patch costs almost as much as a correct patch earns, so skipping at low confidence can be rational.

Gemma 4 currently scores the percentage of repositories passing validation tests, with 12 hours for all tasks including sandbox setup. Every agent/subagent must use gemma-4-31b-it-qat-w4a16-ct. Agent Configs can use permitted harness tools, AgentTool subagents and sandboxed skill scripts. An arbitrary external agent runner, other inference model or privileged Docker setup is not a drop-in submission.

Consequently, preserve confidence when it helps allocate limited compute or choose candidates. Do not import Konwinski's hard skip policy: an uncertain nonempty patch has positive possible reward under plain pass percentage, unless continuing prevents spending the budget more effectively elsewhere.

[Konwinski overview and evaluation](https://www.kaggle.com/competitions/konwinski-prize/overview/description), [Gemma 4 overview and evaluation](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview).

Code release is competition-specific. Konwinski winners must license the winning submission/source under MIT, Apache 2.0 or BSD and deliver reproducible code and documentation. Its public-code-sharing rule also imposes an OSI-approved commercial-use license on code shared through the competition. This does not imply every entry has a public GitHub repository, or that every Kaggle winner in unrelated competitions must publish under the same terms. Public code may be a Kaggle notebook. Verify the actual repository license and attribution before copying.

[Konwinski rules](https://www.kaggle.com/c/konwinski-prize/rules), [Kaggle competition close guidance distinguishing research and commercial license obligations](https://www.kaggle.com/competition-close).

## Agentless source mechanisms

The exact source pin is [v1.5.0 commit b150f284](https://github.com/OpenAutoCoder/Agentless/tree/b150f28465a77a81a7f4776384957a4271f5bd69), confirmed through the Git ref.

- [repair.py lines 99–184](https://github.com/OpenAutoCoder/Agentless/blob/b150f28465a77a81a7f4776384957a4271f5bd69/agentless/repair/repair.py#L99-L184) requests file path plus contiguous SEARCH and REPLACE text. The model need not count diff hunks. [Postprocessing lines 511–567](https://github.com/OpenAutoCoder/Agentless/blob/b150f28465a77a81a7f4776384957a4271f5bd69/agentless/repair/repair.py#L511-L567) rejects syntax failures and empty-line-only changes. It computes lint feedback but does not require lint_success for accepting the diff.
- Despite its name, _post_process_multifile_repair in this pinned release explicitly edits only the first file in its grouped commands. It also uses eval to decode that filename. Neither behavior should be copied into a reliable multi-file edit layer. This illustrates why inspecting the exact release matters more than assuming features from the project name or current branch.
- [postprocess_data.py lines 511–659](https://github.com/OpenAutoCoder/Agentless/blob/b150f28465a77a81a7f4776384957a4271f5bd69/agentless/util/postprocess_data.py#L511-L659) groups per-file commands and applies edits within localization intervals, processed backwards. It includes permissive normalization/ellipsis heuristics. These are not a guarantee of atomic or unique matching; inspect and test the exact parser rather than copying its assumptions.
- [rerank.py lines 156–287](https://github.com/OpenAutoCoder/Agentless/blob/b150f28465a77a81a7f4776384957a4271f5bd69/agentless/repair/rerank.py#L156-L287) prefers candidates with minimal regression failures, then passing reproduction tests; if no candidate passes reproduction, it falls back to regression-only candidates. It groups normalized patches and breaks vote ties by earliest appearance. Returning a best remaining candidate is better aligned with Gemma's plain pass score than an unconditional skip when repro generation fails.
- [reproduction-test code](https://github.com/OpenAutoCoder/Agentless/blob/b150f28465a77a81a7f4776384957a4271f5bd69/agentless/test/generate_reproduction_tests.py) and [reproduction runner](https://github.com/OpenAutoCoder/Agentless/blob/b150f28465a77a81a7f4776384957a4271f5bd69/agentless/test/run_reproduction_tests.py) are separate stages. The default experiment README samples 40 repros and four sets of ten patches. That quantity should not transfer without a compute calculation.

Controlled Agentless evidence is specific: majority voting resolves 77/300; adding regression checking reaches 81/300; adding generated reproduction reaches 96/300. Four separate sampled localization choices with ten patches each yield 96/300 versus 88/300 from a greedy location with forty patches. Reproduction quality and selection matter, but this is a bundled GPT-4o setting, not evidence for our already losing grounded-repro variant. [Paper Tables 3–4](https://arxiv.org/html/2407.01489v2).

## Specific defects in the 6th place notebook

[Inspected notebook at 7bd0b135](https://github.com/quan16369/Kaggle-Konwinski-Prize-6th-Place-Solution-/blob/7bd0b135773216b01c7cd16de717ef05d48eef6c/6th-place-solution.ipynb). Cells are stable locators because GitHub renders notebooks without dependable Python line anchors.

1. Cell 16 defines choose_patch_string_optimized. Its final min_yes_votes check uses the loop variable judgments after all candidates have been visited. It therefore evaluates the last candidate's votes instead of necessarily the selected candidate's votes.
2. Cell 18 calls that function with VALIDATION_COPY_COUNT as the fourth positional argument. In the signature that position is correction_threshold_percentile, so the value 3 replaces the intended default 99th percentile. The caller does not set validation_copy_count there.
3. Cell 16 subtracts the quantities named valid_format_bonus and dry_run_bonus. This naming/behavior mismatch can hide incorrect assumptions during reuse.
4. file_count_penalty is zero, so the code does not implement an effective penalty for changing several files.
5. The best-vs-runner-up calculation excludes every equal best-score value rather than excluding only the selected index, which can inflate separation for tied candidates.
6. The patch dry-run has a 60-second subprocess timeout but catches CalledProcessError, not TimeoutExpired. A timeout can escape the helper.

These are static observations, not a demonstrated explanation of the final leaderboard score. The inspected snapshot is not independently proven identical to the final submitted notebook. The repo root only contained README and notebook, with no explicit LICENSE file. Useful mechanisms may be studied; copying requires license verification.

## PatchPilot source mechanisms

[Source pin 84ec3d3f](https://github.com/ucsb-mlsec/PatchPilot/tree/84ec3d3fbc34269078f9f9b62b9d390947344944), dated 5 June 2025.

[repair.py lines 1852–2020](https://github.com/ucsb-mlsec/PatchPilot/blob/84ec3d3fbc34269078f9f9b62b9d390947344944/patchpilot/repair/repair.py#L1852-L2020) limits generation by max_samples, reduces the final batch to the remaining allowance, reranks between batches and removes fully verified tasks from further refinement. Its documentation uses max_samples 12 and batch_size 4. [bfs.py lines 144–267](https://github.com/ucsb-mlsec/PatchPilot/blob/84ec3d3fbc34269078f9f9b62b9d390947344944/patchpilot/repair/bfs.py#L144-L267) constructs stepwise SEARCH/REPLACE edits and gives concrete feedback for unmatched original text and formatting errors.

The publication's stability test used three seeded runs on 45 examples preselected from 102 examples both tools had previously solved. This is evidence on a selected easy-for-both subset, not a representative estimate of all-task robustness. A useful transfer is to retry with genuinely new test feedback or relocalize after no progress. Avoid adding repeated model-verifier calls when the underlying edit transport is still failing. [Paper](https://arxiv.org/html/2502.02747v1).

## Original SWE agent and mini source mechanisms

Original-era [SWE-agent source at 057b9957](https://github.com/SWE-agent/SWE-agent/tree/057b995736b0359f847cd9f4857905b542833aca), dated 21 May 2024, has three useful engineering details.

- [Multiline command guarding](https://github.com/SWE-agent/SWE-agent/blob/057b995736b0359f847cd9f4857905b542833aca/sweagent/agent/agents.py#L399-L429) converts a line-range edit ending with end_of_edit into a quoted heredoc on the host side. This moves shell escaping work out of the model's edit body.
- [Transactional linting editor](https://github.com/SWE-agent/SWE-agent/blob/057b995736b0359f847cd9f4857905b542833aca/config/commands/edit_linting.sh) backs up the file, applies the candidate, checks selected Python lint errors and reverts a failing edit. It explicitly tells the model whether the edit was applied and shows updated or original context.
- [Error and autosubmission handling](https://github.com/SWE-agent/SWE-agent/blob/057b995736b0359f847cd9f4857905b542833aca/sweagent/environment/swe_env.py#L323-L378) tries to save the current patch on terminal errors. Bad-format re-querying is bounded, and temporary error history does not permanently flood normal context. The [last-five-observation configuration](https://github.com/SWE-agent/SWE-agent/blob/057b995736b0359f847cd9f4857905b542833aca/config/configs/default_sys-env_window100-detailed_cmd_format-last_5_history-1_demos.yaml) trims old observations while preserving actions.

Its controlled Lite experiment is informative but model-specific: 18% full ACI versus 11% shell-only **with** a demonstration. The advertised +10.7 percentage points is against shell without a demonstration, 7.33%. Removing linting lowers the result to 15%; removing the edit action to 10.3%; full observation history to 15%. These distinctions matter when estimating a mechanism's independent contribution. [NeurIPS 2024 paper](https://papers.neurips.cc/paper_files/paper/2024/file/5a7c947568c1b1328ccc5230172e1e7c-Paper-Conference.pdf).

[mini-SWE-agent v1.0.0 at a2b0efee](https://github.com/SWE-agent/mini-swe-agent/tree/a2b0efee5fd9c1d3bc9fdfc6fe88036a2235d74d), dated 22 July 2025, takes a much simpler route:

- [Core agent](https://github.com/SWE-agent/mini-swe-agent/blob/a2b0efee5fd9c1d3bc9fdfc6fe88036a2235d74d/src/microsweagent/agents/default.py) requires one fenced bash command using regex parsing, with no native tool calling. Observations and actions form a linear history.
- Format errors append corrective text and continue. They still consume model calls and cost; there is no separate bad-format circuit breaker. Adopting the simple shell action alone would not prevent our 40-turn format-loss failure.
- [Original benchmark config](https://github.com/SWE-agent/mini-swe-agent/blob/a2b0efee5fd9c1d3bc9fdfc6fe88036a2235d74d/src/microsweagent/config/extra/swebench.yaml) uses a $3 model-cost cap, unlimited internal steps, a 60-second command timeout, and truncates long output to head/tail. A later 26 July source snapshot introduced a 250-call cap; that later configuration must not be passed off as the exact v1.0.0 benchmark setting.
- The [official per-instance result file](https://github.com/SWE-bench/experiments/blob/40f164d5b8f1d249bf95a6df8b74b577fd8e519d/evaluation/verified/20250726_mini-v1.0.0_claude-sonnet-4-20250514/per_instance_details.json) contains 324 resolved and 176 unresolved cases. Its 64.8% is more auditable than inconsistent current aggregate metadata. This is Claude Sonnet 4 performance, not open-Gemma performance.

Both approaches use an action syntax and explicit state. Their different success mechanisms argue for testing the specific payload and feedback Gemma can reliably produce, rather than assuming elaborate ACI or bare bash is universally best.

## Proposed validation order

These are research recommendations and estimated test effort, not authorization or an experiment already begun.

1. Edit transport and application: hold prompts/localization fixed; compare native edit arguments with the smallest rules-compatible serialization/apply layer. First validate apostrophes, backslashes, multiline Python indentation, duplicate search text, missing search text, multiple-file edits and atomic rollback using synthetic fixtures. Measure malformed-call rate, successful-edit rate, wasted turns, whether any accepted edit differs from intended text, repair outcome and end-to-end runtime. Estimated adaptation: half to one day; fixture checks need no model compute.
2. Failure budgets and end state: separately compare bounded format-recovery and no-progress stopping while preserving the best valid patch. Distinguish syntax/transport error, no-match, test failure and environment failure. Do not abandon a partially good patch because the last trial failed. Estimated adaptation: half a day; model cost depends on paired task count and observed task runtimes.
3. Reproduction context: only after transport is stable, add repository import/setup examples and focused existing tests. A repro is useful only if its original failure matches the reported issue, not an import error, timeout or missing package. Keep generated tests external to the final source diff, and do not reject every task with no successful generated repro. Estimated adaptation: one day; one generation plus pre/post execution per test increases inference and sandbox time.
4. Candidate selection and localization diversity: consider at most a small, budgeted second candidate with a different suspected edit location, ranked by executable evidence. Preserve an ungated fallback. Estimate paired inference cost before increasing branch count. Full Agentless/PatchPilot sampling would materially expand compute and is a later lead.

The saved hosted observations B00 .12 and grounded-repro-v1 .05 remain the current evidence. C02's one paired loss rejects that candidate for now; it does not establish that every reproduction method loses. CT W4A16 starter parity remains pending, so a local result should not be described as a verified hosted failure.

## Verification gaps

- Winner notebook V2's main body and private input datasets were not read; its public page alone does not establish a reproducible pinned winner implementation.
- Some Kaggle SPA writeups were available through indexed page text but direct opens returned an empty body. All competition rankings used the official final leaderboard, not user titles.
- The denominator 120 is directly supported by 4th-place full counts. Winner 9/120 is available in a mirror of a verified sponsor post; the original returned HTTP 403. The final penalized score is independently official.
- Benchmark API dollar costs are historical and model-specific. No estimate of current Gemma L4 GPU charges, quota draw, or per-task wall time was measured here.
- No source-code mechanism was silently adopted.
