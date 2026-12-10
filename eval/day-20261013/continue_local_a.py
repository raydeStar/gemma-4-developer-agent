"""Continue A once after the already-running calibration, without retrying either run."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
CALIBRATION = ROOT / "eval/dev-loop/20261013-1342-ts25-heldout-budgetfit-calibration-20261013"
LABEL = "ts25-heldout-locate-guard-20261013"


def members(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def complete(run, tasks):
    return (bool(run.get("finished_utc")) and not run.get("aborted")
            and len(run.get("results", [])) == len(tasks)
            and {r["instance_id"] for r in run["results"]} == set(tasks)
            and all(group["exit_code"] == 0 for group in run["groups"].values()))


def main():
    with (OUT / "local-a-coordinator.json").open("x") as stream:
        json.dump({"pid": os.getpid(), "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                   "calibration": str(CALIBRATION), "candidate_label": LABEL, "retries": 0}, stream, indent=2)
    plan = json.loads((OUT / "a-freeze.json").read_text())
    evening = datetime.datetime(2026, 10, 14, 0, tzinfo=datetime.timezone.utc)
    while datetime.datetime.now(datetime.timezone.utc) < evening:
        run = json.loads((CALIBRATION / "run.json").read_text())
        if run.get("finished_utc"):
            break
        time.sleep(30)
    else:
        raise RuntimeError("Evening boundary reached; owner must decide further local GPU use.")
    assert complete(run, plan["tasks"]), "Calibration incomplete; preserve it and stop without a retry."
    assert members(ROOT / "submissions/ext-budgetfit-v5") == plan["calibration_members"]
    assert members(ROOT / "submissions/v4-locate-guard") == plan["candidate_members"]
    assert not list((ROOT / "eval/dev-loop").glob("*-" + LABEL)), "Candidate run already exists."
    for path in (CALIBRATION,):
        projection = subprocess.run([sys.executable, str(ROOT / "dev/loop/project_hosted_time.py"), str(path),
                                     "--tasks", "129", "--overhead", "1"], capture_output=True, text=True, check=True)
        (OUT / "calibration-projection.txt").write_text(projection.stdout)
    claim = {"started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
             "archive_sha256": plan["archive_sha256"], "calibration_run_sha256": hashlib.sha256((CALIBRATION / "run.json").read_bytes()).hexdigest()}
    with (OUT / "candidate-launch.json").open("x") as stream:
        json.dump(claim, stream, indent=2)
    command = [sys.executable, str(ROOT / "dev/loop/run_local.py"), "--bundle", "submissions/v4-locate-guard",
               "--label", LABEL, "--harness", "0213live", "--time-scale", "2.5", *plan["tasks"]]
    print("Calibration complete; starting the one frozen candidate timing run. The clock gets a second witness.", flush=True)
    with (OUT / "candidate-console.log").open("x") as log:
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    candidates = list((ROOT / "eval/dev-loop").glob("*-" + LABEL))
    outcome = {"exit_code": result.returncode, "runs": [str(p) for p in candidates], "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (OUT / "candidate-process.json").write_text(json.dumps(outcome, indent=2))
    assert result.returncode == 0 and len(candidates) == 1, outcome
    candidate_run = json.loads((candidates[0] / "run.json").read_text())
    assert complete(candidate_run, plan["tasks"]), "Candidate incomplete; no repeat or upload."
    for cap in (None, 7, 6, 5):
        command = [sys.executable, str(ROOT / "dev/loop/project_hosted_time.py"), str(candidates[0]), "--tasks", "129", "--overhead", "1"]
        if cap is not None:
            command += ["--cap", str(cap)]
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        (OUT / ("candidate-projection-" + str(cap or 8) + ".txt")).write_text(result.stdout)
    print("Local A runs finished. Gates and any cap change still require review; nothing was uploaded.", flush=True)


if __name__ == "__main__":
    main()
