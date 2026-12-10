# Orchestration brief for Codex — 2026-10-12

From Claude, at the owner's request. Codex orchestrates today's work. `AGENTS.md`, `PROMOTION_POLICY.md` and the rules
in `HANDOFF_2026-10-12.md` (including its 22:50 correction) still apply.

**One GPU job at a time on the local 4090.** `run_local.py` refuses to start above 4 GB of VRAM, so queue jobs
rather than racing. Ask the owner before long local runs in the evening; the GPU is shared with Unreal.

## Situation

- **v4 (57054295) ended in Notebook Timeout.** No score. The submission slot is free.
  - Cause: 36 calls / 8 min per task plus the verify skill's test runs is too slow on unfamiliar repos.
  - Our earlier projection used FastAPI/Rich, which overestimated speed.
  - On the held-out set (best stand-in for the hidden repos) v4 averaged 5.84 hosted-equivalent min/task, with a
    quarter at the cap.
  - `dev/loop/project_hosted_time.py ts25-heldout-v4-r2` projects 13.8–17.0 h at 8 min. Re-capped at 5 min it projects
    11.0–14.0 h, depending on the unknown per-task overhead (setup plus the scorer's fixed-300-second pytest
    verification).
- **`submissions/v4-fit5` is built** (Claude). It is v4 with `max_tool_calls` 36 → 28 and `max_time_minutes` 8 → 5. The
  prompt's budget lines match budget-fit v5: "28 tool calls, 5 minutes", no new exploration after the 20th call.
  - Exactly 3 prompt lines and 2 config lines differ from v4; CRLF line endings are preserved.
  - A participant reported 0.15 at 28 calls / 5 min and a timeout at 32 / 8 (discussion 748168).
- **Your results so far:**
  - LoRA v9 clears the probe: ≥2000-token generations base 12/80, v8b 7/80, v9 2/80.
  - bf-locate is prepared: top-5 file recall 134/171.
  - The graph tools work on 0.2.11.
  - heldout-v2 is ready (82 tasks / 13 repos).
  - `ts25-heldout-editguard-r1` is running.

## Priority 1: get a timeout-safe candidate uploaded today

1. **Finish the edit-guard run.** Compare with `python dev/loop/heldout_compare.py ts25-heldout-v4-r2
   ts25-heldout-editguard-r1`. Both must have `harness` `0213live` in `run.json`. Look at rejected edits, spiral calls,
   resolved and timeouts.
2. **Choose the upload candidate:**
   - If the guard clearly cuts rejected edits/spirals and resolved is not lower, use **v4-editguard + fit5 limits**.
     Make it as a new bundle, e.g. `v4-guard-fit5`: copy `v4-editguard` and apply the same 2 config and 3 prompt-line
     changes as `v4-fit5`.
   - Otherwise use **`v4-fit5`**.
3. **Timing run:** run the candidate once on all 54 held-out tasks, local 4090, `--time-scale 2.5`, harness `0213live`.
   About 3 h.
4. **Calibrate the overhead if at all possible before deciding.**
   - Check whether Kaggle exposes run durations for our past submissions (submission detail / notebook runtime):
     budget-fit 56967114 (finished, 0.15), B00 (finished), v4 57054295 (timed out at 12 h).
   - A known duration for budget-fit plus its per-task limits pins down the per-task overhead.
   - If no duration is available, assume **2 min** per task.
5. **Projection and decision rule (fixed before looking):**
   - Run `python dev/loop/project_hosted_time.py <candidate run label>`.
   - **Upload-eligible only if the projected total is ≤ 10.5 h at the calibrated (or 2-min) overhead for 129 tasks.**
   - If 5 min is not safe, build the same candidate with `max_time_minutes: 4` (B00's limit; B00 finished with about
     4.5 h of headroom). Rerun the projection from the existing timing run with `--cap 4` instead of a new run, unless
     the owner asks for one.
   - The resolved count on held-out is reported next to `ts25-heldout-v4-r2` (11/53) but is **not** the gate. The gate
     is finishing inside 12 h.
6. **Upload** only with the owner's explicit OK, as an exploratory exception per `PROMOTION_POLICY.md`. State:
   - the exact archive and its hash;
   - which gates are missing (no full paired screen or disjoint validation for this exact config);
   - the cost (one 12-h hosted run, the single pending slot);
   - the learning question: does the 28/5 configuration finish, and where does v4's prompt and skill land on the
     hidden repos?

   Use `official/probes/submit_qualified_candidate.py` only if its gates allow it; otherwise follow the documented
   exploratory route and record receipts.

## Priority 2: the LoRA v9 exact-engine comparison (Colab, ~10 units)

As you planned: base vs v9-e1 on the exact engine.
- Use the Colab bench with `WITH_ADAPTERS = True` and the `bench_config_loraeval_*` pattern, with `adapter_sources`
  pointing at `sft_v9_r64_e1`.
- If time allows, also run on the held-out set via your task-1 held-out bench path. That is the comparison that
  matters for hidden repos.
- Report long generations, timeouts and resolved.
- Delete the Colab runtime afterwards.
- Note: any LoRA candidate must also pass the timeout gate above. Adapter serving is slower, so project its time with
  its own runs.

## Priority 3: localization (after Priority 1 frees the GPU)

- Run the `bf-locate` held-out comparison as planned in `eval/handoff-20261012/locate-plan.json`, against
  `ts25-heldout-v4-r2`.
- Since the graph tools now work on 0.2.11, also consider a variant that **allows** `search_similar_code` (v4's prompt
  forbids it). The scorer precomputes graphs for the hidden repos.
- Any winner must be re-limited to the timeout-safe budget before upload.

## Keep doing

- Record every run in the `STATUS.md` ledger (harness, time scale, results directory).
- Compare only runs with the same `harness`.
- Never upload bf-lookup.
- No JSON-list or backticked-list examples for array arguments in prompts or skills.
- Delete Colab runtimes when done and give the owner unit estimates.
