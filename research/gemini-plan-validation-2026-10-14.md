# Validation of Gemini's 10-14 plan and edits (Claude, read-only)

CPU tests pass as claimed:
- `dev/colab` 15/15;
- `dev/test_v5_bundles.py` + `dev/loop/test_project_hosted_time.py` 8/8;
- `render_sft` selftest 13/13 in the WSL `.venv-harness-0213`;
- the LoRA modules that touch the changed code all pass, with no regressions.

## Correct, keep

- **The `pth-v2` shim is right, and it supersedes Claude's pth-v1, which was incomplete.**
  - swegemma 0.2.11's `SubprocessManager.start()` creates a nested venv in-process (`venv.create`, `sandbox/subprocess.py:334`).
  - It links the host site-packages through directory lines in `_host_env.pth` (`:397`). Python does not run `.pth` files in directories added that way.
  - The new test simulates exactly this.
- **diffcheck bug A (src-layout `orig` imports the edited tree) and bug B (`*_test.py` never discovered) are real.**
- **Thinking 2048 / max_output 4096 is safer than max_output 2048.** max_output covers thinking plus the tool call.
- **render_sft:**
  - `enable_thinking=True`: the template writes `<|think|>` only when the flag is set, and v8b/v9 rendered data has zero `<|think|>` tokens.
  - The final-turn thought: the stock template drops it.
- **extract_trajectories:** the thinking merge works.

## Overstated

- **Colab timing.** Measured mean is 13.0 s per model call in the 31B panel (9.8 s in the repeat screen), vs about 8.7 s on Kaggle's 4×L4. That is about 1.5× slower, not 18–25 s per step. Use `time_scale` ≈ 1.5, or fewer streams.
- **"Broken graph tools".** They were repaired on 10-08. Dropping them is a design choice, not a fix.

## Wrong, fix before use

1. **Frozen bundles were edited in place.**
   - Affected: `submissions/{v4-editguard, v4-guard-fit5, v4-locate-guard}/skills/verify-fix/scripts/diffcheck.py`, now `df5ab2cf…`.
   - Every baseline result used `8eb4b1ca…`. The original is in `eval/evening-20261013/repeat-screen/dataset/v4-editguard__skills-SLASH-verify-fix-SLASH-scripts-SLASH-diffcheck.py`.
   - **Restore all three.** Keep the fixes in v5 only; otherwise "vs editguard" compares against a changed baseline.
2. **The "pytest flag order" change is a behaviour change.**
   - `python -s -m pytest` (Python: no user site, matching the grader) became `python -m pytest -s` (pytest: no output capture, so output floods the context). PYTHONNOUSERSITE was also dropped.
   - Revert in v5a/v5b.
3. **`export_onpolicy_examples.py:72` reads `reasoning_content`.**
   - vLLM 0.19.1's message field is `reasoning` (`eval/lora/recovery-review-20261012/vllm-token-capture-source/protocol.py:65`).
   - On real captures, every tool-call step would be masked `missing_thought`. The test fixture uses the wrong field, so tests can't catch it.
   - Read `reasoning` or `reasoning_content`, and add a vLLM-shaped fixture.
4. **The `tool_error` mask is too broad.**
   - Any non-zero `run_command` exit is masked, which is 656 of about 3,024 calls in dev traces. That includes deliberate failing repros and empty greps.
   - Restrict it to invalid calls and failed edits.
5. **The 2048 completion-token mask doesn't match the fit5-bound collector** (thinking 4096, max_output 8192). Tie it to the bound bundle's budget.

## Minor

- `submissions/v5b-g4edit/skills/verify-fix/scripts/__pycache__/` would ship in the zip.
- `eval/heldout/workspace_sitecustomize.py` (a frozen held-out env file) was edited. `eval/heldout-v2/` still has the original.
- `eval/onpolicy-20261013/c-closeout.json` code hashes are now stale. The recovery-lane scripts also render differently now, because `render_sft` defaults changed globally.
- Each v5 candidate changes several things at once, so a win won't identify its cause.
- STATUS credits this work to "Claude / Antigravity"; it was Gemini.
