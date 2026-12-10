# R11: why ext-budgetaware-v2 fails under hosted pressure, and what could move it (2026-10-18)

CPU-only trace analysis. There was no inference, GPU use, upload or publishing.

**What was used:** our agents' traces (messages, tool calls, and tool outputs, including tests the agent ran itself), per-run `resolved` flags, our agents' own final patches (file names only), timings, and the issue text inside task prompts.

**What was not opened:**
- hidden tests and the verification `test_output_tail` field;
- gold or reference patches, `fastapi_14482`, and holdout content.

**One disclosure.** Old summaries (`cpu-control-return`, `heldout-dryrun`) contain `gold`/`empty` control rows. My first pass of the "files edited by a resolved run" proxy swept up their file names programmatically. I caught this and purged them; no gold patch content was displayed or used. All numbers below exclude gold/empty rows.

Scripts are in the session scratchpad (`extract.py`, `classify.py`, `capacct.py`, `seq.py`, `show.py`), not in the repo.

## Data

| Set | Bundles | Runs (resolved) | Pressure | Traces |
|---|---|---|---|---|
| V2H `20261017/full54-v2fast6-vs-v2-hostedcap` | v2, v2-fast6 | 108 (19) | time_scale 0.61 (4.88 / 3.66 min) | yes |
| V2S `20261017/screen-notes-think` (swing20) | v2, v2-rep, v2-notes, v2-think2048 | 80 (27) | 0.61 hosted-cap equivalent (6.34 min nominal at 4-arm load) | yes |
| GA / GB `lora-rft-20261016/gen-a, gen-b` | v5l-a / v5l-b (budget-fit lineage, g4-edit + verify-fix skills) | 404 (119) | time_scale 1.6 (12.8 min) | yes |
| `20261018/full54-v5lrft-vs-v5l-hostedcap-r2` | v5l ± adapter | summary only (3 files) | – | **no traces** |

- The `20261017/full54-v5lrft-vs-v5l-hostedcap` directory actually holds the v2-12b screen. It is excluded here.
- "v2 family" means the 188 V2H+V2S runs, of which **142 are unresolved**.
- **Task solvability.** For each task I counted solves across every non-gold run we have ever logged (29-42 attempts per task on the 54-task set). **28 of the 54 tasks have never been solved by any of our bundles.** I call the other 26 "solvable".
- **Location proxy.** "Right file" means the patch touches a file that some resolved run of ours (never gold) edited for the same task. It is undefined on never-solved tasks.

## 1. Failure taxonomy

The buckets are mutually exclusive. They are assigned mechanically in this order:
1. No source edit:
   - ≥2 failed edit attempts → **f**
   - cap hit and ≥3 post-compaction re-reads of regions already read → **g**
   - cap hit otherwise → **d-noedit**
   - no cap → **e**
2. Edited, but the cap hit while the last edit was within the last 4 calls (or the first edit within the last 6) → **d-midfix**, suffixed with the location:
   - (b) right file
   - (a) wrong file
   - (u) unknown location
3. Edited, not mid-fix:
   - right file → **b**
   - wrong file → **a**
   - never-solved task → **u** (location unknowable)
4. **h** and **c** come from manual reading only, because the mechanical signals are too weak (see below).

I read 19 traces in full. I also read compact action strings for all 94 v2-arm runs and 30 RFT runs.

| Bucket | v2 family (n=142) | of which on solvable tasks | V2H only (n=89) | v2 arm only (n=67) | RFT pool (n=285, lavish time) |
|---|---|---|---|---|---|
| **d-noedit**: cap hit before any source edit | 48 (34%) | 36 | 25 (28%) | 24 (36%) | 41 (14%) |
| **g**: no edit, ≥3 post-compaction re-reads | 29 (20%) | 21 | 16 (18%) | 12 (18%) | 27 (9%) |
| d-midfix(u): cap mid-fix, never-solved task | 19 (13%) | 0 | 19 (21%) | 10 (15%) | 51 (18%) |
| u: edited and submitted, never-solved task | 15 (11%) | 0 | 15 (17%) | 9 (13%) | 142 (50%) |
| **b**: right file, wrong or incomplete fix | 13 (9%) | 13 | 5 (6%) | 4 (6%) | 15 (5%) |
| **d-midfix(b)**: right file, cap mid-fix | 12 (8%) | 12 | 4 (4%) | 6 (9%) | 4 (1%) |
| a / d-midfix(a): wrong file | 3 (2%) | 3 | 2 (2%) | 2 (3%) | 0 |
| f: edit-tool failure loop | 3 (2%) | 1 | 3 (3%) | 0 | 3 (1%) |
| e: no edit, no cap / edits reverted | 0 | – | 0 | 0 | 2 (1%) |
| c: broke syntax or imports in the final tree | 0 confirmed | | | | |
| i: infra | 0 (all 632 runs `SUCCESS`) | | | | |
| h: misread spec (manual, a subset of b) | ~3 of 13 b in the sample | | | | |

### Headline

**Under hosted pressure, v2 mostly fails by never editing.**
- d-noedit + g = **77 of 142 (54%)** v2-family failures. 57 of them are on tasks that our agents do solve elsewhere.
- In 72% of failed runs on the 13 tasks v2 solves only sometimes, there was no edit at all.
- **131 of 142 failures hit a cap**: 80 time, 51 calls.

**The cross-check matters.** The same lineage with 2.6× more time per call (the RFT pool) almost never fails this way on solvable tasks: 6 of 285. There, failures are mostly u and d-midfix(u), i.e. hard tasks with a plausible but wrong fix. So no-edit is a time and call-budget phenomenon, not a model-competence ceiling.

**No-edit rate on solvable tasks tracks score across arms:**

| Arm | Runs on solvable tasks | No-edit | Resolved |
|---|---|---|---|
| v2 | 46 | 37% | 21 |
| think2048 | 20 | 35% | 7 |
| v2-rep | 20 | 50% | 6 |
| fast6 | 26 | 50% | 7 |
| notes | 20 | 55% | 5 |

This is a far less noisy screen metric than solves.

### Examples, by bucket

**d-noedit, search/read ping-pong to the call cap** (53 of the 77 no-edit runs):
- **V2H v2 pvlib_1165** (`SRRSRRRSRSRRRRS…`)
  - 26 calls of grep-then-read through `modelchain.py`, in 2-40-line windows.
  - Compaction at call 18. The edit was composed at call 29 and refused with `BudgetExceeded`, so the patch is empty.
- **V2H v2 pydicom_965**
  - grep/read pairs through filereader → dataset → dataelem.
  - Found `DataElement_from_raw` at call 25. The edit to `dataelem.py` (the file every solving run edits) was refused at call 29.

**d-noedit, prototyping instead of editing, to the time cap** (24 runs, 19 of them time-capped):
- **V2H v2 pvlib_1606**
  - Only 10 calls. Three `python -c` prototypes of a fixed `_golden_sect_DataFrame`, with ~2k-token thoughts each, and no edit to `tools.py` when the timer hit at 298 s.
  - Every v2 run that edited this task solved it (4/4).
- **V2S v2 pvlib_1707**: ran the repro, then a 4.1k-token thought plus numpy experiments, then the time cap at 386 s with `iam.py` untouched. Solved 2 of 3 times when edited.

**g, context loss after compaction:**
- **V2H v2 sqlfluff_2998**: after the compaction at call 17 it re-ran its own calls 0-6 almost verbatim (`class Rule_L027`, `L027.py`, `def qualification`, `dialect_ansi.py:730-750`). It ran out on a read.
- **v2-fast6 pvlib_1165** re-read 6 regions after compaction.
- This fits the harness: the ADK summariser only sees `part.text`, so tool outputs are dropped.

**d-midfix(b):**
- **V2S v2 sqlfluff_2573**: located `paths_from_path` in `linter.py`. Calls 12-15 carried 1-2k-token thoughts. It added `import itertools` at call 16, and the timer hit before the real change.
- **V2H v2 pydicom_1033**: the first edit, after a 4.2k-token thought (~110 s), landed at call 22. The time cap hit while it was reading `jsonrep.py`.

**b (and h):**
- **V2H v2 marshmallow_1702**: added a `metadata=` argument, but not the deprecation path the RFC describes. Its own test passed. All 6 edited v2-family runs fail this task: consistent misreading of the spec, so **h**.
- **V2H v2 pydicom_800**: rewrote `generate_uid` around `uuid`. Its own pytest passed; the hidden tests did not (3 of 6 edited runs solve it).

**a:** **sqlfluff_5206** (3 runs). The issue's traceback points into `core/parser/segments/base.py`, where the solving runs edit. All three runs patched the `dialect_ansi` grammar instead: a symptom fix at a different layer.

**u:**
- **V2H v2 pydicom_901**: removed the logging handler in `config.py`, its own checks passed, and it submitted at 122 s with 15 calls unused.
- **sqlfluff_4041**: dedup in `linter.py`, submitted at 185 s.
- Neither task has ever been solved by us.

**f:** **v2-fast6 marshmallow_1524**: 10 consecutive `edit_file` calls arrived without `old_string` on a backslash- and `$`-heavy regex edit. That is the parser-side argument drop. Then a shell quoting failure, then a `write_file` script, then the time cap.

**c:** a SyntaxError or IndentationError appeared mid-run in 6 runs, and all of them were repaired before the end. None was confirmed in a final tree.

## 2. What distinguishes resolved runs (v2 family)

| | Resolved (46) | Unresolved on solvable tasks (86) |
|---|---|---|
| Calls (median) | 22 | 28 |
| Reads / searches (median) | 7.5 / 5 | 12 / 8.5 |
| First source edit, call index (median) | 11.5 (at ~160 s) | 19.5 when any (~227 s); most never |
| Edited by call 8 / 10 / 12 / 16 | 24 / 39 / 50 / 63% | 3 / 6 / 6 / 9% |
| First touched the right file (median call) | 0 | 1 |
| Ran a test after editing | 37% | 9% |
| Ran a `python -c` repro | 67% | 77% |
| Completion tokens (median) | 6.7k | 8.6k |
| Compactions (mean) | 0.93 | 1.13 |
| Hit time cap / call cap | 0 / 17 | – |

- **Within the 13 mixed tasks:** P(resolved | edit before call 12) = 11/16 (69%), against 23/58 (40%) otherwise.
- **Failing runs find the right file as early as winners do (call ~1).** They then spend 20 calls reading it in slices, or simulating the fix.
- **A reproduction is not the discriminator.** Both groups reproduce. Testing after the edit is a consequence of having edited in time.
- **No resolved run ever hit the time cap.** 17 of 46 resolved runs used all 28 calls, so the call cap also binds on wins.

## 3. Near misses (repair-loop candidates)

- **Final diff on the right file:**
  - b 13 + d-midfix(b) 12 = **25 of 142** v2-family failures, i.e. 6 v2-arm runs plus 4 b-runs out of 67.
  - Of the 13 b-runs, only **3** had the agent's own test failing after its last edit (all on marshmallow_1702), 4 had their own test passing, and the rest ran no test.
  - **A verify-and-repair loop has little to work with.** The agent's own checks mostly pass on wrong fixes, and the mid-fix runs need time, not a reviewer.
- **Composed but never applied:**
  - **37 runs** sent an `edit_file` that the budget refused.
  - In **24** of them, `old_string` appears verbatim (whitespace-normalised) in file text the agent had already seen, so it would have applied.
  - **16** of those 24 target a file that our solving runs edit.
  - These are the cheapest flips available: the fix was written, and it arrived 1-2 calls too late.
- **Never-solved tasks with an edit and a passing own check:** 6 runs (u). Their location cannot be judged without hidden data.

## 4. Time under hosted pressure

- **131 of 142 failures end on a cap.**
  - Of the **51 that had edited**, 92% were still productive (editing, testing, or running their check) in their last 5 calls.
  - Of the **80 that had not edited**, only 36% were doing anything other than reading or searching in their last 5 calls, and that was mostly `python -c` prototyping. **29 of the 80 were visibly looping** (≥3 re-reads after compaction).
- **The two caps fail differently:**

  | No-edit failures | Runs | Calls (mean) | ≥1500-token turns per run | Reads + searches | Pattern |
  |---|---|---|---|---|---|
  | Time-capped | 49 | 20.7 | 1.16 | 17 | Big thoughts and prototypes |
  | Call-capped | 31 | 29.4 | 0.71 | 25.4 | Search/read ping-pong |

- **Turns of ≥1000 tokens take 40% of the wall time in no-edit failures**, against 30% in resolved runs.
- **52% of the v2 wall time** (V2H v2 arm, 13.6 ks) goes to the 28 never-solved tasks: 252 s/task against 217 s for solved tasks. These tasks are indistinguishable from the solvable failures until the cap.

## 5. Structural ideas, ranked

Gains are per 54-task bench at 0.61, measured against v2's 12. The base is "per v2 run, 9 no-edit failures on solvable tasks". Converting all 9 to an edit is worth ≤4.0 solves, using P(res | edited) per task, which is optimistic because of selection. So **+2-3 is a realistic ceiling for any single fix**, and ≥3 needs ideas 1-3 together.

**Parser-safety rule for every change:** prose or a single string-valued command only, with no list-shaped or JSON example arguments.

Ideas, ranked:

1. **Edit-in-place hypothesis protocol**
   - Attacks: d-noedit (prototype type, 24) and the time-capped no-edit runs (49).
   - Expected gain: +1 to +2.
   - Cost: none; saves time (removes 2-4k-token simulation turns).
   - What it is:
     - "Never simulate a fix in `python -c`. Apply it with edit_file as soon as you can name the function, then rerun the issue snippet. Use `git checkout -- <file>` if wrong."
     - An unedited tree scores 0, so a hypothesis edit is weakly dominant.
     - Fold in: heredoc-first edits for strings with backslashes or `$` (f bucket).
   - Risks: v2 already says "edit by call 12", and only 6% of failing runs comply, so prompt compliance is the risk. More wrong-but-harmless edits on hopeless tasks.
   - Cheapest decisive test: swing20 paired against v2. **Primary metric: the no-edit rate on solvable tasks** (v2 37-50%). Secondary: time-capped no-edit count. A drop to ≤20% with flat P(res | edited) is decisive even when solves are noisy.

2. **One-call symbol view** (merge search and read)
   - Attacks: call-capped d-noedit and g (31 runs of S/R ping-pong; 12 reads + 8.5 searches in failures).
   - Expected gain: +1 to +2.
   - Cost: fewer calls (~8 per failing run); observations get bigger (cap them at ~120 lines).
   - What it is: the prompt supplies a short `python3 -c` `ast` one-liner (or `grep -n -A40 'def NAME'`) that prints a whole def or class by name in one call. It replaces grep-for-line-number followed by `sed -n`.
   - Risks:
     - Copy typos and quoting errors (seen in f).
     - Earlier compaction (14,336-token threshold).
     - It conflicts with the earlier "token diet" idea. The evidence says calls bind, not tokens.
   - Cheapest decisive test: same swing20 pair. Metrics: reads + searches before the first edit, the call-capped no-edit count, and min/task.

3. **Two-phase SequentialAgent**
   - Attacks: d-noedit and g together (77 runs, 54%).
   - Expected gain: +1.5 to +3, with high variance.
   - Cost: one extra handoff turn plus a second instruction prefill (~5-10 s); thinking can be set per phase to cut time.
   - What it is:
     - **Scout:** run_command and read_file only, so it cannot edit. Its output is an EDIT PLAN (file, exact old lines, new lines) via `output_key=plan`. Thinking 1024-2048.
     - **Fixer:** `include_contents: none`, with `{plan}` and `{problem_description}` in its instruction, edit tools plus run_command and submit. Thinking 4096. It applies the plan first.
     - The handoff artifact is compaction-proof by construction.
   - Risks:
     - The scout can still burn all 28 calls, which leaves zero (today's failure anyway).
     - Sequential is unproven on the hosted scorer.
     - A nudge may restart the sequence (code inference).
     - Late-editing winners (50% of wins edit after call 12) may lose.
   - Cheapest decisive test:
     1. CPU: compile the bundle with the adk_submission 0.2.13 compiler.
     2. swing20 paired against v2, on the no-edit rate and solves.
     3. One hosted learning upload only if it wins, by owner decision.

4. **Budget-tail reserve**
   - Attacks: refused edits (37 runs; 24 would apply; 16 on a solving file).
   - Expected gain: +0.5 to +1.5.
   - Cost: either +2 calls (+2-3% time), or 0 for the prompt-only variant.
   - What it is:
     - **(a)** Zero cost: "Treat `Only 4 tool call(s) remaining` as the edit deadline. If you have not edited, your next call is edit_file."
     - **(b)** `max_tool_calls: 30` paired with `thinking_budget: 2048` to stay time-neutral (think2048 measured −4% min/task).
   - Risks: (b) touches the hosted 12 h margin, where v5l at +6% timed out. Extra calls may feed the ping-pong rather than the edit.
   - Cheapest decisive test: (a) rides along with idea 1. For (b), check min/task ≤ v2 on the same swing20 before anything else.

5. **Per-phase thinking budget** (explore low, edit high; only possible through idea 3's agents)
   - Attacks: time-capped runs (49 no-edit plus mid-fix; 40% of their time is in ≥1000-token turns).
   - Expected gain: 0 to +1.
   - Cost: saves time.
   - Risks: think2048 overall was net −2 (noise), nothoughts was worse, and fast6 was −5 (cap-confounded).
   - Cheapest decisive test: only as part of idea 3; not worth its own arm.

6. **Skill-based deterministic locator** (call 1: symbol card plus test paths)
   - Attacks: the same runs as idea 2.
   - Expected gain: +1 to +2, if skills work hosted.
   - Cost: 1 call; output is uncapped.
   - What it is: as idea 2 with no model typing.
   - Risks:
     - The 10-18 forum report of skills scoring 0.00.
     - Our only skill bundles (v5l, verifyskill4) timed out hosted, so we have no proof skills function there.
     - Skill names must be kebab-case, scripts `.py` only, and it cannot run before turn 1.
   - Cheapest decisive test: only after idea 2 shows the mechanism. Needs one hosted learning upload, by owner decision.

7. **Early exit on hopeless tasks** to bank global time
   - Attacks: the 52% of wall spent on never-solved tasks.
   - Expected gain: 0 to +1.
   - Cost: saves time.
   - What it is: "If the faulty function is not identified by call 14, make a best-guess edit and submit." The banked time could fund idea 4(b) or a longer cap.
   - Risks: hopeless and solvable failures look identical until the cap, and 17 of 46 wins used all 28 calls.
   - Cheapest decisive test: only as a time donor; measure min/task.

8. **Verify-and-repair loop** after the edit
   - Attacks: b and h (25 near misses).
   - Expected gain: about 0 to +0.5.
   - Cost: +2-4 calls and +30-60 s.
   - Risks: only 3-4 runs had a failing own test to react to. Time is the scarce input.
   - Recommendation: **not recommended now.**

Ideas tried and rejected earlier remain rejected. Compaction notes in context (`v2-notes`) went 5/20, net −4 and slower, with no-edit at 55% (the worst arm). A notes file in `/tmp` would cost calls to write and re-read; idea 3's `output_key` gives the same memory for free.

**Suggested screen:** one swing20 pair, v2 against v2 + ideas 1+2+4(a), which are all prompt-level and parser-safe, judged on the no-edit rate on solvable tasks first and solves second. If the mechanism moves, build idea 3 as the structural version, with per-phase thinking (idea 5).

## 6. What a submission controls on the hosted harness

Read from adk_submission 0.2.13 and swegemma 0.2.11. The hosted `inference.py` is not available locally, so its parts come from `official/competition/HARNESS_README.md` only.

**Controllable:**
- **Agent tree:** `agent_class` LlmAgent / SequentialAgent / LoopAgent, plus ParallelAgent (staff say parallel is unsupported).
  - `sub_agents`
  - AgentTool tools (`{agent_tool: {config_path}}`)
  - per-agent tool lists, `instruction`, `output_key`
  - `include_contents: none`
  - per-agent `generate_content_config`
  - per-agent `adapter` (LoRA)
- **Prompt placeholders:** `{problem_description}`, `{hints?}` and any `output_key` can be referenced in `instruction`.
- **Sampling:** temperature, top_p, top_k, max_output_tokens, stop_sequences, penalties, seed, `thinking_config` (budget, include_thoughts, level).
- **eval_config:** `timeout_seconds`, `max_tool_calls`, `max_time_minutes`, `max_turns`.
- **Skills:** `skills/<kebab-name>/SKILL.md` plus `.py` scripts. Each `run_skill_script` is one counted call, runs inside the task container, and its output is uncapped. It is the only way bundle code or files reach the sandbox.

**Not controllable:**
- **Callbacks:** `before_/after_model_callbacks` and `before_/after_tool_callbacks` parse but are inert, because no callback registry is passed. So there is no hard read cap, no call reservation and no text injection.
- **No custom tools, code executor or planner.** No bundle Python is imported.
- **No per-agent call budgets.**
- **Compaction and summariser:** README values are threshold 14,336 tokens, interval 5, retention 5. The summariser sees only text parts, so tool outputs are lost.
- **The task prompt template.** Only the budget numbers it shows, and the tool lines it lists, follow the bundle.
- **Nudges, output truncation** (run_command 5,000 chars per stream, read_file 150 lines / 10,000 chars), and anything that runs before the first model turn.

**Budget mechanics worth exploiting:**
- `submit_patch` and `get_status` are not counted, and `submit_patch` still works after the call budget is gone.
- Refused calls still cost an LLM turn and wall time.
- The budget warning appears only with ≤10 calls left, and only on counted calls.
- **On timeout or exhaustion the fallback diff includes untracked files.** Scratch files such as `repro.py` and `fix_regex.py` land in the graded patch, and they appear in several of our patches, so delete them before the end.

## Caveats

- The location proxy relies on our own past solves. On the 28 never-solved tasks, a and b cannot be told apart, so u and d-midfix(u) stay unresolved as a category.
- P(res | edited) per task is optimistic, because runs that edit early are the ones that understood the issue. Read the expected gains as upper-leaning.
- V2S is a selected swing subset at 4-arm load. V2H is the cleaner pressure model.
- There are no traces for the 10-18 v5l ± adapter run, so the adapter is not covered here.
- The denominators are small. A swing20 screen moves by ±3 on its own, which is why the screen is judged on the no-edit rate first and solves second.
