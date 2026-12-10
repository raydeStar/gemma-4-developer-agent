"""Extend the frozen episode controller with exact learner configuration binding.

Function-local namespaces keep v1 sources/receipts and installed modules intact.
Both initial and continued compiles are checked before their provider is bound.
This remains an execution primitive, not a launch CLI or admission grant.
"""
from pathlib import Path

import recovery_episode as v1
from recovery_container_capsule import digest
from recovery_learner import learner_binding, bound_provider_types
from recovery_runner_v2 import isolated_function

ROOT = Path(__file__).resolve().parent


def source_hashes():
    return {**v1.source_hashes(), **{name: digest((ROOT/name).read_bytes())
            for name in ("recovery_learner.py", "recovery_episode_v2.py")}}


def episode_binding(*args, **kwargs):
    binding, task, graph = v1.episode_binding(*args, **kwargs)
    config = args[1]
    binding["learner"] = learner_binding(config)
    binding["sources"] = source_hashes()
    return binding, task, graph


async def collect_episode(*args, **kwargs):
    expected = kwargs["binding"]["learner"]["compiled_agent"]
    base, continued = bound_provider_types(expected)
    runner = isolated_function(v1.collect_episode, {
        "episode_binding": episode_binding, "RecoveryProvider": base,
        "ContinuationProvider": continued})
    return await runner(*args, **kwargs)


def verify_collected_episode(*args, **kwargs):
    verifier = isolated_function(v1.verify_collected_episode, {"source_hashes": source_hashes})
    return verifier(*args, **kwargs)
