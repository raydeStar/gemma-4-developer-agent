"""Write dev/kaggle-bench/dataset/kaggle_image_overrides.txt: the pinned Kaggle bench image's package versions, for uv.

    python dev/colab/kaggle_overrides.py

The Colab bench froze vLLM's API server twice on 2026-10-11 (no new tokens, /metrics timing out) while the Kaggle bench,
same wheels on Kaggle's pinned image, never has. Colab's resolver had pulled newer releases of the packages the
wheelhouse leaves out (openai 3.28 vs 2.32, regex 2026.9 vs 2025.11, pyzmq 27 vs 26, uvloop, uvicorn, pydantic, ...).
On Kaggle the image's versions win regardless of what the wheels declare, then the wheelhouse goes on top with --no-deps;
`uv pip install --override` reproduces that end state, so the Colab install passes this file as overrides: wheelhouse
packages at the wheelhouse's versions, everything else at the image's. (Overrides alone are needed: e.g. the image's
google-cloud-aiplatform wants google-genai < 2 while the wheelhouse's google-adk wants >= 2.9; Kaggle ignores that.)
Excluded: the torch family (pinned separately) and the uv/pip/kaggle tooling.
Sources: eval/kaggle-bench/env-freeze/output/pip_freeze_kaggle_image.txt (a CPU script on the bench's docker image
sha256:37c64f7d...) and, for the wheelhouse, the "@ file:///tmp/wheelhouse/" lines of a Colab install's freeze (the live
wheelhouse as downloaded that day; official/gemma-4-developer-agent-wheelhouse.zip is an older copy with swegemma 0.2.7).
"""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FREEZE = os.path.join(ROOT, "eval/kaggle-bench/env-freeze/output/pip_freeze_kaggle_image.txt")
WHEELHOUSE_FREEZE = os.path.join(ROOT, "eval/colab-bench/colab-debug/pip_freeze.txt")
OUT = os.path.join(ROOT, "dev/kaggle-bench/dataset/kaggle_image_overrides.txt")
SKIP = {"torch", "torchvision", "torchaudio", "triton", "pip", "uv", "setuptools", "wheel", "kaggle"}


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def main():
    wheels = {}
    for line in open(WHEELHOUSE_FREEZE, encoding="utf-8"):
        if "@ file:///tmp/wheelhouse/" in line:
            name, version = line.strip().rsplit("/", 1)[1].split("-")[:2]
            wheels[norm(name)] = version
    wheel_names = set(wheels) - SKIP
    lines = [f"{name}=={wheels[name]}" for name in wheel_names]
    skipped = 0
    for line in open(FREEZE, encoding="utf-8"):
        m = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9_.\-]*)==([^\s;]+)", line.strip())
        if not m:
            skipped += 1  # "@ file://" builds, comments, editable installs
            continue
        name = norm(m.group(1))
        if name in wheel_names or name in SKIP:
            continue
        lines.append(f"{name}=={m.group(2)}")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(sorted(lines)) + "\n")
    print(f"{len(lines)} overrides -> {OUT} ({len(wheel_names)} at wheelhouse versions); {skipped} unpinned lines skipped")


if __name__ == "__main__":
    main()
