"""Separately reviewed second probe; the failed first attempt stays immutable.

No automatic rerun. This uses distinct proposal, evidence and opaque paths;
execution still requires the new exact plan hash and explicit owner approval.
"""
from pathlib import Path

import recovery_live_probe as v1
from recovery_container_capsule import digest
from recovery_runner_v2 import isolated_function

PROPOSAL = v1.BASE / "live-cpu-probe-v2-20261013"
DESTINATION = v1.BASE / "live-cpu-probe-v2-run-20261013"
OPAQUE = Path("/home/raydestar/gemma4-recon/synthetic-recovery-probe-v2-20261013")


def sources():
    return {**v1.sources(), Path(__file__).name: digest(Path(__file__).read_bytes())}


def prepare_proposal():
    return isolated_function(v1.prepare_proposal, {
        "PROPOSAL": PROPOSAL, "DESTINATION": DESTINATION, "OPAQUE": OPAQUE,
        "sources": sources})()


def execute(*args, **kwargs):
    return isolated_function(v1.execute, {"sources": sources})(*args, **kwargs)


def main():
    return isolated_function(v1.main, {
        "PROPOSAL": PROPOSAL, "DESTINATION": DESTINATION, "OPAQUE": OPAQUE,
        "prepare_proposal": prepare_proposal, "execute": execute})()


if __name__ == "__main__":
    main()
