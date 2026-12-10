# CODEX — candidate proposals, 29 October 2026

**There is one plausible new family here: enforce a simpler action interface by removing tools, instead of adding another instruction to ignore.** I propose two related solve candidates and a separate time-donor experiment. None has evidence sufficient to promise +2/54 while meeting 0.95 of v2 duration. My central predictions are below that joint target. Manufacturing five confident recommendations would improve the stationery, not the agent.

This is research only. No bundles, scripts, queues or existing evidence were changed; no inference, downloads or remote mutations occurred. `research/second-pick-20261029/` remained unopened. Task examples below are already-exposed development IDs; they must never be embedded in candidate prompts.

**Base identity and novelty checks**

I compared all four runtime members in `submissions/ext-budgetaware-v2/` with the hosted anchor ZIP `6ff73d104725cc31deadd18787f3f55e5ce534889cec82387e3b280637d34887`: byte-identical. The prompt already requests batched searches, approximately 40-line reads, early editing, exact old-string copying and a heredoc fallback. Those are not new proposals. Neither is v24's edit-by-12 instruction. Its published practice dataset contains no v24 episodes and no overlap with full54, so it cannot supply task-level v24 rescue evidence.

The candidates below use only the fixed 31B model and official tools. They do not alter the parser, harness, compactor, evaluator or protected B00.

**1. Shell workspace interface plus 32 calls — grade C+ as a research hypothesis; not upload-ready**

**Exact changes against v2:**

- `agent.yaml`, replace the complete `tools` sequence below:

```yaml
tools:
  - run_command
  - read_file
  - edit_file
  - write_file
  - get_status
  - submit_patch
  - get_code_neighbors
  - search_similar_code
  - get_code_subgraph
```

with:

```yaml
tools:
  - run_command
  - get_status
  - submit_patch
```

- `eval_config.yaml`: `evaluation.max_tool_calls: 28` → `32`. Keep 8 minutes, 240-second command timeout and 80 turns. Keep sampling/thinking unchanged.
- `prompts/system.md`, HARD LIMITS first bullet: replace only `28 tool calls` with `32 tool calls`.
- In Locate, replace the sentence beginning `When both paths and line ranges are known` through `single region.` with: `Read source through run_command. When paths and ranges are known, print the needed regions together with sed and explicit line ranges; when only a symbol is known, use git grep with bounded context in that command.` Keep the existing 40-lines/three-regions guidance.
- Replace the first two bullets under Edit, from `Use edit_file for changes` through `do not rewrite the file from memory.`, with these two exact bullets:

> - Modify source through run_command using one inline Python script with a quoted heredoc. Read the existing file, set old and new to literal source strings, assert that old occurs exactly once, replace it once, and write the result. Copy old from a source observation; preserve unrelated content.
> - Use real line breaks in the Python source. Do not wrap the entire script in python -c. If the uniqueness assertion fails, read the needed region before constructing a new replacement. Create a new source file only when the issue requires it; never reconstruct an existing whole file from memory.

Everything else remains byte-identical. This fully specifies the proposed edit without installing a helper skill.

**Mechanism.** More calls addresses the call-starved class; removing `edit_file` makes its malformed multi-argument calls unavailable, and removing `read_file` forces the existing batching policy through one command interface. This differs from v2-act and c32-lean: the tool menu changes structurally. However, only tool unavailability is enforced. Useful batching, correct shell quoting and fewer re-reads remain hypotheses. An agent can waste thirty-two shell calls just as efficiently as twenty-eight specialized ones.

**Targets and counterexamples.** In `runs_extract.json`, run `v2fast6`, v2's `pvlib_1165` edit attempts at trace steps 30/32 were refused after 28 counted calls; `pydicom_965` had the same refusal at step 30. R11 identifies those as no-edit failures. Their extra-call opportunity is real, but an unapplied proposed edit is not a verified correct patch. `sqlfluff_2998` is a re-reading target: R11 documents repeated regions after compaction; R21 c32_r4 has a v2 loss/c32 win. `marshmallow_1524` in c32_r4 has eight ADK-rejected edit steps and a v2 loss: a parser-friction target.

Regressions to watch: `pydicom_1000` solved in v2fast6 **despite eight ADK rejections**; `sqlfluff_2573` solved despite four. Across the 415 eligible traced v2 rows, these tasks solve 5/11 and 8/9 respectively. Removing the familiar edit interface could break recoveries. `pvlib_1606` is another control: it solved in c32_r3's v2 arm but lost in c32's arm. Extra calls do not cure long thinking.

**Time and falsifiable prediction.** C32 alone costs roughly 1.03 of agent time; the full-duration evidence varies by run. A donor saving 8% of the same total would give the illustrative product `1.03 × 0.92 = 0.948`. That barely fits and is **not measured additivity**. No shorter cap is included: it would surrender the late repairs this candidate seeks.

My central forecast for two full54 pairs is **pooled net +2/108 paired observations** (+1 per 54), pooled duration **0.99 of v2**; plausible outcomes include losses. The ambitious success target is pooled net ≥+4 and duration ≤0.95, with positive mechanism evidence in both runs. Thus I expect the joint target to be difficult. Test this only after the separate donor below demonstrates useful time savings, or commit the full two-pair budget explicitly knowing that risk. If the composed candidate misses 0.95, hold it; do not infer wall eligibility from the multiplication.

Grade basis: good evidence for call starvation and parser errors; broad potential reach; directly applicable hosted interface; expensive decision and unproven time savings. C+, not an A wearing a borrowed cloak.

**2. Remove edit_file only, with 28 calls — grade C−; a narrower alternative**

**Exact changes:** in v2 `agent.yaml`, remove only `  - edit_file`. Apply the same two-bullet replacement under Edit from candidate 1. Keep `read_file`, `write_file`, all other tools, all limits and all sampling unchanged. Do not combine this with candidate 1 as an additional simultaneous experiment.

**Mechanism.** Force first-attempt shell replacements instead of asking the model to notice and escape a parser loop. C3's conditional fallback activated in only 1/19 applicable episodes, whereas tool removal does not require counting errors. This is a concrete difference from the already-proposed prompt-only edit-failure fix. Keeping read/write tools reduces the disruption relative to candidate 1, but also removes most of its hypothesized call savings.

**Targets/risks.** `marshmallow_1524` contributes 90 ADK rejections across seven v2 episodes, of which four nevertheless solve; `pydicom_1000` contributes 18 across eleven episodes. Target their failing episodes, but preserve their successful episodes as explicit controls. `sqlfluff_2573` has 15 ADK rejections across nine episodes and eight solves: it is primarily a regression risk, not evidence of a promised rescue. C7's within-task association is −2 percentage points with a wide interval; error removal has not been shown to improve solves.

**Time/prediction.** R14's corrected genuine edit-failure cost is approximately 3.6% of LLM time, not its earlier 6.6%. Even eliminating it completely cannot by itself purchase the required 5% total saving. Replacement commands can add tokens and consume counted calls where ADK rejections previously did not. Forecast: pooled net **0/108**, total duration **0.98 of v2**. A rare +4 pooled result is possible through affected-task recoveries, but not my expectation. Refute the mechanism if rejected edits merely become shell errors, total mutation cost rises, or historically successful recoveries disappear.

This is a lower-risk mechanism alternative, **not a wall-qualified +2 candidate**. Do not spend a solve slot on it merely to satisfy a requested count of ideas. Cost to a solve decision remains two full54 pairs under the owner's rule.

**Separate time donor T1: shell workspace interface, still 28 calls — grade C**

Apply candidate 1's tool-list, Locate and Edit changes only. Keep `max_tool_calls: 28` and the original HARD LIMITS text. Keep 8 minutes and 4096 thinking tokens. This isolates the interface hypothesis before paying for extra calls.

Target: **at least 8% less total bench duration with no observed solve loss**. I cannot substantiate that outcome in advance. Central forecast: duration **0.96**, solves approximately flat; the 0.92 target is the optimistic branch.

The opportunity budget is real but limited: R14 attributes 10.8% of wall time to re-reads and about 3.6% of LLM time to genuine edit failures. These are rough, partly overlapping measurements, not additive guaranteed savings. Obtaining 8% total savings requires avoiding a substantial fraction of that work, including at least several unnecessary model turns, and carrying little shell overhead. Merely exposing fewer schemas will not do it: prefill is small, graph calls were already absent, and C6 shows that per-turn savings are often spent on more turns.

For a future **time-only** 20-task screen, predeclare duration ≤0.92 and inspect source-inspection turns, rejected-edit turns, total completion tokens and compactions. Report solves and all regressions, but do not make a solve claim from that screen. If the timing target is missed, park T1 as an 8% donor; do not tune it after viewing outcomes and call the next version an exact repeat. Establishing solve preservation requires the authorized full54 comparison and its repeat. Even zero observed losses is not proof of zero population loss.

**Why I did not supply three more candidates**

- Shorter thinking has direct negative evidence; shorter command timeout cannot save 8% when tool execution is about 1%.
- A fixed `max_turns` stop loses late recoveries; the useful post-budget tail has no demonstrated safe config-only early-stop implementation. C32-lean already failed to shorten it.
- An earlier-edit rule, more batching prose, a locator, a second agent or a verification skill would recycle existing hypotheses. R15 also distinguishes assisted diagnosis from a deployable autonomous improvement.
- A 7–7.5-minute cap gives up late edits on `pvlib_1193`, `pydicom_965` and other existing successes. It is not a free donor.

**Evidence and limits.** Read R11, R14 (including its correction), R15, `NO_EDIT_SHAPE_2026-10-24.md`, R21 FRONTIER, candidate grades, C3/C6/C7 measurements, v24's actual files and its mining summary. Independently aggregated the existing metadata extract after policy/reserved-split filtering: **415 v2 episodes, 54 distinct tasks**. No raw task/reference/test-patch files were opened. Trace-step numbers count all recorded steps, not counted tool calls. `runs_extract.json` SHA-256: `0ed99784ebb31093253e93afcbabb67dc1f0db4f6abe4be881d5b8234d4475e1`.

Any future positive result remains development evidence. The normal promotion policy, explicit exploratory exceptions, exact archive identity and owner upload authority still apply.
