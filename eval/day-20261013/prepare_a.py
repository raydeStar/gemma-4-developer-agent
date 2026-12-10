"""Freeze today's declared candidate and bounded parser evidence, without inference."""
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools/parser_repro"))
from reproduce import DELIM, run_case


def hashes(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def main():
    source = ROOT / "submissions/bf-locate"
    candidate = ROOT / "submissions/v4-locate-guard"
    assert not candidate.exists(), "Existing candidate preserved; the seal is already set."
    source_hashes = hashes(source)
    shutil.copytree(source, candidate, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    guard = ("Terms must be plain names or words only. Do not include brackets, quotes, "
             "parentheses, backticks, or code in any term. Use the identifier alone instead of a call expression.")
    prompt = candidate / "prompts/system.md"
    text = prompt.read_text(encoding="utf-8")
    text = text.replace("36 tool calls", "28 tool calls")
    text = text.replace("one per list item (for example", "one per list item. " + guard + " For example")
    text = text.replace("ValueError and irradiance.py).", "ValueError and irradiance.py.")
    prompt.write_text(text, encoding="utf-8", newline="\n")
    skill = candidate / "skills/locate/SKILL.md"
    text = skill.read_text(encoding="utf-8")
    text = text.replace("one per list item.", "one per list item. " + guard)
    skill.write_text(text, encoding="utf-8", newline="\n")
    cfg = candidate / "eval_config.yaml"
    cfg.write_text(cfg.read_text().replace("max_tool_calls: 36", "max_tool_calls: 28"), newline="\n")
    (candidate / "DERIVED_FROM.md").write_text(
        "# v4-locate-guard\n\n2026-10-13 owner-command derivative of bf-locate: plain-term parser guidance "
        "and 28 tool calls / 8 minutes. Existing edit guard, scripts, model and sampling preserved.\n", encoding="utf-8")
    terms = [["Location.get_clearsky", "ValueError", "irradiance.py"],
             ["parse_config", "missing value", "output_file"], ["None", "return_type", "routing.py"]]
    cases = []
    for group in terms:
        for mode in ("special-token-strings", "bare-words"):
            quote = (lambda value: DELIM + value + DELIM) if mode == "special-token-strings" else (lambda value: value)
            raw = ("skill_name:" + DELIM + "locate" + DELIM + ",file_path:" + DELIM + "scripts/locate.py" + DELIM
                   + ",args:[" + ",".join(quote(t) for t in group) + "]")
            expected = {"skill_name": "locate", "file_path": "scripts/locate.py", "args": group}
            case = {"function": "args", "raw": raw, "expected": expected}
            cases.append({"mode": mode, "terms": group, **run_case(case)})
    assert all(row["status"] == "RETURNED" for row in cases), cases
    assert all(row["roundtrip"] for row in cases if row["mode"] == "special-token-strings"), cases
    routes = json.loads((ROOT / "eval/heldout/routing.json").read_text())
    tasks = list(routes)
    assert len(tasks) == len(set(tasks)) == 54
    policy = json.loads((ROOT / "experiments/process-v1/policy.json").read_text())
    split = json.loads((ROOT / "official/competition/experiment-split-v1.json").read_text())
    excluded = set(policy["excluded_task_ids"])
    excluded.update(row["instance_id"] for key in ("confirmation", "singleton_sentinel") for row in split["splits"][key])
    assert not excluded.intersection(tasks)
    archive = OUT / "v4-locate-guard.zip"
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as z:
        for rel in hashes(candidate):
            z.write(candidate / rel, rel)
    assert hashes(source) == source_hashes
    receipt = {
        "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "authorization": "CODEX_COMMAND_2026-10-13.md, explicitly invoked by owner",
        "source": str(source.relative_to(ROOT)), "source_members": source_hashes,
        "candidate": str(candidate.relative_to(ROOT)), "candidate_members": hashes(candidate),
        "archive": str(archive.relative_to(ROOT)), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "parser_cases": cases, "parser_file_sha256": hashlib.sha256((ROOT / "tools/parser_repro/extracted_parser.py").read_bytes()).hexdigest(),
        "parser_limit": "Representative bounded CPU checks; prompt guidance cannot guarantee future generated syntax.",
        "tasks": tasks, "routing_sha256": hashlib.sha256((ROOT / "eval/heldout/routing.json").read_bytes()).hexdigest(),
        "calibration_members": hashes(ROOT / "submissions/ext-budgetfit-v5"),
        "exact_engine_control_members": hashes(ROOT / "submissions/v4-editguard"),
        "local_harness": "0213live", "time_scale": 2.5, "colab_unit_cap": 20,
        "upload_authorized": False, "deletion_authorized": False,
    }
    (OUT / "a-freeze.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"archive_sha256": receipt["archive_sha256"], "tasks": len(tasks), "parser_cases": cases}, indent=2))


if __name__ == "__main__":
    main()
