# External bundles, 2026-10-17

Four public notebooks from `gemma-4-developer-agent` were pulled with `kaggle kernels pull -m` and
`kaggle kernels output`. Nothing was executed. Each bundle was rebuilt by AST-parsing the notebook's
`FILES` dict. All 16 rebuilt files match the notebook's own output `submission.zip` byte for byte.

- Raw pulls: `research/external/20261017/<owner>_<slug>/{source,output}/`, hashes in `SHA256SUMS`.
- Bundles: `submissions/ext-*/`, each with a `SOURCE.md`.
- Scores and licenses come from the notebook pages, read on 2026-10-17. `kernel-metadata.json` has no
  license field, and the CLI/API does not return scores.
- All four pages say "released under the Apache 2.0 open source license".

## Refs and scores

| Bundle | Ref (version) | Author | Page score | Note |
|---|---|---|---|---|
| `ext-budgetaware-v2` | `flexonafft/gemma-4-budget-aware-coding-agent-v2` (V10 of 10) | Igor Zharov | **Public 0.22**, best 0.22 V10 | This is a native 0.22. It supersedes the 10-14 note "no verified public 0.20-0.22". |
| `ext-hanh-v3` | `honghanhhh/gemma-4-baseline-lb-0-24` (V5 of 5) | Hanh Tran | No public score on V5. **Best 0.18 (V3)** | The title's "0.24" is false. It is v2 plus three prompt edits, and it scored lower than v2. We don't know if V5 is the same as V3. |
| `ext-contractfirst-lb024` | `jingshuifu/gemma-4-dev-agent-lb024` (V1 of 1) | Jingshui Fu | **Public 0.15** | The "lb024" in the name is the 10-06 leader's score, not this notebook's. |
| `ext-superagent` | `matterhorn3838/gemma-4-superagent` (V8 of 8) | Matterhorn3838 | **Public 0.13 (V8)**, best 0.17 V5 | flexonafft cites it as 0.18. Its markdown cell is Henao's Budget-Fit text verbatim. |

For scale: one public task is about 0.017, and identical resubmissions move by about ±2 tasks. So
0.22 vs 0.18 is roughly 13 vs 10-11 tasks. That is suggestive, not proof.

## What is the same in all four (vs ext-budgetfit-v5)

- `eval_config.yaml` is byte-identical: 240 s / 28 calls / 8 min / 80 turns.
- `configs/sampling.yaml` is byte-identical: temp 0.2, top_p 0.95, max_out 8192, thinking 4096,
  include_thoughts true.
- `agent.yaml` is byte-identical (9 tools, graph tools registered), except in contractfirst.
- There are no sub-agents, skills, scripts, LoRA adapters or extra files. Every bundle has exactly 4 files.
- Model: `gemma-4-31b-it-qat-w4a16-ct`.

## Diffs

### Lineage: budgetfit-v5 → superagent → budgetaware-v2 → hanh-v3

**`ext-superagent`** (4913 B prompt vs 4683 B) rewrites the Budget-Fit prompt into five parts:
HARD LIMITS, CALL PLAN, PROCEDURE, DECISION RULES. Most of the content is the same; the structure
and some rules are new:
- An explicit call plan: calls 1-8 locate, 9-12 edit, 13-20 verify, no exploration from call 20.
  It always ends with `git diff`, then `submit_patch`.
- Step 1 "extract the specification" happens before any tool call. The model lists exact
  names, messages, types and edge cases, and treats issue strings as literals.
- Fix the cause, not the symptom. Keep signatures and backward compatibility. Copy a sibling's
  pattern, including registration points (`__all__`, dispatch tables).
- Verify takes at most 2 calls. The verify command is `timeout 150 python -m pytest <file> -x -q -k kw`.
  On failure: fix once, rerun once.
- Before submitting, check that `git diff` shows only source files, that names appear exactly, and
  that there are no debug prints.
- Decision rules: ambiguous → most literal reading; no hits → one more search, then edit anyway;
  stuck → a different, smaller change.
- Dropped: "submit immediately once targeted test passes" and the "under 8-10 turns" goal.

**`ext-budgetaware-v2`** (6323 B) is superagent with two sections replaced:
- Locate:
  - Batch independent searches into one `run_command`: fixed-string `git grep` for symbols and
    callers, `git ls-files` for test paths. Only batch searches whose inputs are already known.
    Cap output at about 20 lines per search.
  - After locating, read the implementation plus one caller or test with `sed -n` ranges: about
    40 lines each, at most 3 regions per command.
  - Don't repeat a search that already answered.
- Edit:
  - Copy `old_string` exactly and keep it short and unique.
  - On no-match or multi-match: re-read and retry with a smaller snippet, and never repeat an
    identical failed edit.
  - **After two failures, use an inline Python heredoc via `run_command`** that asserts the old
    text occurs exactly once and then replaces it. This is the same idea as our v5c/v5d heredoc
    editor fallback.

**`ext-hanh-v3`** (6963 B) is v2 with three additions:
- `pytest.ini` and `conftest.py` are protected, and scratch files must go in `/tmp`.
- Apply the change to every parallel implementation: sync/async, Client/AsyncClient, backends,
  overloads, `__init__`/`__all__`.
- The final check is `git status --short && git diff`, so untracked files are visible. It removes
  scratch files and restores tests with `git checkout --`.

It scored 0.18 against v2's 0.22. That is within noise, but it is no evidence for the additions.

### Independent: `ext-contractfirst-lb024`

- `agent.yaml`: **graph tools removed**, so 6 tools. This is the same as our `bf-nograph`,
  which tied budgetfit at 8/24 and 1/8.
- Prompt: a shorter rewrite (3240 B):
  - Copy the contract "character for character".
  - Do one `git grep`, then read at most 120 lines, with one follow-up allowed.
  - Edit by call 12.
  - Do **one** check and **one** repair, then submit even if the check is red or was skipped.
  - Restore test paths with `git checkout --`.
  - **Submit immediately if `get_status` shows less than 90 s left.**
  - Scratch files go in `/tmp`.
- Scored 0.15, lower than Budget-Fit's 0.18.

## Hosted-runtime effects

- **No extra model calls.** There are no sub-agents, skills, LoRA or added tools, and the limits
  are unchanged. Hosted wall-time risk is the same as ext-budgetfit-v5, which finished hosted at
  28/8 in our measurements: 3.71 min/task at Colab parity.
- **budgetaware-v2 / hanh-v3**:
  - Batched searches and multi-region `sed` reads should use fewer calls per task, but put more
    output into each tool result, so context grows faster and compaction may come sooner.
  - The heredoc edit fallback adds a `run_command` path. Its cost is bounded by the 28-call cap.
  - The 150 s pytest wrapper sits under the 240 s tool timeout.
- **contractfirst**:
  - Six declared tools make the prompt slightly shorter.
  - "Submit after one check" plus the "<90 s" rule should shorten tasks.
- **Parser safety**: `python dev/check_parser_safety.py` passes on all four ("parser-safe: no
  list-shaped tool-argument examples"). By eye, none shows an array-valued tool argument. The
  heredoc instruction is prose and gives no JSON example.

## Usable for us?

- **ext-budgetaware-v2: yes. It is the strongest candidate here.**
  - It has the only native public 0.22 found, it is Apache 2.0, and it is parser-safe.
  - Its limits and sampling are identical to the bundle that already finished hosted, so timing
    risk is low.
  - Natural next step under DEV_LOOP: a paired full54 of ext-budgetaware-v2 vs ext-budgetfit-v5,
    our 16/54 time anchor. If it holds, it is also a better base prompt for the LoRA RFT
    generation than budgetfit.
  - Caveat: 0.22 vs 0.18 is about 2-3 public tasks. That is at the edge of the ±2 noise noted above.
- **ext-superagent: lineage only.** The current version scored 0.13 and the best was 0.17. It is not
  worth a run by itself.
- **ext-hanh-v3: optional second arm.** Its edits (parallel implementations, `git status`
  untracked check) are cheap ideas, but its single score went down. Test it only paired against v2.
- **ext-contractfirst-lb024: skip.** It scored 0.15, and its main structural change (no graph tools)
  already tied in our own runs.
