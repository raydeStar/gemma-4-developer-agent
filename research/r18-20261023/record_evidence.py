"""Bind this research to existing files; the GPU may keep its afternoon off."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def main():
    out = Path(__file__).resolve().parent
    root = out.parents[1]
    panel = root / "eval/dev-loop/20261023-1032-independent-pairs"
    frozen = json.loads((panel / "freeze.json").read_text(encoding="utf-8"))
    mismatches = []
    for relative, expected in frozen["files"].items():
        path = panel / relative
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            mismatches.append(relative)
    if mismatches:
        raise RuntimeError(f"Historical input freeze changed: {mismatches}")

    relatives = [
        "AGENTS.md", "DEV_LOOP.md", "PROMOTION_POLICY.md", "CONFIDENCE_RUBRIC.md",
        "eval/dev-loop/20261023-1032-independent-pairs/READOUT_2026-10-23.txt",
        "eval/dev-loop/20261023-1032-independent-pairs/certification.json",
        "eval/dev-loop/20261023-1032-independent-pairs/freeze.json",
        "research/r17-20261023/miss-audit.json",
        "research/r17-20261023/MISSED_DEFECTS_AND_NEXT_TEST_2026-10-23.txt",
        "research/r17-20261023/PROPOSED_PROBE_PROMPT.txt",
        "research/r11-v2-failure-taxonomy-20261018.md",
        "research/r3-fix-precision-20261015.md",
        "research/candidate-grades-20261017.md",
        "research/repro-tests-2026-10-09.md",
        "research/external-leads-2026-10-14.md",
        "submissions/ext-budgetaware-v2/prompts/system.md",
        "submissions/ext-budgetaware-v2/configs/sampling.yaml",
        "submissions/ext-budgetaware-v2/agent.yaml",
        "eval/dev-loop/20261022-1838-source-ranges/official-HARNESS_README.md",
        "eval/dev-loop/full54-v5i-vs-v5d-20261015/dataset/"
        "v5i-verify__skills-SLASH-verify-fix-SLASH-scripts-SLASH-diffcheck.py",
        "scratch/v25-compile-20261007T2136-r3/reproducer-fidelity-v1/agent.yaml",
        "research/r18-20261023/RESEARCH_READOUT_2026-10-23.txt",
    ]
    cases = {"docformatter_177", "jinja_1665", "RDT_977", "flask_4575", "packaging_73"}
    index = json.loads((panel / "packet-index.private.json").read_text(encoding="utf-8"))
    issue_bindings = []
    for row in index:
        if row["task"] not in cases:
            continue
        cases.remove(row["task"])
        relative = f"eval/dev-loop/20261023-1032-independent-pairs/packets/{row['packet']}/issue.txt"
        relatives.append(relative)
        issue_bindings.append({"task": row["task"], "issue_file": relative})
    if cases:
        raise RuntimeError(f"Missing issue provenance: {sorted(cases)}")

    record = {
        "utc": datetime.now(timezone.utc).isoformat(),
        "scope": "research and file integrity only; no task execution",
        "inference_calls": 0,
        "gpu_allocations": 0,
        "training": False,
        "uploads": 0,
        "cpu_behavioral_replays": 0,
        "historical_freeze_files_checked": len(frozen["files"]),
        "historical_freeze_mismatches": mismatches,
        "issue_bindings": issue_bindings,
        "source_sha256": {
            relative: hashlib.sha256((root / relative).read_bytes()).hexdigest()
            for relative in relatives
        },
        "assessment": {
            "direct_evidence": 3, "independent_corroboration": 4,
            "shippability_parity": 3, "risk_adjusted_value": 2,
            "generalization": 3, "total": 15, "band": "research_only",
            "high_confidence": False,
        },
        "next_step": "CPU contract coverage and cost audit, not executed",
    }
    with (out / "evidence-bindings.json").open("x", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)
        handle.write("\n")
    print(f"Bound {len(relatives)} sources; {len(frozen['files'])} frozen inputs unchanged. "
          "No new run: the witnesses remain under glass.")


if __name__ == "__main__":
    main()
