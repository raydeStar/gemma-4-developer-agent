"""Generate two dependency roots from immutable supplied wheel metadata."""

from email.parser import BytesParser
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile


def main():
    official = Path(__file__).resolve().parents[1]
    output = official / "setup"
    output.mkdir(exist_ok=True)
    wheelhouse = Path("/home/raydestar/gemma4-recon/wheelhouse")
    if wheelhouse.resolve() != (official / "wheelhouse").resolve():
        raise SystemExit("Project wheelhouse link does not point to the inspected artifacts")
    packages = {}
    for path in sorted(wheelhouse.glob("*.whl")):
        with zipfile.ZipFile(path) as archive:
            name = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
            metadata = BytesParser().parsebytes(archive.read(name))
        normalized = re.sub(r"[-_.]+", "-", metadata["Name"]).lower()
        packages[normalized] = {"name": metadata["Name"], "version": metadata["Version"], "path": path}
    constraints = [f"{item['name']} @ {item['path'].as_uri()}" for item in packages.values()]
    # The official vLLM ABI pins also keep the harness's torchvision import consistent.
    constraints.extend(["torch==2.10.0", "torchvision==0.25.0", "torchaudio==2.10.0"])
    (output / "official-wheel-constraints.txt").write_text("\n".join(constraints) + "\n", encoding="utf-8")
    compatibility_constraints = [line for line in constraints if not line.lower().startswith("xgrammar @")]
    compatibility_constraints.append("xgrammar==0.2.8")
    (output / "inference-local-compat.constraints.txt").write_text(
        "\n".join(compatibility_constraints) + "\n", encoding="utf-8")
    roots = {
        "harness": ["swegemma", "adk-submission", "adk-eval-core", "google-adk", "google-genai", "transformers"],
        "inference": ["vllm", "transformers"],
        "inference-local-compat": ["vllm", "transformers"],
    }
    for role, names in roots.items():
        lines = [f"{name} @ {packages[name]['path'].as_uri()}" for name in names]
        (output / f"{role}.in").write_text("\n".join(lines) + "\n", encoding="utf-8")
    receipt = {"python": sys.version, "roots": roots,
               "approved_local_deviation": {"profile": "inference-local-compat-v1", "xgrammar": "0.2.8", "supplied_xgrammar": "0.2.5.post1",
                                            "reason": "Supplied xgrammar requires Transformers <5; upstream 0.2.8 removes that upper bound and fits vLLM's >=0.1.32,<1 range. User approved on 2026-09-25.",
                                            "source": "https://pypi.org/project/xgrammar/0.2.8/"},
               "reason": "Official ADK and supplied metrics/OTel requirements conflict in one environment; use separate HTTP-connected processes without overriding package metadata.",
               "files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in output.glob("*.in")}}
    (output / "environment-inputs.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print("Prepared separate harness and inference roots. No dependency disguises employed.")


if __name__ == "__main__":
    main()
