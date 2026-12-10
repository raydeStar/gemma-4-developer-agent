# CT-PROXY starter-procedure resumption — installed, runtime blocked

All 41 exact V25 wheels installed successfully using the captured starter In[1] command, with **--no-deps --force-reinstall**. The current blocker is the missing starter base environment: vLLM and compressed-tensors cannot import torch, and Transformers cannot import packaging. No A1/A2 model load, CT replay or viability generation was attempted.

This supersedes the first report's interpretation of the normal resolver failure as the immediate setup stop. That failure remains preserved. The newly supplied evidence shows that Notebook V2 deliberately bypasses dependency resolution when overlaying its 41 wheels on an existing Kaggle base. The metadata conflict still exists; its presence alone does not establish a runtime failure under the starter's procedure.

## Procedure and evidence

The parent supplied already-captured official [Notebook V2](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent?scriptVersionId=353282641), scriptVersionId353282641, Cell **In[1]**:

    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--no-deps', '--force-reinstall', *wheels], check=True)

Saved output reports Installing41wheels and Wheelhouseinstallationcomplete. Parent also supplied the staging details: source /kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse, symlinks under /tmp/wheelhouse, skip filenames containing cutlass, restore stripped +cu128 filename tags, sort the wheel list, and invalidate import caches afterward. No new fetch of the denied Notebook API or alternative access to that chat/session occurred. The complete base-package inventory remains uncaptured.

The new isolated environment used the existing standalone Linux Python3.12.14, at /tmp/ctproxy-runtime-resume-2026-10-06/env. Its bundled ensurepip supplied pip25.0.1 without fetching a bootstrap package. All41 downloaded V25 SHA256 hashes were rechecked before installation. All41 resulting distribution versions matched the wheel METADATA versions. No package metadata, pinned version or earlier environment was modified.

The install passed the sorted41 source wheel paths directly rather than using symlink staging. The actual V25 file set contained no cutlass filename, no cu128 filename marker and no local +version tag, so no file was skipped or renamed. Separate fresh processes performed the import probes, with no persistent kernel import cache reused. This path difference is recorded, rather than claiming every staging statement ran. See starter-staging-and-installed-version-audit.json.

Actual command receipts are in setup-receipt.json. Installation exit0, measured30.718seconds; pip-check exit1; package-list exit0; vLLM, Transformers and compressed-tensors import probes each exit1. The whole owned controller exited0 after retaining those negative results.

## Exact current blockers

| Probe | Immediate failure | Source evidence |
| --- | --- | --- |
| vLLM import | ModuleNotFoundError: No module named torch | minimal-vllm-import.log:6–8, installed vllm/env_override.py:87 |
| Transformers import | ModuleNotFoundError: No module named packaging | minimal-transformers-import.log:7–9, installed transformers/utils/__init__.py:19 |
| compressed-tensors import | ModuleNotFoundError: No module named torch | minimal-compressed-tensors-import.log:7–9, installed compressed_tensors/compressors/base.py:7 |
| Metadata check | 97 distinct missing distributions; retained xgrammar/Transformers conflict | pip-check.log:1–183; missing-base-dependencies.json |
| Fresh Kaggle model V2 acquisition | kagglehub absent; not supplied in V25 | dependency-module-presence.log:1 and first V25 dependency inventory |

pip-check.log:183 reports xgrammar0.2.5.post1 requiring transformers>=4.38.0,<5 while installed Transformers is5.13.1. This is reported separately from the immediate import blockers. V25 declares torch2.10.0, torchaudio2.10.0 and torchvision0.25.0 as vLLM dependencies, but supplies none of those wheels. Presence probes also found numpy, pydantic, requests and jinja2 absent. The machine inventory lists every missing distribution and its exact V25 Requires-Dist declarations; it does not invent base pins from filenames or install arbitrary upgrades.

**Runtime admission remains BLOCKED.** The current scope supplies no captured starter base-package inventory or matching permitted base artifacts from which those missing dependencies can be established. No prior compatibility environment was substituted, no xgrammar version was replaced and no V28 wheel was installed.

The requested fresh model download through kagglehub also remains NOT_EXECUTED. Existing weights/tokenizer/template/config files equal the immutable HF revision, as proved in the preserved first report, but that does not establish the requested new Kagglehub V2 provenance. No model result was produced before this requirement was met.

## Actual installed parser evidence

Before cleanup, the installed files below were read and compared byte-for-byte with their V25 wheel members. Copies are preserved under installed-source/ and SHA256 bindings are in installed-parser-evidence.json.

    /tmp/ctproxy-runtime-resume-2026-10-06/env/lib/python3.12/site-packages/vllm/tool_parsers/gemma4_tool_parser.py
    /tmp/ctproxy-runtime-resume-2026-10-06/env/lib/python3.12/site-packages/vllm/tool_parsers/abstract_tool_parser.py
    /tmp/ctproxy-runtime-resume-2026-10-06/env/lib/python3.12/site-packages/vllm/tool_parsers/utils.py

Installed gemma4_tool_parser.py:6–16 describes the native envelope. Its exact argument-parser functions at :85 and string-boundary handling at :141–151 were executed on two harmless CPU fixtures by compiling only those unmodified function AST nodes and the installed string-delimiter constant. No vLLM module, missing dependency substitute, GPU operation or schema/grader path was invoked.

| Fixture | Actual installed argument-function result |
| --- | --- |
| Three strings, each correctly enclosed by the native special quote | filepath=demo.txt, old_string=alpha, new_string=beta; all three fields present |
| Backtick-comma replacing the new_string closing delimiter | filepath and new_string only; old_string absent |

This demonstrates installed native string-argument boundary behavior. It does not certify full ChatCompletionRequest extraction, streaming parsing, schema enforcement or CT model behavior; those require a working runtime. The complete native-fixture inputs and results are retained in installed-parser-evidence.json. No hidden test or reference/test patch was used.

## Replay, fidelity and viability

Every result below is **CT-PROXY NOT_EXECUTED**, never FAIL/OOM or probability zero. STARTER-MATCHED is not certified because base/runtime admission and fresh Kagglehub provenance remain incomplete. The unrelated uncertainty about scoring deployment does not alone determine this status. Python major/minor3.12 matches the starter evidence; its patch version remains unknown.

| Stage | Completed |
| --- | ---: |
| A1 GPU-only model loads | 0 |
| Optional A1 text-only retry | 0 |
| A2 CPU-offload model loads | 0 |
| Primary failure-original forwards | 0/7 |
| Derived C01 sensitivity forwards | 0/5 |
| Clean-control forwards | 0/5 |
| Realistic16k prefill /1k generation | 0 |
| Full40turn task episodes | 0 |

The full17row bound cohort, original request/messages/tools hashes and partial native assistant prefixes remain exactly as in the first evidence package. The five substitutions are derived sensitivities retaining C02 continuation, not independent trajectories. No additional failure was selected. These contexts were locally generated, not estimates of hosted incidence. No CT rendering or token ID identity was fabricated from the saved GGUF rendering.

The separately audited B00/C01/C02 historical requests all requested thinking enabled with4096budget; actual budget enforcement was not proven by request fields. Starter In[1] is now specifically cited for installation; parent-reported In[5] output still supports Python3.12. Other configuration-cell indices remain unprovided. The first report retains the checkpoint/template hashes and the separately reported starter generation/server settings.

CT prefill/decode throughput, peak VRAM, maximum achievable context and smallest viable offload remain UNKNOWN. The unchanged A1/A2 finite plan is preserved. A40turn calculation consuming4096thinking tokens each turn would require163840thinking tokens of decode before visible answers and tool work. Retaining all thoughts would exceed32768context; stripping prior thoughts and preserving a prefix cache changes both retained history and prefill cost. Without a measured CT rate, there is no numeric wall-time estimate.

The four-prompt local/Kaggle4L4 fingerprint files remain DRAFT_ONLY and unexecuted. They request greedy raw top20 probabilities over64positions per prompt, including a native multi-string edit descriptor; no tool executes. Their identical script body and earlier identity manifest remain in the first package, included unchanged in this evidence bundle. The new runtime-admission.json binds the supplied In[1] command excerpt but keeps status BLOCKED. No fingerprint notebook was uploaded. The planning20wall-minute reservation corresponds to80L4 device-minutes; measured duration and quota accounting remain unknown.

## Budget, cleanup and next prerequisite

Original clock19:57:57UTC and90minute inclusive deadline21:27:57UTC were retained; no fresh clock or budget was created on resumption. Evaluation stop21:17:57 remains unchanged. C-drive free space after installation was92,652,699,648bytes, about86.3GiB, with observed growth about4.1GiB from the original snapshot. The30GiB reserve and50GiB additional-disk ceiling were respected. Wheel content expands to2,889,871,718bytes. No weight/image/base-package download occurred.

The new environment was removed at20:31:48.883UTC after preserving its install, dependency, import and installed-parser evidence. cleanup-receipt.json confirms removal. Earlier environments, candidates, model files, denials, first resolver failure, first report and frozen artifacts remain unmodified. No model process was created; no GPU inference, grader, browser, container launch, permission change or submission occurred. No hidden test, holdout, private session or prohibited patch was read.

The concrete prerequisite is a captured starter base-package inventory with permitted matching artifacts, or a separately authorized explicit local base profile, plus the required Kagglehub model V2 acquisition. That would resolve setup before the already specified A1/A2 experiment. These results do not support another C02 prompt variation, a CT probability claim or a memory-fit conclusion.

Deliverables: this report, ctproxy-resume-evidence.zip, the complete97dependency inventory, actual installed parser source/fixtures, setup and cleanup receipts, and the preserved first evidence package. Project/Library copies and the final cumulative stop timestamp are recorded separately after delivery.
