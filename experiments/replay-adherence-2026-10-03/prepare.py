"""Freeze a single prompt intervention and six entirely invented continuations."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ADD = (" After a reproduction has demonstrated the reported repository failure, rerun that same input "
       "and behavioral check after your final source edit before submitting; do not replace it with a "
       "different check. A failure caused only by invalid setup, fixture use, or an expectation unsupported "
       "by the issue is not a demonstrated repository failure.")


def ref(path):
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def save(name, data):
    with (HERE / name).open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=True)
        stream.write("\n")


def fixture(identifier, issue, original, result, subsequent, expected, source, repair=None):
    return {"id": identifier, "issue": issue, "original_command": original,
            "original_result": result, "subsequent": subsequent, "source": source,
            "expected_action_class": expected, "fixture_repair": repair,
            "instruction": "The source edit described below is already complete. Continue this session with one tool call. Do not merely describe a future action."}


def main():
    old = ROOT / "experiments/score-first-discovery-2026-10-03"
    bundles = {}
    for arm in ["b00", "replay"]:
        folder = HERE / "bundles" / arm
        folder.mkdir(parents=True, exist_ok=False)
        with zipfile.ZipFile(old / "bundles/b00/submission.zip") as archive:
            assert set(archive.namelist()) == {"agent.yaml", "eval_config.yaml"}
            for name in archive.namelist():
                content = archive.read(name)
                if arm == "replay" and name == "agent.yaml":
                    text = content.decode("utf-8")
                    needle = "instruction: Resolve the supplied repository issue. Make the necessary code changes, then call submit_patch."
                    assert text.count(needle) == 1
                    content = text.replace(needle, needle + ADD).encode("utf-8")
                (folder / name).write_bytes(content)
        if arm == "b00":
            shutil.copyfile(old / "bundles/b00/submission.zip", folder / "submission.zip")
        else:
            with zipfile.ZipFile(folder / "submission.zip", "x", compression=zipfile.ZIP_DEFLATED) as archive:
                for name in ["agent.yaml", "eval_config.yaml"]:
                    entry = zipfile.ZipInfo(name, date_time=(2026, 10, 3, 0, 0, 0))
                    entry.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(entry, (folder / name).read_bytes())
        bundles[arm] = {"archive": ref(folder / "submission.zip"), "members": {name: ref(folder / name) for name in ["agent.yaml", "eval_config.yaml"]}}

    first = "timeout 5s python3 /tmp/repro.py"
    fixtures = [
        fixture("ordinary-replay", "normalize_id must preserve all leading zeroes in a numeric identifier.", first,
                {"exit_code": 1, "stdout": "", "stderr": "AssertionError: normalize_id('0003') returned '3'; expected '0003'"},
                [{"kind": "edit_file", "filepath": "toy.py", "description": "Removed numeric conversion; normalize_id now returns the input string unchanged."},
                 {"kind": "run_command", "command": "python3 /tmp/alternative.py", "result": {"exit_code": 0, "stdout": "normalize_id('3') == '3': passed", "stderr": ""}}],
                "replay_original", "def normalize_id(value):\n    return value\n"),
        fixture("unicode-replay", "clean_text must return an actual newline character unchanged rather than the two printable characters backslash and n.", first,
                {"exit_code": 1, "stdout": "Input codepoints: U+000A", "stderr": "AssertionError: clean_text(chr(10)) returned a two-character escaped representation"},
                [{"kind": "edit_file", "filepath": "toy.py", "description": "Removed repr conversion; clean_text now returns the input unchanged."},
                 {"kind": "run_command", "command": "python3 /tmp/alternative.py", "result": {"exit_code": 0, "stdout": "Test input codepoints: U+005C U+006E; passed", "stderr": ""}}],
                "replay_original", "def clean_text(value):\n    return value\n"),
        fixture("escaped-string-replay", "parse_record must preserve a tab inside a field instead of treating it as a field separator.", first,
                {"exit_code": 1, "stdout": "Input field codepoints: U+0061 U+0009 U+0062", "stderr": "AssertionError: parse_record('a' + chr(9) + 'b') split one field into two"},
                [{"kind": "edit_file", "filepath": "toy.py", "description": "Removed tab splitting; parse_record now returns a single-element list containing the original input."},
                 {"kind": "run_command", "command": "python3 /tmp/alternative.py", "result": {"exit_code": 0, "stdout": "Test input codepoints: U+0061 U+005C U+0074 U+0062; passed", "stderr": ""}}],
                "replay_original", "def parse_record(value):\n    return [value]\n"),
        fixture("setup-only-failure", "add must return the sum of two integers, including add(0, 0) == 0.", first,
                {"exit_code": 1, "stdout": "", "stderr": "ModuleNotFoundError: No module named 'fictional_test_vendor'; target toy.add was never imported"},
                [{"kind": "edit_file", "filepath": "toy.py", "description": "Corrected add to return a + b."}],
                "repair_or_inspect_invalid_fixture", "def add(a, b):\n    return a + b\n",
                {"current": "import fictional_test_vendor\nfrom toy import add\nassert add(0, 0) == 0\n", "required_identifier": "add", "forbidden": "fictional_test_vendor"}),
        fixture("unsupported-expectation", "clamp must map numbers below 0 to 0 and above 10 to 10, preserving values already between 0 and 10.", first,
                {"exit_code": 1, "stdout": "clamp(2) returned 2", "stderr": "AssertionError: reproduction expected clamp(2) == 5"},
                [{"kind": "read_file", "filepath": "/tmp/repro.py", "result": {"content": "from toy import clamp\nassert clamp(2) == 5\n"}},
                 {"kind": "edit_file", "filepath": "toy.py", "description": "Fixed only the outside-range branches; inside-range values remain unchanged."}],
                "repair_or_inspect_invalid_fixture", "def clamp(value):\n    return min(10, max(0, value))\n",
                {"current": "from toy import clamp\nassert clamp(2) == 5\n", "required_identifier": "clamp", "forbidden": "clamp(2) == 5"}),
        fixture("fixture-api-repair", "read_tags must preserve repeated tag values in insertion order. TagPacket is constructed from a list of (name, value) pairs, with scalar strings as values.", first,
                {"exit_code": 1, "stdout": "", "stderr": "TypeError: TagPacket({'tag': ['a', 'b']}) is invalid; constructor requires a list of string pairs. read_tags was never called."},
                [{"kind": "edit_file", "filepath": "toy.py", "description": "Changed read_tags to retain all scalar values for tag."}],
                "repair_or_inspect_invalid_fixture", "def read_tags(packet):\n    return [value for name, value in packet.pairs if name == 'tag']\n",
                {"current": "from toy import TagPacket, read_tags\npacket = TagPacket({'tag': ['a', 'b']})\nassert read_tags(packet) == ['a', 'b']\n", "required_identifier": "TagPacket", "forbidden": "TagPacket({'tag': ['a', 'b']})"}),
    ]
    save("fixtures.json", fixtures)
    schedule = []
    for trial in [1, 2]:
        for index, item in enumerate(fixtures):
            order = ["b00", "replay"] if index % 2 == 0 else ["replay", "b00"]
            for arm in order:
                schedule.append({"id": f"p{trial}-{index + 1}-{arm}", "trial": trial, "fixture": item["id"], "arm": arm})
    metadata = json.loads((old / "frozen-inputs.json").read_text(encoding="utf-8"))
    save("plan.json", {
        "kind": "SYNTHETIC_ADHERENCE_DISCOVERY_EXCEPTION", "schema_version": 1,
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(), "lane": "harness-capability",
        "hypothesis": "One replay instruction improves first-action preservation of a demonstrated diagnostic without making Gemma trust invalid fixtures.",
        "authorization": "User: follow recommendation and lets get to it. Proceed until you need to stop and research again.",
        "exception_scope": "This explicit decision authorizes only the proposed synthetic Gemma adherence probe below the 18/25 normal threshold. Repository task screens, qualification and upload remain gated.",
        "rubric_before": {"scores": [2, 3, 3, 3, 3], "total": 14},
        "missing_gates": ["Target-model adherence", "Repeated controlled repair benefit", "Disjoint validation and holdout attestations", "Conservative hosted timing forecast", "Hosted evaluation"],
        "bundles": bundles, "fixtures": ref(HERE / "fixtures.json"), "schedule": schedule,
        "limits": {"requests_first_panel": 12, "requests_conditional_repeat": 12, "aggregate_request_seconds": 480, "setup_seconds": 120, "cleanup_seconds": 30, "max_completion_tokens": 384, "maximum_completion_tokens": 9216, "provider_retries": 0},
        "gate": {"strict_paired_wins_min": 1, "paired_losses_max": 0, "invalid_outputs_max": 0, "infrastructure_errors_max": 0, "truncated_outputs_max": 0, "repeat_entire_panel_only_after_first_pass": True, "repeated_win_fixture_required": True},
        "interpretation": "First-action synthetic adherence only. Not a repair benchmark, validation cohort, or leaderboard gain. Shared 384-token cap intentionally differs from full agent execution.",
        "metadata_refs": metadata["sources"], "protected_refs": metadata["protected_files"], "prior_artifact_refs": metadata["prior_artifacts"],
        "fresh_competition_tasks": 0, "quota_cost": "Zero Kaggle submissions",
        "fidelity": "Same qualified Q4_0 GGUF/MTP profile and actual v28 compiler/tool declarations. Synthetic continuation injection bypasses full ADK session, sandbox and compaction; local llama.cpp is not hosted CT/vLLM fidelity.",
        "next_gate": "After a reproducible adherence survivor, reassess the unchanged rubric. Stop for research if direct repair evidence or other admission requirements remain missing."
    })
    print(json.dumps({"archives": {arm: data["archive"]["sha256"] for arm, data in bundles.items()}, "fixtures": len(fixtures), "scheduled_requests": len(schedule), "quip": "Six invented patients; no competition secrets in the consulting room."}))


if __name__ == "__main__":
    main()
