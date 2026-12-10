# Codex command for 2026-10-13 (owner-approved; Claude wrote it)

Execute in this order. The full rationale is in `PLAN_2026-10-13.md`.

`AGENTS.md` still governs: no competition upload without the owner's explicit OK, compare only runs on the same
harness, never upload bf-lookup, no JSON or backticked list examples for array arguments.

**Keep STATUS entries to one or two lines.** Put receipts in files.

## A. Upload track (top priority; plan steps 0–4)

1. **Freeze `v4-locate-guard`.**
   - Start from `submissions/bf-locate`, which already has the edit guard.
   - Prompt and `SKILL.md`: locate terms must be plain names or words, with no brackets, quotes, parentheses or code.
   - Set the limits to 28 calls / 8 min, with the prompt's budget numbers matching (as in budget-fit v5).
   - Check typical args with `tools/parser_repro/`.
2. **Local 4090: calibration.** `ext-budgetfit-v5` on all 54 held-out tasks, harness `0213live`, `--time-scale 2.5`.
   - Reference **B** = `dev/loop/project_hosted_time.py <run> --tasks 129 --overhead 1`.
3. **Colab, in parallel (≤ 20 units):** exact-engine held-out, `v4-locate-guard` vs `v4-editguard`, watchdog on.
   - **Gate A:** no stall or freeze dump. If one appears, switch locate to a single free-text string and re-check.
   - **Gate B:** candidate resolved ≥ editguard's (paired).
   - Delete the runtime afterwards.
4. **Local 4090: candidate timing run.** `v4-locate-guard` on the same 54 tasks, same settings. Projection **C**.
5. **Gate:**
   - Upload-eligible if **C ≤ 0.9 × B**.
   - If not, use the largest cap X in {7, 6, 5} with `--cap X` projection ≤ 0.9 × B, and set the bundle to X minutes
     (prompt numbers updated). Note that this is an approximation.
   - Also required: Gate A, Gate B, and local held-out resolved ≥ 13/54.
6. **Ask the owner** for the upload with the exploratory-exception statement: archive and hash, missing gates, cost,
   learning question.

## B. Disk cleanup (owner: "nuke"; C: is 98% full, 90 GB free)

1. **Inventory.** Start Docker Desktop if needed. Read-only:
   - `docker system df -v`;
   - images with size, creation time and last-used container;
   - running and stopped containers, volumes, build cache;
   - WSL Ubuntu's largest directories (`du -xh --max-depth=3 ~ | sort -h | tail -40`);
   - large workspace folders.

   Tag each item with its project. **Identify the separate coding-manager project's resources and any running
   containers; never touch those.**
2. **Propose a deletion list to the owner, in tiers:**
   - **(a)** dangling images, build cache, stopped containers;
   - **(b)** this project's re-pullable images, e.g. SWE-bench/Scale/recovery-pilot images (the recovery pipeline is
     paused);
   - **(c)** other old projects, item by item.

   The owner confirms before anything is deleted.
3. **After deletion, reclaim the space.** Deleting inside Docker or WSL does not shrink the files on C:.
   - Stop Docker Desktop, then run `wsl --shutdown`.
   - Compact `docker_data.vhdx` and Ubuntu's `ext4.vhdx` (`Optimize-VHD -Mode Full` if Hyper-V tools exist, else
     diskpart `compact vdisk`).
   - Report the C: free space before and after. **Target ≥ 200 GB free.** Do not run this while an inference job is
     active.

## C. LoRA: refocus to on-policy rejection-sampling fine-tuning (owner: LoRA stays open)

**Stop:**
- the teacher-correction recovery pipeline: no more builds, Docker pulls or paid teacher calls. Keep all artifacts;
- any further off-policy (other-model) SFT data.

**Why:** v7, v8b and v9 learned from other models' trajectories and each regressed differently. On the exact engine,
v9 scored 5/32 vs 12/32, with 85 wasted retries vs 11.

**New recipe (CPU preparation today; GPU/Colab only after A is done and within the stated budget):**
1. **Task pool:** 200–300 training tasks with working subprocess-sandbox environments, built with the heldout-v2
   environment pipeline (e.g. SWE-rebench repos).
   - **Exclude** both held-out sets (v1 54, v2 82), reserved validation, FastAPI/Rich dev-panel tasks, and anything in
     the existing exclusion lists.
   - Validate gold and empty patches as for held-out.
2. **Generation (exact engine, Colab vLLM 0.19.1, scorer settings):** the deploy candidate's bundle (`v4-locate-guard`),
   2–4 attempts per task.
   - Keep only trajectories whose final verification passes.
   - Record attempt counts, the per-task solve rate and timeouts.
   - **≈ 50 units:** report the estimate to the owner before launch.
3. **Data:** render with `dev/lora/render_sft.py` using the deploy bundle's tool schemas.
   - Keep the model's own thoughts in the loss (on-policy).
   - Cap each task's contribution.
   - Reserve-check everything.
4. **Train:** rank 16, LR 5e-5, 1 epoch, same trainer and base. **≈ 20 units.**
5. **Evaluate:** exact-engine held-out (v1, and v2 if ready), base bundle vs base + adapter, paired.
   - Report resolved, timeouts, retries and long generations.
   - **Go/no-go:** the adapter must beat base on held-out without more timeouts.
   - **≈ 20 units.**

## D. If Colab units remain today (~15): 12B full agent

`v4-editguard` on Gemma 4 12B vs 31B, exact engine, held-out. Report resolved, timeouts, invalid and repeated calls.
