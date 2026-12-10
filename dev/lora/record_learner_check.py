"""Freeze constructed/compiled learner identity without task bodies or inference."""
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path

from recovery_container_capsule import digest, encode
from recovery_graph_state import source_identities
from recovery_learner import make_config, learner_binding

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/"eval/lora/recovery-review-20261012"
OUT = BASE/"learner-binding-20261013"


def main():
    hashes = {}
    def bind(path, expected=None):
        path = Path(path)
        body = path.read_bytes()
        value = digest(body)
        if expected is not None and value != expected:
            raise ValueError("Prior artifact changed: " + str(path.relative_to(ROOT)))
        hashes[path.relative_to(ROOT).as_posix()] = value
        return body
    def read(path):
        return json.loads(bind(path))
    previous = read(BASE/"campaign-preflight-20261013/result.json")
    for name, expected in previous["source_hashes"].items():
        bind(ROOT/name, expected)
    episode = read(BASE/"episode-controller-check-20261013.json")
    for name, expected in episode["installed_source_identities"].items():
        if digest(Path(importlib.import_module(name).__file__).read_bytes()) != expected["sha256"]:
            raise ValueError("Installed source changed: " + name)
    if source_identities() != episode["graph_dependency_identities"]:
        raise ValueError("Installed graph dependency changed")
    for name in ("recovery_learner.py", "recovery_episode_v2.py", "test_recovery_learner.py", "record_learner_check.py"):
        bind(ROOT/"dev/lora"/name)
    raw = bind(BASE/"learner-binding-first-check-20261013.log")
    log = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8").replace("\r\n", "\n")
    if "Ran 11 tests" not in log or "\nOK\n" not in log or "FAILED (" in log:
        raise ValueError("Expected eleven passing CPU tests")
    # These paths are declarations, not a pretense that graph assets are ready.
    config = make_config(OUT/"declaration-only", graph_dir="/UNBOUND/recovery/graphs",
                         embeddings_dir="/UNBOUND/recovery/embeddings")
    binding = learner_binding(config)
    OUT.mkdir(exist_ok=False)
    with (OUT/"compiled-binding.json").open("xb") as output:
        output.write(encode(binding))
    bind(OUT/"compiled-binding.json")
    result = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "EXACT_LEARNER_CONSTRUCTION_AND_PROVIDER_BINDING_CPU_VERIFIED",
        "previous_goal_turn": "PROGRESS: ordered campaign preflight enforced shared-host storage and preserved unresolved prerequisites.",
        "distinct_cpu_tests_passed": 11, "first_test_run_passed": True,
        "constructed_and_compiled_generation": binding["compiled_agent"]["generation"],
        "compiled_provider_extra_body": binding["compiled_agent"]["additional_args"],
        "declared_tools": [row["function"]["name"] for row in binding["compiled_agent"]["tools"]],
        "new_compiler_and_model_sources": binding["compiler_and_model_sources"],
        "verified": [
            "Fresh exact base-only ModelRegistry; no adapter aliases, extra arguments, preattached clients or alternate models.",
            "Five-member bf-tools36 archive, 80 model calls/36 tools/480 active seconds and240s command default are bound before an episode.",
            "Compiled temperature0.2, top_p0.95, max output8192, include_thoughts=true, thinking_budget4096 and provider enable_thinking/thinking_token_budget are exact.",
            "Actual compiled prompt/global instruction/description hashes, transfer/context flags and all nine tool schemas are checked before either initial or continuation client is attached.",
            "Unexpected planner, schemas, callbacks, child/parent agents and other unsupported structures are rejected.",
            "Expected compiled identity is serialized inside provider closures, so mutating the caller dictionary does not change the check.",
            "Function-local namespaces extend v1 without changing its source or installed globals. Final verification accepts the extended source binding.",
            "Bound ordinary path uses4 target requests/no teacher; recovery uses2 initial+3 continued target requests/one mock teacher. Both independently pass1F2P+1P2P.",
            "Both initial and continued wire requests preserve nine tools, temperature/top-p, output cap, thinking flags and return_token_ids.",
            "Registry drift after initial binding rejects before a task claim or learner container is created.",
        ],
        "limitations": [
            "Compiled declarations and scripted wire responses are CPU interface evidence, not live model/server fidelity.",
            "Server-side thinking behavior, rendered token arrays/template equivalence, transport and timeout/shutdown semantics still need a bounded live check.",
            "The saved declaration uses explicit UNBOUND graph paths. It does not create, discover or certify actual new-repository graph assets.",
            "This remains episode-level execution. Ordered campaign/remote lifecycle and live-fidelity launch entrypoint/proposal are not complete.",
            "Storage bounds, all sixteen initial preparations and five unresolved environments remain open.",
        ],
        "prior_workspace_bindings_reverified": len(previous["source_hashes"]),
        "prior_installed_bindings_reverified": len(episode["installed_source_identities"]),
        "source_hashes": hashes, "real_task_tests": 0, "real_containers": 0, "model_calls": 0,
        "paid_calls": 0, "gpu_calls": 0, "new_training_admissions": 0,
        "collection_launchable": False, "owner_gpu_hold": "Active",
    }
    with (OUT/"result.json").open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, sort_keys=True)
        output.write("\n")
    print(json.dumps({key: result[key] for key in (
        "state", "distinct_cpu_tests_passed", "prior_workspace_bindings_reverified",
        "prior_installed_bindings_reverified", "collection_launchable")}, indent=2))


if __name__ == "__main__":
    main()
