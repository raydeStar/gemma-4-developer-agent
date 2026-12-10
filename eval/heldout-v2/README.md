# Wider held-out repository evaluation set

Assembled 2026-10-12: **82 tasks from 13 repositories**, with at most 16 tasks
from one repository (19.5%). Every selected task passed two gold runs and failed
two empty runs on actual assertions, offline and within five minutes per run.
Release readiness is **READY** in `release-readiness-20261012.json`: the artifact
audit, all 13 environment reconstructions, all 82 runtime identities, and runner
integration passed. Six admission/catalog/build tests and eight routing/exclusion
tests pass. No agent inference has run on this set, and it is not a competition
holdout or promotion result.

| Repository | Tasks |
|---|---:|
| Fatal1ty/mashumaro | 4 |
| RDFLib/rdflib | 2 |
| asdf-format/asdf | 5 |
| beeware/briefcase | 11 |
| getsentry/sentry-python | 6 |
| marshmallow-code/apispec | 3 |
| mkdocs/mkdocs | 3 |
| python-wheel-build/fromager | 4 |
| reframe-hpc/reframe | 6 |
| sphinx-doc/sphinx | 9 |
| sympy/sympy | 16 |
| twisted/towncrier | 4 |
| wemake-services/wemake-python-styleguide | 9 |

## Source and exclusions

The source is the public `nebius/SWE-rebench` test split at revision
`89cdfbab4ab1bd8f5a658bb212d1b63624f4f881`. This public dataset split is unrelated
to the competition's protected tests. Source hashes, the LoRA contamination
inventory, and selection rules are in `source/provenance.json`. The release's
creation dates range from 2023-01-22 through 2025-04-02. Public-source pretraining
contamination remains possible; these dates do not establish novelty to Gemma.

All 21,336 considered instance IDs, in both naming conventions, are reserved in
`training-exclusions.json`. The LoRA selectors and sanitizers also reject the
selected repositories, including the additive roster. Existing training files
and adapters were not rewritten. The manifest retains every considered row and
its admission or exclusion reason; only `tasks.jsonl` names released tasks.

Repository identity was checked beyond spelling: `willmcgugan/textual` is now
`Textualize/textual`, and `pypa/setuptools_scm` is `pypa/setuptools-scm`. Both
repositories occur in the training inventory and are excluded. Their old
qualification receipts remain intact; six otherwise qualified setuptools-scm
tasks are not in this release. See `source/repository-alias-exclusions-20261012.json`.
The original name-only screening was insufficient and was corrected before release.

The original light-dependency roster yielded 198 candidates. The immutable
`source/expansion-20261012/` adds 94 candidates from eight declared repositories
under the same recency and patch-size rules: newest first, 1-3 changed files,
5-80 changed lines, at most 30 candidates per repository. Selection did not use
agent outcomes or task-content hand picking. `catalog.py` combines the source
revisions while retaining original exclusion metadata. No failed task was retried.

## Validation and artifacts

`tasks.jsonl` has exactly the eight competition fields, with empty `hints_text`.
Snapshots contain the unmodified base working tree and full Git ancestry ending
at `base_commit`, with no remote, post-base refs, or shared object alternates.
Gold and test patches are applied only by the actual grader in fresh sandboxes;
they do not enter snapshots or candidate prompts.

`grade_one.py` calls the unmodified swegemma 0.2.11 subprocess verifier under
`unshare -Urn`. The four independent controls are gold-1, empty-1, gold-2,
empty-2. Gold requires resolved=true, pytest exit 0, and real passing tests.
Empty requires pytest exit 1, at least one assertion failure, and zero
test/collection errors. Each whole grading process must finish below 300 seconds.
Crashes, dependency errors, timeouts, and empty collections cannot qualify.
The admission command timeout is 280 seconds to leave room for setup and teardown;
staff's separately confirmed hosted patch-verification timeout is 300 seconds.

The 82 tasks carry **328 successful admission controls**, with result and JUnit
hashes bound into `manifest.json`. Across all attempted repositories there are
154 task summaries: 88 initially qualified, 55 gold failures, three empty-control
failures, and eight infrastructure errors. Six qualified tasks were subsequently
excluded by the repository-alias audit. These are dataset validation outcomes,
not model wins or losses. All attempts and setup failures remain under `validation/`.

Dependencies were repaired only for future unattempted tasks in isolated v2
environments. Recorded repairs include missing exceptiongroup/Babel, the
setuptools version required by Briefcase's untouched base metadata, the flake8
major version required by wemake, and Sentry's OpenTelemetry package compatibility.
Logs and before/after locks are in `../handoff-20261012/heldout-v2/`.

ASDF expects an ignored generated version module. For its released snapshots,
`base_build_artifacts.py` builds the untouched base wheel offline, verifies an
empty tracked Git diff, and copies only the explicitly allowed `asdf/_version.py`.
Per-task receipts bind the base commit, wheel hash, and generated file hash.
The same mechanism was tried for Zarr, which supplied no released tasks.
No test skips, source compatibility patches, or acceptance thresholds were changed.

## Runtime and reconstruction

The validated runtime is Python 3.12.14, swegemma 0.2.11, adk-submission 0.2.13,
google-adk 1.36.1, LiteLLM 1.82.4, and pytest 8.3.5. The common harness and its
official wheel files were preserved. This checks the grader contract; it does
not claim identical hosted hardware, OS, or model-serving behavior.

`env/base-requirements.lock` pins the inherited harness. Each released repository
has a `requirements-final-2026-10-12.lock`, `rebuild.sh`, and `identity.json`;
initial setup locks are preserved. `metadata_env.py` creates one lightweight
environment per base commit and copies only distribution metadata from that
base's offline wheel. Repository code always comes from the task snapshot.
`workspace_sitecustomize.py` exposes that sandbox's source layout and activates
standard dependency hooks without changing its tests.

`env/runtime-identities.json` records all 82 actual task interpreter identities.
`check_runtime.py` rejects changed effective dependencies or verifier bytes.
`rebuild_smoke.py` reconstructs the base and all 13 repository environments in a
new directory, rebuilds one task metadata environment per repository, and compares
its imports and full identity with the validated runtime. It performs no grading
or inference. Its logs and outcomes go to `rebuild-check-20261012/`.

`dev/loop/run_local.py --heldout-set heldout-v2` selects this release explicitly.
The default remains v1. Each v2 task gets its own metadata interpreter and
subprocess sandbox, with the matching runtime check before any model startup.
FastAPI/Rich routing and the existing evaluation budgets are unchanged. Future
run records name the selected held-out set. This option prepares routing; no v2
agent run was launched during construction.

From WSL, reconstruct a new base with `bash rebuild_base.sh /new/base`, then
`HELDOUT_BASE_HARNESS=/new/base bash env/<repo>/rebuild.sh /new/repo`. Scripts refuse
to overwrite existing environments. Local wheel URLs in the base lock require
the same read-only wheel files. The current task environment root is
`/home/raydestar/gemma4-heldout-v2-20261011/envs`; relocating the release requires
consistent `WORK`, `BASE`, and routing updates, followed by identity checks.

`finalize.py` refuses to replace an existing release and enforces 80-120 tasks,
at least eight repositories, and a 20% per-repository maximum. `audit_release.py`
checks release membership, exclusions, source revisions, all control artifact
hashes, and snapshot Git boundaries. It emits a new dated audit receipt.
The completed audit is `release-audit-20261012T131933367592Z.json`.

Two initial assembly attempts failed before writing release files because a
diagnostic in the separately running guard comparison exhausted host memory.
The diagnostic ended without intervention. Streaming hashes replaced whole-file
hash reads, and assembly then completed. No validation result was rerun or changed.

V1 remains frozen. Keep v1 and v2 results separate; no amount of polishing the
manifest makes public tasks into a hidden benchmark.
