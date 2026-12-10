# Held-out repository evaluation set

This is a **local transfer-evaluation set**, assembled from the public SWE-bench
dev split. It uses Python 3.12 and the competition's unmodified swegemma 0.2.11
subprocess verifier. It is not evidence of performance on the competition's
hidden repositories. No model baseline has been run on this set.

The machine-readable release is `manifest.json`; a release is ready only when
`status` is `validated`. `finalize.py` refuses to publish fewer than 40 tasks,
fewer than four repositories, more than 60 tasks, or any repository above 40%.

## Contents and provenance

- `tasks.jsonl`: exactly the eight competition fields, with empty `hints_text`.
- `snapshots/<instance_id>.tgz`: base working tree and `.git`, rooted at `./`.
- `routing.json`: exact task-to-interpreter map used by `dev/loop/run_local.py`.
- `env/<repo>/requirements.lock`, `rebuild.sh`: pinned repository dependencies.
- `source/dev.parquet`: pinned 225-row public dev artifact, SHA-256 and revision
  in `source/provenance.json`; `source/tasks-all.jsonl` preserves its conversion.
- `manifest.json`: all 225 considered instances, exclusions, drop reasons,
  source IDs, environment version, targeted files, durations, repeat receipts,
  and artifact hashes. A drop is not a model failure.
- `validation/` and `validation-env-v2/`: append-only grading output, full JUnit
  reports, and observed harness commands. Initial setup failures are preserved.
- `training-exclusions.json`: reserves all 225 tasks in both ID conventions,
  including dropped tasks, for the LoRA selectors and sanitizers.

Snapshots and receipts for rejected or superseded setup attempts are retained
as evidence. Only IDs in `tasks.jsonl` belong to the published set.

Source: `princeton-nlp/SWE-bench`, dev split, revision
`c6fe717fd7a4c3ac1daa4055a4fd082c6a1d28a2`. The existing downloaded artifact was
reused only after checking SHA-256
`7812438935be9cbe36049b93c73412d523fb07251bd255813168c38c5fc92454`.
No Verified annotations are present in this pinned artifact; none are claimed.

The competition-format check inspected only one row's **key names** and the
layout/Git metadata of `rich_4006.tgz`. That snapshot contains 4,396 commits,
is not shallow, and has `main` and `export_ref` pointing to its base. These
snapshots likewise include full ancestry ending at their exact `base_commit`.
Each is fetched by commit into a fresh repository with no remote, later refs,
shared-object alternates, or commits after the base. Repository metadata is
generated separately from the snapshot. Gold/test patches never enter it.

## Validation contract

`grade_one.py` loads the eight-field converted row using
`swegemma.models.load_tasks`, instantiates the actual `SubprocessManager`, and
calls `swegemma.harness.verification.verify_task` with the gold patch or `""`.
It does not invoke an agent, provider, model service, Docker, or GPU.

Every kept task has four independent clean sandboxes, in the declared order
gold-1, empty-1, gold-2, empty-2. Gold must be `resolved=True` with exit code 0
and passing JUnit validation. Empty must have pytest exit code **1**, at least
one actual test failure, and **zero test/collection errors**. A crash, missing
dependency, timeout, or empty test collection cannot satisfy the empty control.
The whole grading process must finish in less than 300 seconds. The harness's
pytest command timeout is 280 seconds to leave setup and teardown room.

Each grading process runs under `unshare -Urn`, with no network interfaces
connected to the host. This enforces offline testing independently of pytest.
Whole Python test files selected by the actual grader run, including unrelated
tests in those files; FAIL_TO_PASS/PASS_TO_PASS subsets are not substituted.
The verifier's protected-file filtering and required-node JUnit checks stay on.
All repository source and test files remain unmodified except the supplied
patches and the verifier's own standard setup.

Initial setup revealed three environment problems: spaces in the temporary
sandbox path, missing `src/` imports and distribution metadata, and inherited
setuptools `.pth` hooks not executing in nested venvs. Their failed receipts
remain in `validation/`. After correcting environment setup, the explicit
`validation-env-v2` screen covers SQLFluff/Marshmallow with fresh sandboxes.
There is no automatic retry loop, test skipping, source compatibility patch,
or changed acceptance threshold.

## Environment details and limits

All environments use Python 3.12.14, swegemma 0.2.11, adk-submission 0.2.13,
google-adk 1.36.1, LiteLLM 1.82.4, and pytest 7.4.4. The inherited harness's
full package set is recorded in `env/base-requirements.lock`; repository
overrides are in each `requirements.lock`. The original shared environment
was not modified. It had swegemma 0.2.10 and LiteLLM 1.102.1, so local overlays
provide the requested versions explicitly.

The subprocess sandbox skips editable installation. For `src/` layouts,
`workspace_sitecustomize.py` exposes the **active sandbox's** `src` directory,
and activates setuptools' standard vendored distutils hook on Python 3.12.
It does not patch repository code or test behavior. SQLFluff additionally uses
one lightweight environment per task to hold distribution/entry-point metadata
generated by that base commit's own `setup.py egg_info`. These environments
inherit the same pinned SQLFluff dependency set; no installed SQLFluff release
supplies the code being graded. `metadata_env.py` rebuilds those metadata
environments from the unchanged snapshots, offline.

This reproduces the grading contract, not every hosted package or operating
system detail. The extra source-layout setup is an explicit local packaging
accommodation. Historic public code can have pretraining contamination. Previous
agent-exposed task IDs and exact-task SFT overlaps are excluded using metadata
and old episode **paths**, without reopening old agent answers. The six
repositories were used in earlier local work, so “held-out” here means separate
from the FastAPI/Rich development panel, not historically unseen by every human
or model. Exclusions protect future LoRA processing; existing training artifacts
and trained adapters are never rewritten or retroactively sanitized.

## Rebuild

Run from this repository's WSL path in Ubuntu-22.04. Only the public dev dataset,
the six named GitHub repositories, and PyPI dependencies are download sources.
The official wheels already in this workspace are read-only prerequisites.

1. Use Python 3.12.14. `rebuild_base.sh /new/base/venv` can reconstruct the recorded
   harness package set using `uv`; set `HELDOUT_PYTHON` if the interpreter is
   elsewhere. The lock's local wheel URLs refer to this workspace and need the
   same read-only wheel files on another machine.
2. For each selected repository, run `env/<repo>/rebuild.sh /new/repo/venv`, with
   `HELDOUT_BASE_HARNESS=/new/base/venv` when using the newly rebuilt base. Scripts
   refuse to overwrite an existing environment. The initial canonical layout is
   `/home/raydestar/gemma4-heldout-20261011/envs/`.
3. `prepare.py` recreates the source conversion, metadata-only exposure audit,
   and complete training reservation. It verifies the dataset hash first.
4. `bootstrap.py` documents initial source cloning/setup; its environment install
   is a setup recipe, while the final `requirements.lock` is authoritative.
   To reconstruct snapshots, obtain bare clones at
   `/home/raydestar/gemma4-heldout-20261011/repos/<repo>.git`, then call
   `validate.py` on the desired IDs. Snapshot creation fetches only base ancestry.
5. Run `validate.py --repo <prefix> --evidence <new-dated-directory> --ids <ids...>`.
   Existing attempt directories are never overwritten or retried. Keep new
   evaluations in a new directory; a failed run needs diagnosis and an explicit
   new validation plan, not repeated attempts until it passes. `finalize.py`
   defaults to the original two declared campaigns; use `--evidence <directory...>`
   for an explicitly chosen replacement campaign. To publish a new release,
   work in a new dated copy of this directory: existing release files are
   protected against overwriting.
6. Run `freeze_envs.py`, the CPU tests below, and `finalize.py` to publish the
   balanced release and routing map. Changing paths requires updating both the
   build scripts' `WORK`/`BASE` paths and the generated routing map.

The source tarballs are rebuildable from the exact commits. Git/tar timestamps
can change their compressed hashes on reconstruction; validation manifests bind
the specific snapshot bytes actually graded.

```powershell
.venv-kaggle\Scripts\python.exe -m unittest discover -s dev/loop -p test_heldout_routing.py -v
.venv-kaggle\Scripts\python.exe -m unittest discover -s eval/heldout -p test_validation.py -v
```

## Run a bundle (separate inference authorization)

Use only IDs present in `tasks.jsonl`. The following command starts inference;
it was **not** run while constructing this set:

```powershell
.venv-kaggle\Scripts\python.exe dev\loop\run_local.py --bundle submissions/bf-verifyskill4 --label heldout-baseline pydicom_1413 marshmallow_1810
```

Held-out tasks select their pinned interpreter and `--sandbox subprocess`.
Before starting a model service, the runner verifies the selected interpreters'
effective package versions and verifier-source hash against the saved runtime
identities. Dependency drift stops the run before inference.
Mixed-repository requests are grouped by interpreter, so SQLFluff's per-base
metadata cannot leak across tasks. Existing FastAPI and standard groups retain
their original task paths, snapshots, interpreters, and Docker sandbox behavior.
The common runner still enforces its model/GPU preflight when an agent run is
separately authorized. Report held-out and FastAPI/Rich results separately.

## Release report

Validated release, 2026-10-11: **54 tasks across 4 repositories**. Of all 225 dev instances, marshmallow-code/marshmallow: 3 kept / 6 dropped; pvlib/pvlib-python: 18 kept / 45 dropped; pydicom/pydicom: 15 kept / 41 dropped; pylint-dev/astroid: 0 kept / 31 dropped; pyvista/pyvista: 0 kept / 16 dropped; sqlfluff/sqlfluff: 18 kept / 32 dropped. Top drop reasons: outside_preferred_patch_size (100), not_run_after_sufficient_repository_coverage (31), gold_validation_failed (30), prior_solver_or_sft_exposure (8), infrastructure_error (1). Every kept task passed both gold runs and failed both empty runs on actual test assertions, with networking disabled and each full grading process below five minutes. PyVista was not graded because the other repositories supplied sufficient coverage; astroid's recorded attempts did not qualify (one initial dependency conflict and one Python 3.12 AST incompatibility). Some setup-failure tasks were revalidated in the separately named environment-repair campaign; all earlier receipts remain. Prior agent-exposed task IDs are excluded, but public-source pretraining contamination and historical repository familiarity remain caveats. The local src-layout/metadata setup is documented above; no hosted score or model baseline is claimed.

