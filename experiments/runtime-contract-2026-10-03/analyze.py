"""Bind synthetic receipts to public source and shared dependency bytes."""
import hashlib
import importlib.metadata
import json
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def responses(observed):
    return [json.loads(entry["tool_result"]) for entry in observed.get("trace", [])
            if entry["event_type"] == "tool_response" and entry["tool_name"] == "read_file"]


def main():
    profiles = {name: json.loads((HERE / f"{name}-r3.json").read_text()) for name in ["archived", "v28"]}
    assert profiles["archived"]["probe_sha256"] == profiles["v28"]["probe_sha256"] == digest(HERE / "probe.py")
    assert profiles["archived"]["dependencies"] == profiles["v28"]["dependencies"]
    pairs = []
    for old, new in zip(profiles["archived"]["cases"], profiles["v28"]["cases"], strict=True):
        assert old["id"] == new["id"]
        pairs.append({"id": old["id"], "archived": old["status"], "v28": new["status"],
                      "changed": old["status"] != new["status"]})
    comparison = json.loads((HERE / "source-comparison.json").read_text())
    source_files = []
    members = {
        "adk_submission": ["adk_submission/resolvers/generation.py"],
        "swegemma": ["swegemma/tools/workspace.py", "swegemma/tools/base.py", "swegemma/harness/agent_runner.py"],
    }
    for package in comparison["packages"]:
        for profile, field in [("archived", "archived_path"), ("v28", "v28_path")]:
            wheel = ROOT / package[field]
            assert digest(wheel) == package[f"{profile}_sha256"]
            with zipfile.ZipFile(wheel) as archive:
                for member in members.get(package["package"], []):
                    target = HERE / "public-sources" / profile / Path(member).name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    data = archive.read(member)
                    with target.open("xb") as stream:
                        stream.write(data)
                    source_files.append({"profile": profile, "wheel_member": member,
                                         "path": target.relative_to(HERE).as_posix(), "sha256": digest(target)})
    dependency_checks = []
    for name, wheel_name in [
        ("google-adk", "google_adk-1.36.1-py3-none-any.whl"),
        ("google-genai", "google_genai-2.11.0-py3-none-any.whl"),
        ("adk-eval-core", "adk_eval_core-0.1.0-py3-none-any.whl"),
    ]:
        dist = importlib.metadata.distribution(name)
        wheel = ROOT / "official/wheelhouse" / wheel_name
        checks = []
        with zipfile.ZipFile(wheel) as archive:
            for member in archive.namelist():
                if not member.endswith(".py"):
                    continue
                installed = Path(dist.locate_file(member))
                expected = hashlib.sha256(archive.read(member)).hexdigest()
                actual = digest(installed) if installed.is_file() else None
                checks.append({"member": member, "wheel_sha256": expected, "installed_sha256": actual,
                               "matches": actual == expected})
            if name == "google-adk":
                for member in ["google/adk/flows/llm_flows/functions.py", "google/adk/models/lite_llm.py"]:
                    target = HERE / "public-sources" / "shared" / Path(member).name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as stream:
                        stream.write(archive.read(member))
                    source_files.append({"profile": "shared", "wheel_member": member,
                                         "path": target.relative_to(HERE).as_posix(), "sha256": digest(target)})
        assert all(row["matches"] for row in checks), name
        dependency_checks.append({"package": name, "version": dist.version, "wheel_sha256": digest(wheel),
                                  "checked_python_members": len(checks), "all_match": True, "members": checks})
    details = {}
    for name, receipt in profiles.items():
        indexed = {case["id"]: case for case in receipt["cases"]}
        compaction = indexed["compaction_and_tool_continuation"]["observed"]
        normal = indexed["normal_tool_and_patch"]["observed"]
        direct_responses = []
        for request in normal["model_requests"]:
            for content in request:
                for part in content.get("parts", []):
                    if part.get("function_response", {}).get("name") == "read_file":
                        direct_responses.append(part["function_response"]["response"])
        details[name] = {
            "counts": dict(Counter(case["status"] for case in receipt["cases"])),
            "blocked_operations": receipt["blocked_operations"],
            "numeric_string_response": responses(indexed["numeric_string_tool_argument"]["observed"]),
            "malformed_response": responses(indexed["malformed_optional_argument_recovers"]["observed"]),
            "missing_required_response": responses(indexed["missing_required_argument_recovers"]["observed"]),
            "normal_response_at_model_boundary": direct_responses,
            "compaction_summary_calls": compaction["summary_calls"],
            "compaction_events": sum(entry["event_type"] == "compaction" for entry in compaction["trace"]),
            "continuation_requests_with_summary_marker": [index for index, request in enumerate(compaction["model_requests"])
                                                           if "summary KEEP_MARKER" in str(request)],
            "continuation_requests_with_task_marker": [index for index, request in enumerate(compaction["model_requests"])
                                                        if "KEEP_MARKER" in str(request)],
            "summary_request_count": len(compaction["summary_requests"]),
        }
    result = {"created_at_utc": datetime.now(timezone.utc).isoformat(), "pairs": pairs, "profile_details": details,
              "dependency_source_integrity": dependency_checks, "public_source_files": source_files,
              "receipt_sha256": {name: digest(HERE / f"{name}-r3.json") for name in profiles}}
    with (HERE / "analysis.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"pairs": pairs, "profile_details": details,
                      "shared_dependencies": [{k: v for k, v in row.items() if k != "members"}
                                              for row in dependency_checks]}, indent=2))


if __name__ == "__main__":
    main()
