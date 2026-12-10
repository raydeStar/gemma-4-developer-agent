# Owner-shared sources, 2026-10-16 (Claude's reading)

## Kaggle discussion 744354: thoughts dropped between tool calls (KE WU; staff Ryan Holbrook)

- **The bug:** ADK sent the previous thought as `reasoning_content`, but vLLM 0.19.1 only read `reasoning`. So thoughts were dropped between tool calls, against Gemma 4's guidance.
- **Staff fix:** "Yes, this is unambiguously a bug. The fix should be in the current wheelhouse" (~10-01). Old submissions were not rescored.
- **Consequence noted by participants:** context fills faster, so compaction comes earlier.
- **Our check** (v5d traces, 10-15 run): prompt growth after a step is a median of 1.19× the previous reply (p25 1.09). The thought **is** carried forward in our runtime, so our Colab bench matches the fixed scorer.
  - 109 compactions in 54 runs (~2 per task).
  - That links directly to our #1 failure mode: re-reads after compaction (`eval/audit-20261015/v5c_audit.md`).
- **Levers, untested:**
  - a lower `thinking_budget` (e.g. 1024): less retained thought per step, fewer compactions, faster decode;
  - smaller tool outputs (ranged reads already help; v5i's p90 dropped to 7.3 min).
  - Ayush's earlier sweep (retained thoughts 51 vs hidden 35) argues against turning thoughts off.

## aghasalim, "Does the Code Graph Find the Bug?" (GitHub PAPER.md)

- **The graph tools are weak:** an edited file is in the embedding tool's top 5 for 29% of tasks, vs grep 41% and BM25 48%. Excluding test code lifts BM25 to 64%, the largest cheap gain.
- **The graph has defects:** no async functions at all (it misses 52 of 519 edited symbols), 21.9% duplicate vectors, and call edges only.
- **Run-to-run noise:** two identical agent runs on 30 tasks differed on 8, and the same notebook resubmitted scored 0.10 vs 0.06. This matches our ±3/54.
- **For us:**
  - our v5 bundles already dropped the graph tools (validated);
  - cheap tweak: exclude tests from `git grep` searches (`-- '*.py' ':!tests' ':!test'`);
  - a BM25 skill moved GraphLoc-129 only 92 → 95 of 318, so it's a low priority.

## Owner research: thinking budgets (2026-10-16)

- **Contestant sweep (forum 746250), 129 tasks:** 2,048 → 50; 4,096 → 51; 6,144 → 48; thinking off is clearly worst.
- **512 and 1,024:** no data found ("unverified").
- **Hosted reference:** ~35 tok/s single-stream on 4×L4 for 31B, 8.68 s per call.
- **Grading:**
  - Our 2,048 already sits at the measured frontier.
  - v5m's 1,024 is a gamble. When the thinking budget truncates reasoning, the model may continue deliberating in visible text, consistent with the long visible steps we measured. That would shift tokens rather than save them, and v5j showed that suppressing visible deliberation costs solves.
- **Plan:**
  - test v5m on Colab after the anchor run, and inspect visible-reply length in its traces;
  - use the free Kaggle 4×L4 slot for an L4 replicate of v5l vs budget-fit.
