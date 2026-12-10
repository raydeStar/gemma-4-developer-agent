# Spec: held-out repository test set (for Codex)

Written 2026-10-11 by Claude for a Codex implementation session. Read `AGENTS.md` and `STATUS.md` first; this spec
adds to them and does not override them.

## 1. Why this exists

The competition scores agents on **hidden repositories that are entirely different codebases** from the two we have
(FastAPI, Rich). Staff confirmed this on 2026-10-09.

Our gap is large. Our candidate (`submissions/bf-verifyskill4`, "v4") solves about 55% of a 23-task FastAPI/Rich
panel locally. Our best hosted leaderboard score is 0.15.

On 2026-10-11 five variants each tied v4 on FastAPI/Rich. We cannot tell whether a change helps on unfamiliar code,
which is what the leaderboard rewards.

**Goal:** a local, hosted-faithful test set built from repositories the competition does not use. With it we can
measure changes per repository and check transfer.

## 2. What to build

Tasks from **SWE-bench's dev split** (225 instances, 6 repositories) converted to the competition's task format and
validated in the competition harness:

| repo (SWE-bench) | why |
|---|---|
| sqlfluff/sqlfluff | less-known code (lower pretraining contamination than django/sympy); local eval images exist |
| pvlib/pvlib-python | " |
| pydicom/pydicom | " ; local images exist |
| pylint-dev/astroid | " ; local images exist |
| marshmallow-code/marshmallow | " ; local images exist |
| pyvista/pyvista | " (may be hard: VTK/GUI dependencies; drop if it does not validate) |

**Target:** at least 40 validated tasks across at least 4 repositories, up to ~60. No repository should exceed 40%
of the set. Prefer tasks like the competition's:
- the gold patch touches 1–3 files and roughly 5–80 changed lines;
- clear problem statements;
- tests that do not need network or a GUI.

Use SWE-bench "Verified" annotations where an instance has one. Otherwise keep instances whose tests validate
(section 5).

**Local assets that may help:**
- 11 per-instance SWE-bench eval Docker images in WSL Ubuntu-22.04 (`swebench/sweb.eval.x86_64.*`: marshmallow
  ×4, astroid ×3, pydicom ×2, sqlfluff ×2). They are useful for reading each repo's install recipe.
- The old `tools/fast_tier*` runners used this 225-task set. They are historical code; read them for hints only and
  do not reuse them as launch paths.

## 3. Output format (must match the competition exactly)

Everything goes under `eval/heldout/`:

1. **`tasks.jsonl`**: one JSON object per line with exactly the competition's fields:
   `instance_id, repo, base_commit, patch, test_patch, problem_statement, hints_text, created_at`.
   - Look at one line of `official/competition/tasks.jsonl` for the shape (keys only; do not copy content).
   - `instance_id` follows the competition's style: `<short repo>_<PR number>`, e.g. `pydicom_1256`,
     `astroid_1333`, `sqlfluff_2419`.
   - `hints_text` is `""` (the competition leaves it empty).
   - `patch` and `test_patch` are SWE-bench's gold and test patches. swegemma never shows them to the agent:
     `test_patch` is applied only at grading.
2. **`snapshots/<instance_id>.tgz`**: the repository at `base_commit`, in the same layout as
   `official/competition/snapshots/*.tgz`.
   - The archive root is `./` with the working tree.
   - It includes `./.git/`, so `git diff` works in the sandbox.
   - Before building, compare one competition snapshot (`tar -tzf`) for the top-level layout, and check whether its
     `.git` is shallow or has a single commit; reproduce that.
   - Do not include the gold patch or the test patch in the snapshot or its git history: the history must end at
     `base_commit`.
3. **`env/<repo>/`**: a script that rebuilds the Python environment for that repository (section 4), plus a pinned
   requirements/lock file.
4. **`manifest.json`**: every SWE-bench dev instance considered, with its status (`kept` / `dropped`) and reason, plus
   the validation results from section 5.
5. **`README.md`**: how to rebuild everything from scratch and how to run a bundle on the set.

## 4. Execution environment (the hard part)

The hosted scorer and our local runner (`dev/loop/run_local.py`) use **swegemma 0.2.11 with the subprocess
sandbox**:
- The workspace is extracted from the snapshot.
- Each task gets its own venv created with system site-packages.
- A `_host_env.pth` file puts the *harness interpreter's* site-packages on the path.
- `PYTHONPATH` is set to the workspace.

So a repository's dependencies must be importable from the Python that runs swegemma. See
`swegemma/sandbox/subprocess.py` in the wheel at `official/hosted-wheels-latest/swegemma-0.2.11-py3-none-any.whl`.

**Grading** (see `swegemma/harness/sample_verification.py`, around `target_test_files`):
- the harness applies `test_patch`;
- it runs the **whole test files that `test_patch` touches**;
- the task counts as resolved when they pass.

This is stricter than SWE-bench's FAIL_TO_PASS/PASS_TO_PASS lists: any other test in those files that already fails
at `base_commit` makes the task unresolvable. Section 5 filters such tasks out.

**Recommended approach:** one harness environment per repository in WSL (`Ubuntu-22.04`).
- Copy the existing harness venv's package set (`/home/raydestar/gemma4-recon/.venv-harness-0213`: Python 3.12,
  swegemma 0.2.11, adk-submission 0.2.13, google-adk 1.36.1, litellm 1.82.4).
- Add that repository's runtime and test dependencies at versions that work on **Python 3.12** at the task's
  `base_commit`.
- The hosted harness runs Python 3.12, so drop tasks whose code cannot run on 3.12; do not use older Pythons.
- If dependency versions conflict across a repository's commits, split it into a few groups (one env each) by
  SWE-bench's `version` field.

**Fallback, only if the recommended approach is impossible for a repository:** use its local SWE-bench image as the
dependency source (for example, export its `pip freeze` and install those versions into the 3.12 env). Do not
switch the harness to a Docker sandbox; it must stay the subprocess sandbox for fidelity.

## 5. Validation (a task is kept only if all of these pass)

For each candidate, run the **real swegemma grading path** (not plain pytest): load the task with
`swegemma.models.load_tasks`, then use swegemma's own sample verification / grading entry point with a supplied patch.
No model is involved.

1. **Gold patch:** apply `patch`; the targeted test files must pass, 2 runs out of 2 (rejects flaky tests).
2. **Empty patch:** no changes; at least one targeted test must fail, 2 runs out of 2. A task the base commit
   already passes is useless.
3. Runtime per grading run is under 5 minutes, and no test needs network access.

Record per task in `manifest.json`: the targeted test files, gold-run outcomes, empty-run outcomes and durations.

## 6. Integration with the local runner

Extend `dev/loop/run_local.py` so held-out tasks run like the others:
- add a `heldout` group (next to `TASK_FILES["fastapi"]` / `["standard"]`) pointing at `eval/heldout/tasks.jsonl`;
- give each group its own snapshots directory (today `SNAPSHOTS` is a single constant);
- select the per-repository WSL harness interpreter (today `WSL_PYTHON`) by `instance_id` prefix.

Invocation stays the same, e.g.
`.venv-kaggle\Scripts\python.exe dev\loop\run_local.py --bundle submissions/bf-verifyskill4 --label x pydicom_1256 astroid_1333`.

Existing groups must behave exactly as before. Add a CPU-only unit test (as in `tools/fast_tier_v6/test_*.py`)
for the group, snapshot and interpreter routing.

Also add the held-out `instance_id`s to an exclusion list that the LoRA data tools honour
(`dev/lora/select_sft.py` / `sanitize_sft.py`), so these tasks can never enter training data.

## 7. Rules and limits for this session

- **No model inference, no GPU.** The owner is using the 4090 tonight. Do not start llama-server, vLLM or any agent
  run. Validation is CPU-only test execution. The first agent baseline on the set will be run separately (by Claude,
  with the owner's go-ahead).
- **Downloads** (owner-approved for this task): the SWE-bench dataset rows (Hugging Face
  `princeton-nlp/SWE-bench`, dev split, a few MB), GitHub clones of the six repositories, and PyPI packages for the
  envs. Nothing else.
- **No uploads**, no Kaggle submissions, no changes to `submissions/`, B00, the official wheels, or other projects'
  Docker images and containers. Do not delete existing Docker images.
- Never open competition hidden/holdout material, `fastapi_14482` material, or the competition's raw reference/test
  patches beyond the key names in section 3.
- Preserve history: add new files, and do not rewrite existing reports or ledgers. Add one dated line to `STATUS.md`
  under "Lanes" when done (what was built, task count per repo, where).

## 8. Done means

- [ ] `eval/heldout/tasks.jsonl` with at least 40 tasks (at least 4 repos, no repo over 40%), all passing section 5.
- [ ] `eval/heldout/snapshots/*.tgz` in the competition layout; `env/` rebuild scripts; `manifest.json`;
  `README.md`.
- [ ] `run_local.py` routes held-out ids correctly; existing groups unchanged; unit test passes.
- [ ] Held-out ids are excluded from LoRA data selection.
- [ ] A one-paragraph report in `eval/heldout/README.md`: per-repo kept/dropped counts, top drop reasons, known
  caveats (e.g. contamination risk, repos that could not validate).

## 9. After Codex (not part of this task)

Claude runs v4 twice on the set to get per-repo baseline pass rates and a held-out "sometimes" panel. From then on,
every comparison reports FastAPI/Rich and held-out results separately.

A useful sanity check on the set itself: if v4 scores well below its 55% FastAPI/Rich rate here (closer to the
hosted 0.15), the set is behaving like the hidden repos.
