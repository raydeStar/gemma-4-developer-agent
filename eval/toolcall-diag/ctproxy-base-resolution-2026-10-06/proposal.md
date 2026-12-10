# CT-PROXY concrete setup route for parent review

No non-V25 base package or downloader was installed. No model inference ran. This bounded read-only pass found an existing authorized Linux base and matching Gemma cache artifacts, and an exact official Kagglehub downloader pin. Original19:57:57 start,21:17:57 evaluation stop and21:27:57 inclusive deadline remain unchanged.

The earlier error log contains **182 missing requirement lines covering97unique distribution names**, not97requirement lines. The current local inference base supplies65of those97names. Full41wheel overlay metadata still has35missing direct requirement edges and7version-conflict edges, mostly unused ADK/GenAI dependencies. The raw vLLM/Transformers/compressed-tensors direct requirements are satisfied. The relevant unresolved metadata constraint remains V25 xgrammar0.2.5.post1 versus Transformers5.13.1. Existing base import succeeded with xgrammar0.2.8; that does not certify the required new V25 xgrammar0.2.5.post1 import.

## Linux route

Propose a fresh isolated Python3.12.14 venv with the41exact V25 wheels, using the documented no-deps starter procedure. Reference the existing authorized .venv-inference-local-compat site-packages **after** the new venv's own site-packages using an owned .pth file, so V25 always overrides older packages. Preserve the existing environment read-only. Verify package origins and run minimal imports/pipcheck before A1; do not silently install xgrammar0.2.8 or use V28.

No base-package download is needed for this route. Estimated extra disk3.0GB for the fresh V25 overlay; referencing the existing base avoids copying about8.36GiB of currently inventoried logical package files. There are117matching targeted artifacts in /home/raydestar/gemma4-recon/uv-cache; Torch is cached as2.10.0-3-cp312-cp312-manylinux_2_28_x86_64. These pointers and METADATA/RECORD hashes establish local artifact identity, not immutable Kaggle base equivalence or full wheel-archive hashes.

Torch/version.py declares2.10.0+cu128 and CUDA12.8. Distribution METADATA is2.10.0. Torch/torchaudio/torchvision requirecp312/manylinux2.28x86_64; vLLM usescp38-abi3/manylinux2.31. Ubuntu22.04 hostglibc2.35 and existing Python3.12 satisfy those static floors. No CUDA kernel compatibility or numeric-equivalence measurement is inferred from tags.

| Package | Exact current version | Installed ABI tags |
| --- | --- | --- |
| torch | 2.10.0 | cp312-cp312-manylinux_2_28_x86_64 |
| torchaudio | 2.10.0 | cp312-cp312-manylinux_2_28_x86_64 |
| torchvision | 0.25.0 | cp312-cp312-manylinux_2_28_x86_64 |
| triton | 3.6.0 | cp312-cp312-manylinux_2_27_x86_64, cp312-cp312-manylinux_2_28_x86_64 |
| packaging | 26.3 | py3-none-any |
| numpy | 2.2.6 | cp312-cp312-manylinux_2_17_x86_64, cp312-cp312-manylinux2014_x86_64 |
| pydantic | 2.13.5 | py3-none-any |
| requests | 2.34.2 | py3-none-any |
| Jinja2 | 3.1.6 | py3-none-any |
| huggingface_hub | 1.33.0 | py3-none-any |
| nvidia-cublas-cu12 | 12.8.4.1 | py3-none-manylinux_2_27_x86_64 |
| nvidia-cuda-runtime-cu12 | 12.8.90 | py3-none-manylinux2014_x86_64, py3-none-manylinux_2_17_x86_64 |
| nvidia-cuda-nvrtc-cu12 | 12.8.93 | py3-none-manylinux2010_x86_64, py3-none-manylinux_2_12_x86_64 |
| nvidia-cudnn-cu12 | 9.10.2.21 | py3-none-manylinux_2_27_x86_64 |
| nvidia-cufft-cu12 | 11.3.3.83 | py3-none-manylinux2014_x86_64, py3-none-manylinux_2_17_x86_64 |
| nvidia-cufile-cu12 | 1.13.1.3 | py3-none-manylinux2014_x86_64, py3-none-manylinux_2_17_x86_64 |
| nvidia-curand-cu12 | 10.3.9.90 | py3-none-manylinux_2_27_x86_64 |
| nvidia-cusolver-cu12 | 11.7.3.90 | py3-none-manylinux_2_27_x86_64 |
| nvidia-cusparse-cu12 | 12.5.8.93 | py3-none-manylinux2014_x86_64, py3-none-manylinux_2_17_x86_64 |
| nvidia-cusparselt-cu12 | 0.7.1 | py3-none-manylinux2014_x86_64 |
| nvidia-nccl-cu12 | 2.27.5 | py3-none-manylinux2014_x86_64, py3-none-manylinux_2_17_x86_64 |
| nvidia-nvjitlink-cu12 | 12.8.93 | py3-none-manylinux2010_x86_64, py3-none-manylinux_2_12_x86_64 |
| nvidia-nvshmem-cu12 | 3.4.5 | py3-none-manylinux2014_x86_64, py3-none-manylinux_2_17_x86_64 |
| nvidia-nvtx-cu12 | 12.8.90 | py3-none-manylinux2014_x86_64, py3-none-manylinux_2_17_x86_64 |

Source basis: current authorized environment distribution metadata, exact WHEEL/RECORD hashes, saved September25 setup requirements/freeze/constraints and targeted local Gemma UV cache pointers. The complete package list, sources and incompatibilities are in exact-base-and-downloader-proposal.json and V25-plus-existing-inference-matrix.json. Current evidence supports a declared local CT-PROXY base; STARTER-MATCHED base identity remains unknown.

## Kagglehub route and precise access status

Propose **kagglehub1.0.2**, a stable official Kaggle-maintained release published2026-06-09, before immutable starterV2. [Official PyPI metadata](https://pypi.org/pypi/kagglehub/1.0.2/json) identifies wheel kagglehub-1.0.2-py3-none-any.whl,70645bytes, SHA256ffad2d79cfda9b06848e98cb0a4a48e286285cfba4aeadadc0b8dbd9bcadd372. Its Python requirement>=3.10 and kagglesdk>=0.1.22,<1 fit the existing Windows Kaggle SDK environment below. This is a proposed downloader pin, not a claim about Kaggle's base version. No wheel was downloaded or installed during this pass.

| Existing Windows downloader dependency | Exact version |
| --- | --- |
| kagglesdk | 0.1.37 |
| packaging | 26.3 |
| PyYAML | 6.0.3 |
| requests | 2.34.2 |
| tqdm | 4.70.1 |
| protobuf | 7.36.2 |

Use a fresh isolated Windows downloader venv, reference this authenticated base read-only, and add only the hash-pinned Hub wheel after review. Estimated new package download70645bytes, downloader environment budget10MB plus existing referenced libraries. The [pinned1.0.2documentation](https://github.com/Kaggle/kagglehub/blob/v1.0.2/README.md) supports reuse of configured CLI/legacy authentication and version-scoped/single-file downloads. No new token, login, consent or agreement has been requested or accepted.

The existing authenticated SDK successfully retrieved the exact official instance681780, version2 id897258, Apache2.0 license, size23,297,590,856bytes. Metadata access is proven; actual model-download authentication/consent is **NOT_TESTED**. There is no observed401/403model-download denial. The known Notebook-source403 remains a separate preserved stopped operation, never retried through another route.

Exact future Hub handle: google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2. Single-file downloads, if supported for this instance, can keep model-transfer/storage around21.70GiB; archive+extract could transiently require39.72GiB based on the existing19,348,664,473byte archive. These are byte-size estimates, not download-speed measurements. Hash every actual Hub-acquired file against immutable HF ca9d5250d08695be35f2d632b434938b6d4aecfe before inference; existing HF-equal files are not fake Hub cache substitutes.

## Admission decision

This exact reuse/downloader route is returned for the required parent review **before any non-V25 installation or base reuse for a new model environment**. It would preserve pinned V25 versions and production environments while declaring the local base difference. The required next check is a new isolated overlay import test with pinned xgrammar0.2.5.post1, followed by actual Hub acquisition/hash verification. Only successful imports and checkpoint provenance would permit the already specified A1/A2 probes.

This pass created no environment, installed no package, started no model or browser, and changed no production/candidate file. Owned metadata/import processes exited. Existing reports, denials and frozen evidence remain preserved. No denied Console/CIM/Notebook route, private session, reference/test patch or hidden test was accessed. No clock was reset.
