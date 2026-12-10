# Research Direction After E10: Fix Issue-to-File Localization Before Touching the GPU

## Executive finding

E10 did something unusually useful for a failed experiment: **it localized the failure of the localization system itself**.

Your six-task screen says the same-file symbol scaffold was not the dominant bottleneck. In half the cohort, the correct file was absent from the lexical top three; in those cases, no amount of clever sibling ordering could rescue the candidate. The `rich_3905` result shows the downstream idea was real—once the right file was present, exposing `Progress.stop` helped—but the mechanism was operating one stage too late.

Recent research strongly supports that interpretation. RepoNav, published in September 2026, explicitly describes itself as a **post-retrieval** interface, not a retriever. Its gains occur after plausible files have already been retrieved: organizing those files into symbol-oriented scaffolds improved average Function Acc@5 from 0.509 to 0.557 and narrowed the file-to-function gap. citeturn18view6turn18view7 That is almost a laboratory description of what happened with E10: the scaffold can improve navigation **inside a correct candidate file**, but it cannot manufacture a missing file.

The strongest next research direction is therefore not E10b, another graph variation, or a more generous symbol scaffold. It is:

> **Mine B00's successful and failed trajectories to discover how adaptive repository search crosses the issue-to-code lexical gap, then turn the successful behavior into one prompt-only mechanism: repository-grounded query reformulation.**

I would provisionally call that candidate **E11 — Repository-Grounded Query Reformulation**, or RGQR.

It should **not** receive a hot run yet. The literature makes E11 worth a static qualification screen; it does not supply the local direct evidence required by your frozen rubric.

The central architecture becomes:

```text
issue
  ↓
structured extraction of explicit clues
  ↓
repository tree / path inspection
  ↓
high-precision initial searches
  ↓
repository-native terms discovered from hits
  ↓
adaptive reformulation
  ↓
candidate files
  ↓
ordinary B00 diagnosis
```

That differs subtly but importantly from E10's:

```text
issue
  ↓
static lexical ranking
  ↓
top-three files
  ↓
symbol scaffold
```

The research increasingly says **the arrow between "issue" and "candidate files" needs to be interactive and repository-grounded**.

## What E10 actually falsified

Based on your frozen E10 evidence, I would draw four conclusions, and only four. Going beyond them risks the very benchmaxxing-in-a-nicer-hat problem you identified.

First, **static issue-token overlap is inadequate as the sole file-entry mechanism**. Your Recall@3 was only 3/6 and did not improve at Recall@5, so merely widening the same ranking was already showing diminishing value.

That result is consistent with newer large-scale retrieval work. CORE-Bench frames agentic code retrieval as **requirement-driven repository search**, not ordinary natural-language-to-snippet matching. Its benchmark covers 5,061 issue-to-edit retrieval queries across 632 repositories and reports large performance drops when embedding systems move from conventional code-search tasks to realistic issue-to-edit retrieval. The authors specifically point out the intent-to-implementation gap, heterogeneous repository evidence, and repository-local distractors as reasons this task is harder. citeturn23view0

Second, **E10 does not really falsify sibling-symbol navigation**. It falsifies using sibling-symbol navigation as the answer to your current bottleneck. RepoNav itself says it consumes already retrieved files and reorganizes them; downstream patch-generation evaluation is still future work in that study. citeturn18view6turn19view2

So `rich_3905` is worth remembering, not chasing. It says:

> Once file recall is healthy, a lightweight same-file scaffold may become useful again.

Put E10 on the shelf rather than in the furnace.

Third, **the next evaluation target should be file retrieval, not symbol retrieval**. There is little value in optimizing Recall@12 symbols while the relevant file is missing. This matches SWE-Explore's decomposition of repository exploration from patch generation: on 848 tasks spanning 203 repositories, whether an explorer reaches the right file and surfaces useful evidence early correlates strongly with downstream repair, while efficient, compact context is also highly predictive. citeturn17view3turn19view3

Fourth, your six-task result is too small to tell you *why* B00 succeeds where the static proxy fails. That is now the most valuable unknown.

The prime suspect is **adaptive vocabulary acquisition**:

```text
issue language
    "preserve newlines"
          ↓
initial imperfect search
          ↓
README / test / nearby module / error / import
          ↓
repository language
    actual function/class/option names
          ↓
second search
          ↓
correct implementation file
```

A static lexical benchmark never gets that second chance.

That hypothesis is strong enough to investigate, but it should remain a hypothesis until your B00 trajectories confirm it.

## What the research says about getting from issue text to files

### Repository structure is unusually valuable

Agentless begins localization by turning the repository into a tree and asking the model to rank likely files from **the tree plus the issue description** before doing finer class/function localization. In its localization ablation, prompting over repository structure found a ground-truth file in 78.7% of evaluated cases, embedding retrieval alone reached 67.7%, and combining the two reached 81.7%. Those numbers are not transferable performance targets for Gemma 4 or your competition, but they are strong evidence that directory/file naming information carries useful localization signal independent of source-text similarity. citeturn18view0turn18view1

That directly answers your first research question:

> **Can repository-tree and exact filename/module clues improve coverage?**

Yes, there is good external evidence that they can. More importantly for your setup, this does not inherently require a bespoke retriever. A compact file listing can be obtained through ordinary repository commands if B00 already exposes command execution, leaving the candidate declarative rather than introducing another competitor-only callback.

Agentless also found that only a minority of issues provide exact lines, while roughly half provide enough information to identify the correct file at file granularity through natural-language location hints, stack traces, or related search terms. citeturn18view2 This suggests treating paths, modules, filenames, identifiers, and stack traces as **different evidence types**, rather than flattening every issue word into one lexical bag.

### Structured reformulation beats generic paraphrasing

The most directly relevant study I found is *Reformulate, Retrieve, Localize*. Rather than feed the entire bug report directly into retrieval, it extracts a structured representation containing:

- paths and filenames,
- code identifiers,
- snippets,
- stack traces,
- error messages,
- and a concise explanation. citeturn18view3turn18view4

The important finding is not merely that “LLMs improve search.” It is **which information helped**.

On the paper's SWE dataset, raw bug-report BM25 achieved Hit@1/5/10 of 0.400/0.640/0.753. Using the full extracted schema raised those to 0.473/0.740/0.853. A combination of explanation, identifiers, and snippets reached 0.476/0.757/0.853. By contrast, the explanation-only reformulation fell to 0.370/0.653/0.753. citeturn19view0

That is quite important for your “preserve newlines” question.

**Free-form semantic expansion is not the obvious answer.**

Telling Gemma, in effect,

> “Think of synonyms for ‘preserve newlines’ and grep those”

risks creating search vocabulary that exists only in the model's imagination.

The better pattern is:

> **compress the issue, preserve hard code clues, then acquire new vocabulary from the repository itself.**

The same paper's agentic workflow performs structured extraction, retrieval, file inspection, and final file ranking. On its SWE setting, the agentic Qwen3-30B configuration reached Hit@1 of 0.727 and Hit@5 of 0.887, compared with 0.476 and 0.757 for its reformulated-BM25 baseline. Different models and experimental conditions prevent treating that as an expected gain for E11, but the magnitude strongly argues that iterative inspection adds information beyond a single static query. citeturn18view5turn19view1

### Modern agents are behaving more like investigators than search engines

CORE-Bench reaches essentially the same conclusion from another direction. Its authors characterize real coding-agent retrieval as iterative use of commands such as `ls`, `grep`, `find`, file reads, and progressive narrowing rather than a single embedding lookup. They distinguish **edit localization** from **broader supporting-context retrieval**, because an agent may need tests, configuration, documentation, helpers, and related calls before it knows where the actual edit belongs. citeturn23view0

SWE-Explore provides particularly strong support for mining your B00 trajectories. Instead of defining relevant context solely as the lines changed by the eventual patch, it builds its core exploration targets from regions actually read by **independent successful agent trajectories**, followed by refinement and auditing. The benchmark then shows that exploration quality tracks downstream repair performance. citeturn17view3turn19view4

That means your proposed B00 analysis is not merely forensic curiosity. It is remarkably close to a methodology now being used in research:

> **Successful trajectories themselves contain evidence about what useful repository exploration looks like.**

FastContext reinforces the practical importance of this stage: its trajectory analysis found repository searching and reading consume a substantial share of coding-agent turns and tokens, and missed files or noisy context can cause later reasoning to proceed from a bad hypothesis. Its trained explorer ultimately improved both localization and end-to-end results, although its dedicated trained-subagent architecture is considerably heavier than what I would recommend for your next competition candidate. citeturn18view8turn18view9

So I would borrow the **diagnosis**, not the machinery.

## The candidate worth qualifying next

### E11 — Repository-Grounded Query Reformulation

The cleanest single mechanism is:

> **Before committing to candidate files, transform the issue into a structured search plan and allow subsequent search terms to be derived only from either the issue or repository evidence already observed.**

That last constraint is the interesting bit.

It prevents “semantic expansion” from becoming hallucinated-query roulette while preserving B00's ability to adapt.

A declarative localization card could look like this:

```text
LOCALIZATION CARD

Edit mode:
  existing-file | likely-new-file | uncertain

Explicit paths / modules:
  ...

Explicit identifiers / APIs:
  ...

Quoted strings / errors / config keys:
  ...

Behavioral terms:
  ...

Candidate files:
  path | supporting evidence | evidence provenance

Repository-derived vocabulary:
  term | source file / search hit
```

Then give the agent a fixed search discipline.

**Pass A: mine explicit issue evidence.** Search exact identifiers, filenames, path fragments, API names, error strings, configuration keys, and distinctive literals before broad prose.

**Pass B: inspect repository topology.** Obtain a compact repository file tree and look for path/module correspondence. Directory and filename names are evidence in their own right, as Agentless demonstrates. citeturn18view0turn18view1

**Pass C: search rare combinations rather than generic words.** Prefer two or three discriminating issue terms over individually broad concepts such as `new`, `request`, `format`, or `error`.

**Pass D: bootstrap repository vocabulary.** After a plausible hit, extract exact nearby symbols, imports, module names, constants, configuration vocabulary, or tests. Those exact observed terms can seed the next search.

**Pass E: pivot after zero results.** Do not simply produce another paraphrase of the failed query. Change evidence sources: identifier → tree → test name → import → caller → configuration, for example.

The important distinction is:

```text
BAD EXPANSION

"preserve newlines"
    ↓
preserve line breaks
retain line endings
keep newline characters
multiline handling
...
```

versus:

```text
REPOSITORY-GROUNDED EXPANSION

"preserve newlines"
    ↓
search exact/distinct issue terms
    ↓
hit test/docs/module X
    ↓
observe `render_markup`, `Text`, `end`, `soft_wrap`
    ↓
search those exact repository-native names
    ↓
candidate implementation files
```

The latter is much harder to benchmax accidentally because every new search token has provenance.

This also cleanly incorporates the lesson from the query-reformulation study: identifiers and code signals were substantially more useful than explanation-only rewriting. citeturn19view0

I would **not** add graph navigation, E10's sibling scaffold, an analyzer subagent, a custom BM25 index, and RGQR simultaneously. The whole point of E11 should be to test one causal proposition:

> **Does repository-grounded adaptive query formation increase correct-file coverage over the existing static lexical proxy?**

Nothing else.

## B00 trajectory mining should happen before E11 qualification

This is, in my judgment, the highest-information experiment available to you now.

I cannot inspect the `C:\Users\Ayric\...` B00 trajectory artifacts from the material available in this chat, so I cannot honestly claim that B00 already exhibits the behavior below. That must be measured locally.

The good news is that you can learn a great deal from **already consumed or retired tasks** without burning another clean qualification task.

For every preserved B00 trajectory, turn repository exploration into an event sequence:

| Event | What to record |
|---|---|
| Search | query, command, result count, turn |
| Tree/listing | directory/file names exposed |
| Read | file and approximate lines |
| Vocabulary acquisition | identifier/path first observed |
| Query reformulation | which previous evidence supplied each new term |
| Gold contact | first read/search hit in eventual edited file |
| Patch start | turn where editing begins |
| Outcome | solved/failed |

The crucial variable is **query provenance**.

For every search term, classify it as:

```text
I = present in original issue
T = discovered from repository tree/path
R = discovered from source/test/doc read
M = invented/model-derived with no repository evidence
```

Then compare successful versus failed trajectories.

The strongest possible evidence for E11 would be a pattern such as:

```text
Successful B00:
issue query → imperfect hit → repository term → second search → gold file

Failed B00:
issue query → issue paraphrase → another broad query → wrong-file fixation
```

That would demonstrate the mechanism on **your exact model, tools, prompt environment, and benchmark family**, which is vastly more valuable than another external paper.

Conversely, suppose successful trajectories usually find the gold file with their first issue-derived grep and failures already perform plenty of repository-grounded reformulation. Then E11 should die immediately. The bottleneck is elsewhere.

That is why I would mine trajectories **before writing the E11 prompt**. Otherwise it becomes very easy to inspect a few winning runs and unconsciously encode anecdotes.

There is a second major advantage to trajectory analysis: **the edited file is not necessarily all the agent needed to read**. SWE-Explore explicitly derives useful context from reads in successful trajectories rather than equating “relevant” with “eventually modified,” and CORE-Bench separately models edit locations and broader contextual evidence. citeturn17view3turn23view0

For B00, I would therefore calculate at least:

\[
T_{\text{gold-file}}
\]

the turn of first gold-file contact;

\[
N_{\text{search-before-gold}}
\]

search/list/read operations before that contact;

and

\[
R_{\text{repo-derived}}
=
\frac{\text{pre-gold searches using T or R vocabulary}}
     {\text{all pre-gold searches}}
\]

You could also record **first useful hit**, repeated-query rate, number of distinct files inspected before gold contact, and total visible lines before gold contact. SWE-Explore found that early useful evidence and context efficiency are especially predictive of repair, supporting metrics of this kind rather than file recall alone. citeturn19view3

A very revealing table would be:

| Task | Result | Gold file reached? | First-gold turn | First query source | Winning query source | Repo-derived reformulation? |
|---|---|---:|---:|---|---|---:|
| task A | pass | yes | 6 | I | R | yes |
| task B | fail | no | — | I | — | no |
| task C | pass | yes | 4 | I | T | yes |

Do that across as many already-consumed B00 traces as you possess. There is no reason to limit this analysis to six if historical trajectories already exist.

### What would count as convincing evidence

I would look for three things before freezing E11.

First, **successful B00 should demonstrably use adaptive searches more effectively than failed B00**, not simply make more calls.

Second, **repository-derived queries should produce measurable incremental file hits** that issue-only queries did not.

Third, **the behavior should recur across repositories and issue types**. One beautiful FastAPI journey is a bedtime story, not a mechanism.

That distinction matters because recent exploration work finds agentic approaches clearly outperform simple classical retrieval overall, but exploration quality varies considerably among agents and methods. citeturn17view3turn19view3

## Handling sparse issues and new-file tasks without contaminating the experiment

### Sparse issue text

For something like “preserve newlines,” the research argues against unconstrained synonym generation.

The E11 rule should be:

> **The agent may infer hypotheses, but search vocabulary introduced after the first pass must be traceable to issue text or visible repository evidence.**

This gives the model room to reason without giving it permission to throw semantic spaghetti at `grep`.

For example:

```text
issue: "preserve newlines"

allowed initial evidence:
- preserve
- newlines
- any named feature/module/API elsewhere in issue

tree reveals:
rich/markup.py
rich/text.py
tests/test_markup.py

test read reveals:
Text.from_markup
soft_wrap

now allowed:
- Text.from_markup
- soft_wrap
- imports/callers observed beside them
```

This is an inference from the combined evidence rather than a mechanism directly benchmarked in one cited paper, but it follows the empirical pattern: repository structure is useful for file localization, structured code clues outperform explanation-only reformulation, and interactive explorers outperform static retrieval on realistic repository exploration. citeturn18view1turn19view0turn17view3

### New-file tasks need a different notion of “localization success”

Your release-automation example exposes an evaluation problem.

If the required final file **does not exist in the base repository snapshot**, no retriever can include that nonexistent path by retrieving existing file contents. Scoring such a task as an ordinary “gold existing file in top K” miss confounds two different abilities:

```text
MODIFICATION
issue → find existing implementation file

CREATION
issue → infer destination/convention → create new artifact
```

Recent feature-addition benchmarks support separating intermediate reasoning from final patch correctness. RACE-bench contains 528 repository-level feature-addition tasks and explicitly evaluates intermediate issue understanding, file localization, implementation planning, and step decomposition rather than treating the final patch as the only signal. citeturn20academia30 A newer unified issue-resolution benchmark likewise separates requirement clarification and implementation planning across bug fixes and feature additions, finding substantial failures in recovering implicit requirements before implementation. citeturn23view2

I did **not** find a primary study in this search that establishes a standard metric specifically for “the gold artifact is newly created and absent from the base snapshot.” So the following is a recommended experimental treatment, not a literature-established standard:

For pre-existing-file tasks, score:

```text
gold edited file in candidate top K
```

For creation tasks, score:

```text
correct destination directory discovered
+
relevant convention/template/sibling artifacts inspected
```

For example, a task requiring a new GitHub workflow might legitimately localize:

```text
.github/workflows/
pyproject.toml
release configuration
existing neighboring workflow files
project packaging docs/config
```

even though the eventual `new-workflow.yml` cannot possibly appear in base-snapshot retrieval.

E11 can include a minimal field:

```text
edit_mode = existing | creation | uncertain
```

but I would **not** give that branch elaborate task-specific rules. Detecting “release automation” and hard-coding `.github/workflows` would merely move the benchmaxxing goblin upstairs.

The generic rule is sufficient:

> When creation is plausible, localize repository conventions and the destination neighborhood rather than insisting on an existing target file.

## Qualification design and recommendation

The research suggests a very specific sequence.

### Research pass first

Use **already-consumed B00 trajectories** and answer:

1. How often did successful runs reach the gold file through a query composed only from issue terms?
2. How often was the decisive query enabled by a term first discovered in the repository?
3. Do successful runs consult the repository tree earlier or more effectively?
4. After a zero-result search, what do successes do that failures do not?
5. How much useless exploration occurs before first gold-file contact?
6. Which tasks are genuinely creation-mode rather than ordinary localization tasks?

Do not modify B00 during this phase.

### Freeze E11 only if the trajectories support it

The candidate should remain prompt-only and preserve B00's model, tools, sampling, limits, evaluator, and downstream diagnostic behavior.

The delta should amount to something like:

```text
Before editing, localize adaptively.

1. Extract explicit path/module, identifier/API, literal/error,
   and behavioral clues from the issue.

2. Inspect the repository file structure before committing to files.

3. Search explicit high-information clues first.

4. When repository search/read results expose exact identifiers,
   paths, imports, constants, tests, or configuration names,
   use those repository-native terms to refine subsequent searches.

5. Track why each candidate file is plausible.

6. After a zero-hit query, change the evidence source rather than
   merely paraphrasing the same query.

7. Do not invent repository identifiers as though they had been observed.
```

No RepoNav scaffold. No graph tool. No additional subagent. No custom retrieval callback.

One spell at a time; the Order is annoyingly strict about reproducibility.

### Then run a fresh pre-gold file-localization screen

I would use a somewhat larger cohort than E10's six if your remaining development-task inventory permits it. The exact cohort size and gates should be frozen **before reference-patch inspection**; external benchmark percentages should not be reverse-engineered into a convenient passing threshold.

Compare at minimum:

```text
Control A: E10/static lexical file ranking
Control B: whatever file choices B00's current policy produces
Candidate: E11 repository-grounded reformulation
```

For existing-file tasks, report:

| Metric | Why it matters |
|---|---|
| Hit@1 | Whether localization is immediately useful |
| Hit@3 | Direct continuation of E10's failed gate |
| Hit@5 | Detect whether broader ranking helps |
| Incremental wins | Tasks E11 rescues |
| Regressions | Tasks E11 loses |
| First-gold search/read cost | Whether gains are affordable |
| Queries before gold | Search efficiency |
| Repo-derived winning queries | Whether the claimed mechanism actually caused the gain |

The research cautions against optimizing raw recall alone. SWE-Explore found context efficiency and early evidence coverage highly predictive of downstream repair, so an E11 that reaches 5/6 by spraying 100 files into context should not be declared victorious over a 4/6 system that reaches them cleanly. citeturn19view3

Creation-mode tasks should be reported separately rather than silently counted as impossible file-retrieval failures.

### The bar I would impose

I would not hot-run E11 merely because its aggregate Hit@3 is slightly larger.

It should show:

**material incremental file wins**, not reshuffling;

**few or no regressions**;

**evidence that repository-derived reformulation caused those wins**;

**reasonable search/read overhead**;

and **cross-repository recurrence**.

Only after that evidence exists should you reapply the unchanged 25-point rubric.

At present, E11 cannot honestly satisfy your hot-run rule because its **Direct Evidence** dimension has not been established locally. The literature can strengthen independent corroboration and risk/value; it cannot manufacture the missing local evidence.

That is precisely what the frozen gate is for.

## Bottom line

E07 established that the official graph is useful **after** an exact repository symbol is known.

E10 established that same-file structural scaffolding is useful **after** the correct file has been reached.

Both failures are pointing in the same direction:

```text
              THE UNSOLVED PART
                     ↓
issue ─────────► correct file ─► correct symbol ─► diagnosis ─► patch
                     ↑                ↑
                E10 fails       graph becomes useful
                before here       around here
```

The best-supported new hypothesis is therefore upstream:

> **B00's valuable localization behavior may not be “better lexical search”; it may be iterative translation from issue vocabulary into repository vocabulary.**

That hypothesis aligns with four independent research threads:

Agentless shows that repository structure plus issue reasoning is a strong file-localization signal and complements content retrieval. citeturn18view0turn18view1

Structured query-reformulation experiments show that filenames, identifiers, snippets, errors, and other code signals materially outperform generic explanation-only rewriting. citeturn18view4turn19view0

CORE-Bench shows realistic issue-to-edit localization is substantially harder than conventional code search and characterizes successful agent retrieval as iterative, repository-state-aware exploration. citeturn23view0

SWE-Explore shows that the evidence actually visited by successful coding trajectories is a meaningful supervision signal and that exploration quality predicts downstream repair. citeturn17view3turn19view3

So the immediate next move should **not** be another candidate run.

It should be a **B00 localization trajectory autopsy**, using already-spent tasks, focused on query provenance and first-gold-file contact.

If that audit confirms that B00 successes repeatedly follow:

```text
weak issue clue
→ repository evidence
→ exact native identifier/path
→ refined search
→ correct file
```

then freeze **E11: Repository-Grounded Query Reformulation** and test exactly that mechanism on a fresh, sealed cohort.

If the audit does **not** show that pattern, reject E11 before it exists.

That would be a rather satisfying outcome either way: instead of asking *“what prompt tweak might score better?”*, you would be asking the much more dangerous and useful question:

> **“What observable search behavior distinguishes our actual successes from our actual failures?”**

That is no longer benchmark maxxing in ceremonial robes. That is mechanism discovery.
