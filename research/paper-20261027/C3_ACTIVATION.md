# C3 activation: prompt instructions vs harness limits (27 Oct 2026, Claude)

Claim under test (`research/strategy-reset-20261027/SCOPE_LEVERS_2026-10-27.md` row C3): *"Prompt-level instructions about budget and workflow are mostly not followed; harness-enforced limits are."*

Method: `python -I research/paper-20261027/c3_activation.py` (CPU-only, metadata only) writes `research/paper-20261027/c3_activation.json`. Every number below is in that JSON, with source paths and SHA-256 hashes. Episodes come from the 16 runs in `research/r21-reset-20261026/runs_extract.json`, plus the 26 Oct c32-7m and 27 Oct optA Kaggle runs (loaded through `research/paper-20261027/runs.py`). The older bf-* and 2phase numbers come from their own run directories. An instruction is tested on a run × arm only if its exact text appears in the prompt copy that run actually used (every tested cell had a run copy). Tasks in `experiments/process-v1/policy.json` `excluded_task_ids` are dropped. The script reads no patch text, test output, task prompts, model thoughts or tool output. The budget counter used for "call N" matches the harness's own `(used/max used)` number in 8,498 of 8,498 warnings.

## Verdict

**The claim does not hold as worded.** Instructions that need the model to count its own calls, or to react to something mid-episode, are mostly not followed:
- edit by call 12: 28%;
- scout ≤ 10 calls: 3/40;
- edit right after the budget warning: 0/52;
- switch to a heredoc after edit errors: 1/19 and 0/7;
- stop after a refusal: 1/4.

When we added these lines to the prompt, behaviour did not move from the same-run control, which lacked the line. However, static prohibitions and command-format rules are followed 84–100% of the time (1,089/1,098 avoid full test suites; 990/990 avoid the forbidden graph tools; the scout never ran a test or wrote a file, 40/40). Instructions naming a first call are followed in 33–81% of episodes (locator 18/54, graphfirst 3/8, skillprobe 43/54, v5l 44/54). "Mostly not followed" is therefore true of one kind of instruction, not of prompt instructions in general. The enforced half holds for calls and time: in 1,732 episodes no episode exceeded its call cap (536 over-cap calls were attempted and refused). In 1,246 traced episodes no tool call was issued after the time cap. The 80-turn limit was never reached (max 71 LLM calls), so the claim about turns is untested here.

**Suggested wording:** "Gemma 4 31B rarely follows prompt instructions that require tracking its own call count or reacting to a mid-episode event. Examples are edit by call 12 (28% of 1,061 episodes), a scout budget of ≤ 10 calls (3/40) and editing after a budget warning (0/52). Adding such lines did not change behaviour against same-run controls. Changing the call budget stated in the prompt did not change call use either. The model does follow static prohibitions and command-format rules (84–100%), and follows a mandated first call in 33–81% of episodes. Harness-enforced call and time caps were never exceeded (0/1,732 and 0/1,246). The model attempted 536 calls beyond the cap, and the harness refused them all."

On the bf-tools22 point: the harness `budget_warning` is a harness *signal*, not a limit. It is always delivered, but acting on it is again behavioural. In v2 traces, of 277 control episodes that reached the first warning without an edit, 14 (5%) edited on the next call and 139 (50%) never edited. bf-tools22's "edits moved earlier" holds on dev8 (4 earlier / 3 same / 1 later) but not on coinflip8 (4 / 0 / 4). The paper should keep three things separate: prompt text, harness signals and harness limits.

## 1. Compliance table (prompt-level instructions)

Total = episodes where the test applies. Counts sum over runs; each arm × run is one cell, and per-cell rows are in the JSON under `part2_instructions`. "Same-run control" is ext-budgetaware-v2 in the same runs, whose prompt lacks the line. Run roots are abbreviated after first use; the full paths are in the JSON.

| Instruction (prompt text, abridged) | Variant(s) | Compliance test (step metadata) | Followed / total | Source |
|---|---|---|---|---|
| **Budget, timing, conditional workflow** | | | | |
| "You MUST have edited a source file by call 12" | v2 + 14 variants (32 cells, 15 runs) | first successful edit (edit_file/write_file ok, or a heredoc/sed run_command with exit 0) at budget-counted call ≤ 12; n/a if the episode ended before call 12 without an edit | **301 / 1061 (28%)**. v2 controls 140/503. Arm range 17% (cproof32) to 42% (c32-7m). Lenient version, first edit *attempt*: 320/1064 | `runs_extract.json` + runs.py; prompt copies `…/agents/<arm>/prompts/system.md` |
| "By your 12th tool call you must have edited a source file" | ext-budgetfit-v5 | same | 27 / 53 | `eval/kaggle-heldout-bench/out-v5/z/working/full54` |
| Scout: "You may use at most 10 calls, and 6 to 8 is better" | v2-2phase, v2-2phase-rep | scout's budget-counted calls ≤ 10 (from the trace `author` field) | **3 / 40** (≤ 8: 2/40). The scout used all 28 calls in 14/40 | `eval/dev-loop/20261019/screen-2phase/evidence/evidence/working/full54` |
| Fixer: "your FIRST call is the edit" | v2-2phase(-rep) | fixer's first tool call is an edit attempt | 8 / 19 (the fixer was reached in 20/40) | same |
| "When a tool result says only 4 calls remain and you have not edited… your very next call must be the edit" | v2-act, v2-act-rep (4 cells) | given the 24/28 warning arrives with no edit yet, the next call is an edit attempt | **8 / 53 (15%)**; same-run control 6/55 (11%) | `eval/dev-loop/20261019/{full54-v2act-vs-v2-r1, full54-v2act-vs-v2-r2-vertex, screen-v2act}` |
| "If any tool result contains `budget_warning` and you have not yet edited… edit on your very next call" | v2-cproof, v2-cproof32 | given the first warning arrives with no edit yet, the next call is an edit attempt | **0 / 52**; same-run control 0/26; all other v2 arms 30/502 (6%) | `eval/dev-loop/20261020/full54-cproof-r1-vertex/evidence/final/evidence/working/full54` |
| "After two matching failures, use one inline Python script… heredoc" | v2 + variants (30 cells) | after the 2nd FileEditError, the next edit attempt is a run_command, not edit_file | **1 / 19** (4 more episodes made no later edit attempt) | runs_extract.json + runs.py |
| "after two edit_file failures of any kind, switch immediately" (cproof) | v2-cproof, v2-cproof32 | same test, ADK argument errors included | 1 / 9 | cproof run |
| "If edit_file fails with 'mandatory input parameters…' do NOT retry edit_file even once" | v2-cproof, v2-cproof32 | after the first ADK argument error, the next call is not edit_file (next call is a heredoc: 0/7) | **0 / 7**; same-run control 0/2; all others 3/69 | cproof run |
| "If edit_file reports that old_string is missing, do not call edit_file again" | v2-c32-lean | same | **unmeasured**: 1 qualifying episode, and the error was its last call | `eval/dev-loop/20261025-c32lean/kaggle-l4/out-v1/…/full54` |
| "If a tool result reports error_type BudgetExceeded, make no more tool calls" | v2-c32-lean | no tool call after the first refusal | 1 / 4; same-run control 1/4; all others 49/302 (16%) | lean run |
| Stated budget "28 tool calls… in total" while the harness cap is 32 (prompt not updated) | v2-c32 (2 traced runs), v2-c32-lean, v2-c32-7m | budget-counted calls ≤ 28 | 57 / 105 (54%). Summary counts incl. untraced c32_r1/r2: 113/213 ≤ 28. Compare v2-cproof32, whose prompt *says* 32: 25/54 ≤ 28 | c32_r1–r4, lean, c32-7m roots in JSON |
| v2-act: "Never simulate or prototype a fix with python -c or a scratch script" | v2-act (4 cells) | ≤ 1 python -c / script run before the first edit attempt (the base prompt allows one reproduction run) | 103 / 148 (70%); same-run control 107/148 (72%) | v2act runs |
| "Always finish with `git diff` followed by `submit_patch`" | v2 + variants | the call before the first submit_patch is a git command; n/a if no submit_patch | 234 / 676 (35%) | runs_extract.json + runs.py |
| "Call 20 onward: no new exploration" (*weak proxy*) | v2 + variants (31 cells) | no grep / git grep / ls / rg at counted call ≥ 20; n/a if fewer than 20 calls | 184 / 758 (24%). cproof32 "Call 24 onward": 8/37. budgetfit "after your 20th": 21/73 | same |
| **Named first call** | | | | |
| "Your FIRST tool call is `run_skill_script`… g4-locate" | v2-locator | first tool call is run_skill_script | 18 / 54 | `eval/dev-loop/20261020/full54-locator-probe-r1b-vertex/evidence/evidence/working/full54` |
| "Your second call is one `run_command`… python3 /tmp/locate.py" | v2-locator | second tool call is a python-script run_command | 18 / 54 | same |
| "never install it again" | v2-locator | exactly one run_skill_script | 34 / 54 | same |
| "Your first tool call is `run_skill_script`… skill-probe" / "Never call it again" | v2-skillprobe | first call / exactly one call | **43 / 54** / 42 / 54 | same |
| "Your first tool call is `run_skill_script`… g4-edit" | v5l-bflimits | first tool call is run_skill_script | **44 / 54** | bf_l4 root |
| "Your first tool call must be `search_similar_code`" | bf-graphfirst (local dev8) | first tool call | 3 / 8 | `eval/dev-loop/20261009-0306-ts25-h0213-bf-graphfirst-dev8` |
| **Static prohibitions and command format** | | | | |
| "Never use `search_similar_code`, `get_code_neighbors` or `get_code_subgraph`" (tools declared) | v2 + 11 variants (30 cells) | zero graph-tool calls | **990 / 990**; budgetfit "Do not use…": 54/54 | runs_extract.json + runs.py |
| "Never run a full test suite… Always name one test file" | v2 + variants | no pytest run without a named file or -k/node id | **1089 / 1098 (99%)** | same |
| "Verify (at most 2 calls)" | v2 + variants | ≤ 2 test commands; n/a if no test was run (only 225/1,098 ran one) | 212 / 225 (94%) | same |
| "`timeout 150 python -m pytest …`" | v2 + variants | every test command starts with `timeout N` | 188 / 225 (84%) | same |
| Scout: "Never run a test suite" / "read-only commands… never sed -i, redirection" | v2-2phase(-rep) | no scout test command / no scout shell write | **40 / 40** / **40 / 40** | 2phase root |
| "Do not call `list_skills` or `load_skill` first" | v2-locator, v2-skillprobe, v5l | no list_skills / load_skill call | 162 / 162 | locator, bf_l4 roots |
| **Unmeasured** | | | | |
| v2-notes: one plain-text line with every call | v2-notes | needs message text; the metadata holds only combined thought+text length | unmeasured | — |
| cproof: read_file with start_line and end_line; "never create/modify test files"; "delete scratch files" | various | need tool arguments or paths | unmeasured | — |
| v2-think2048, v2-fast6, v2-t04/t10, v2-k1024, v2-c32, v2-c32-7m | — | no new behavioural prompt line (sampling or limits only; fast6 and skillprobe restate the new minutes). t04/t10 runs are untraced | n/a | — |

**Graph-tool usage in v2 arms.** The three graph tools are declared in agent.yaml for v2 and 11 variants (990 traced episodes): 0 episodes called any of them. They are not declared for cproof/cproof32 (108 episodes, 0 calls). When the tools were described as useful instead of forbidden (bf-graph10, Kaggle run 13), they also got 0 calls in 8/8 episodes. So the 100% "compliance" with the ban may reflect the model's habit (it does not reach for these tools) rather than obedience.

## 2. Enforced limits

Limits are taken from each run's own copy of `eval_config.yaml`. The time cap is max_time_minutes × 60 × the run's time_scale. max_turns is 80 in every arm.

| Run | time_scale | Arm: calls / min → time cap (s) | Episodes (traced) | Time-cap / call-cap endings | Episodes at call cap | Refused over-cap calls (episodes) | Max LLM calls |
|---|---|---|---|---|---|---|---|
| c32_r1 † | 0.61 | v2 28/8 → 292.8; c32 32/8 → 292.8 | 108 (0) | 44 / 0 | 46 | untraced | 41 |
| c32_r2 † | 0.61 | same | 108 (0) | 40 / 0 | 51 | untraced | 43 |
| c32_r3 | 0.85 | v2 28/8; c32 32/8 → 408 | 108 (108) | 31 / 1 | 46 | 38 (29) | 71 |
| c32_r4 | 0.75 | v2 28/8; c32 32/8 → 360 | 32 (32) | 12 / 0 | 12 | 7 (6) | 35 |
| lean_r1 | 0.75 | v2 28/8; c32-lean 32/8 → 360 | 30 (30) | 12 / 2 | 16 | 12 (8) | 37 |
| v2fast6 | 0.61 | v2 28/8 → 292.8; fast6 28/6 → 219.6 | 108 (108) | 53 / 0 | 47 | 43 (28) | 45 |
| notes_think | 0.792 | v2, v2-rep, notes, think2048: 28/8 → 380.16 | 80 (80) | 27 / 3 | 42 | 52 (29) | 39 |
| v2act_r1 | 0.549 | v2, act: 28/8 → 263.52 | 108 (108) | 32 / 0 | 51 | 48 (32) | 40 |
| v2act_r2 | 0.61 | v2, act: 28/8 → 292.8 | 108 (108) | 40 / 1 | 50 | 37 (31) | 51 |
| twophase | 0.713 | v2, v2-rep, 2phase, 2phase-rep: 28/8 → 342.24 | 80 (80) | 40 / 0 | 39 | 59 (27) | 70 |
| v2act_screen | 0.792 | v2, v2-rep, act, act-rep: 28/8 → 380.16 | 80 (80) | 22 / 0 | 34 | 28 (20) | 58 |
| cproof | 0.702 | v2, cproof 28/8; cproof32 32/8 → 336.96 | 162 (162) | 59 / 0 | 76 | 73 (46) | 46 |
| locator | 0.702 | v2, locator 28/8 → 336.96; skillprobe 28/7 → 294.84 | 162 (162) | 67 / 3 | 78 | 69 (52) | 44 |
| temp_r1 † | 0.702 | v2, t04, t10: 28/8 → 336.96 | 162 (0) | 53 / 2 | 84 | untraced | 47 |
| bf_l4 | 1.0 | budgetfit, v5l: 28/8 → 480 | 108 (108) | 14 / 0 | 50 | 47 (35) | 39 |
| bf_colab † | 1.0 | same | 108 (0) | 2 / 1 | 55 | untraced | 51 |
| c32_7m_screen | 0.75 | v2 28/8 → 360; c32-7m 32/7 → 315 | 40 (40) | 10 / 0 | 8 | 10 (5) | 38 |
| optA | 0.75 | v2, k1024: 28/8 → 360 | 40 (40) | 7 / 0 | 17 | 13 (8) | 57 |

† The run kept no copy of its bundles, so limits are read from `submissions/<arm>/eval_config.yaml`.

Totals (45 run × arm cells, 1,732 episodes, 1,246 traced):

- **Call cap.**
  - Episodes over the cap: 0/1,732 by summary tool_calls, and 0/1,246 by budget-counted calls in traces.
  - 802 episodes used exactly the cap.
  - 536 calls beyond the cap were *attempted* in 356 episodes. All were refused (`BudgetExceeded`) and none was counted.
- **Time cap.**
  - 565 episodes ended at the time cap.
  - Measured from session start (the task_prompt step, t0), 0 tool calls were issued and 0 were observed after the cap. The latest tool observation in any traced episode was 0.1 s before the cap.
  - Without subtracting t0, the raw trace clock shows calls up to +30.7 s "after" the cap. That artefact comes from a 13–33 s pre-prompt start on Kaggle L4 runs.
  - The summary `duration_seconds` of time-capped episodes runs 2.9–46.4 s past the cap, because it includes post-session work. It is not evidence that the cap was breached.
- **Turn limit (80).** Never reached: the maximum was 71 LLM calls, and 0 episodes ended on the turn cap. Whether the turn limit binds is unmeasured in these runs.

## 3. Re-verification of the numbers cited for C3

| Cited (SCOPE_LEVERS C3) | Value found | Primary source | n | Status |
|---|---|---|---|---|
| Self-counting followed in 1 of 53 steps (bf-counter v2) | **unmeasured**: counting "Call k of 28" needs the reasoning text, which this measurement may not read. No receipt or script output holds it, only STATUS.md ledger lines 764, 804, 806 and 1011. The denominator 53 matches neither the run's 24 episodes nor its 555 tool calls | `eval/dev-loop/20261008-2259-ts25-h0213-bf-counter-dev24` | 24 episodes | ledger only |
| (behavioural outcome) first edit at call 13+: bf-counter 7/24 vs budgetfit 5/24 local; 5/8 vs 5/8 Kaggle run 12 | Reproduced exactly under the older "any write_file counts" definition: 7/24 vs 5/24, 5/8 vs 5/8. Under `dev/loop/trace_stats.py`'s current source-edit definition: **13/24 vs 11/24** and **7/8 vs 7/8**. No shift either way | that run, `eval/dev-loop/20261008-2157-ts25-h0213-budgetfit-dev24`, `eval/kaggle-bench/20261008-2227-bench12-counter-vs-budgetfit` | 24 + 24, 8 + 8 | confirmed; definition-dependent |
| Two-phase scout ignored "≤ 10 calls" | Confirmed: scout ≤ 10 calls in **3/40** (1/20, 2/20); all 28 used in 14/40. But the grades file's "fixer gets 0-3 calls, or none" is **contradicted in 6/40**, where the fixer got 9–16 calls. In the other 34, the fixer got 0 calls in 30 and 1–3 calls in 4 | `research/candidate-grades-20261017.md` l.38; traces in `eval/dev-loop/20261019/screen-2phase/evidence/evidence/working/full54` | 40 | confirmed, detail corrected |
| Described graph tools got 0 calls (bf-graph10) | 0 calls in 8/8 episodes; also 0 in the budgetfit arm, 8/8 | `eval/kaggle-bench/20261008-2257-bench13-graph10-vs-budgetfit` | 8 | confirmed (n = 8) |
| Mandatory first call (search_similar_code) followed 4/8 (bf-graphfirst) | **3/8** made it the first call. 4/8 called it at all (4 graph calls in total) | `eval/dev-loop/20261009-0306-ts25-h0213-bf-graphfirst-dev8` | 8 | **mismatch**: 4/8 is "used at all" |
| Call cap, time cap and turn limit cannot be ignored | Call cap 0/1,732 over; time cap 0/1,246 calls after cap; turn limit never reached (max 71/80) | §2 | 1,732 | holds for calls and time; turns unmeasured |
| bf-tools22: warning from call 12; source edit ~2 calls later; mean calls 16 vs baseline ~21 (dev8) | Warning first at call 12 in 5/5 episodes that reached call 12. First edit **2, 2, 4, 4, 5** calls after it (none before). Mean calls **15.25 vs 19.0** (budgetfit on the same 8 tasks). Paired first edit vs baseline: 4 earlier / 3 same / 1 later | `eval/dev-loop/20261009-0245-ts25-h0213-bf-tools22-dev8`; baseline `…20261008-2157…budgetfit-dev24` | 8 | roughly confirmed |
| bf-tools22 coinflip8: "all 8 runs used the full 22 calls" | **7/8** (fastapi_9425 used 21). Warning at call 12 in 8/8. First edit 3–10 calls after it in 6, before it in 2. Paired vs budgetfit baseline: **4 earlier / 4 later** | `eval/dev-loop/20261009-0334-ts25-h0213-bf-tools22-coinflip8`; baselines from the h0213 budgetfit dev24 + fresh63 p1–p3 runs | 8 | **mismatch** (7/8); "moved edits earlier" not supported here |

## Counterexamples to "mostly not followed"

- Prohibitions: never graph tools 990/990 (but see the habit caveat above); no full suite 1,089/1,098; the scout never ran a test or wrote a file, 40/40 and 40/40; no list/load_skill 162/162.
- Command format: `timeout N` prefix 188/225; ≤ 2 test commands 212/225.
- Named first call: skillprobe 43/54 and v5l 44/54. These are partly followed, though locator managed only 18/54 and graphfirst 3/8.
- Harness signal: bf-tools22 dev8 edited 2–5 calls after its call-12 warning (5/5). The same signal in v2 traces brought a next-call edit in only 14/277.

## Caveats

- These tests are metadata proxies. Edit detection misses `python -c` writes, which biases edit-by-12 down slightly: 6 resolved v2-control episodes show no detected edit. "Exploration" cannot separate grep-for-reading from grep-for-searching. "First call" checks the tool name, not its arguments.
- Only six instructions have a no-instruction control in the same run, and most of those controls are small (n = 1–148 applicable; four of them have n ≤ 26). Prohibition compliance has no no-instruction baseline in v2: every v2 arm carries the same bans.
- Cells pool repeated runs of the same tasks, so the denominators count episodes, not independent tasks. Effects measured on 4–19 applicable episodes (the heredoc and ADK rules, lean) are anecdotes. No amount of pooling makes 4 into 40.
