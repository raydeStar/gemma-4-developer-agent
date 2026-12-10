"""Small, offline decision/preflight tool. No inference or service imports."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def reference(path):
    return {"path":Path(path).relative_to(ROOT).as_posix(),"sha256":digest(path)}

def check_ref(ref, root=ROOT):
    path = (root/ref["path"]).resolve()
    if not path.is_relative_to(root.resolve()) or digest(path) != ref["sha256"]:
        raise ValueError("Artifact identity changed: "+ref["path"])
    return path

def decide(study, observations, cpu_status="PASS"):
    """Return only the next scheduled slot, or a final/blocking decision."""
    if cpu_status != "PASS":
        return {"decision":"REJECTED_CPU_CONTRACT","reason":cpu_status,"next_run":None}
    schedule = study["schedule"]
    if len(observations) > len(schedule):
        return {"decision":"BLOCKED","reason":"unscheduled continuation","next_run":None}
    for i, row in enumerate(observations):
        expected = schedule[i]
        if any(row.get(key) != expected[key] for key in ("id","task_id","arm","trial")):
            return {"decision":"BLOCKED","reason":"schedule mismatch or retry","next_run":None}
        if row.get("status") not in ("PASS","FAIL") or row.get("measurement") != "REAL_OBSERVED" or not row.get("evidence_complete"):
            return {"decision":"BLOCKED","reason":"infrastructure, missing or synthetic evidence","next_run":None}
        if i in (1,5):
            if not (observations[i-1]["status"] == "FAIL" and row["status"] == "PASS"):
                if len(observations) > i+1:
                    return {"decision":"BLOCKED","reason":"continued after target rejection","next_run":None}
                return {"decision":"REJECTED_TARGET","reason":"no strict target win","next_run":None}
        if i in (3,7):
            if not (observations[i-1]["status"] == row["status"] == "PASS"):
                if len(observations) > i+1:
                    return {"decision":"BLOCKED","reason":"continued after control regression","next_run":None}
                return {"decision":"REJECTED_REGRESSION","reason":"baseline-solved control not preserved","next_run":None}
    if len(observations) == 8:
        return {"decision":"REPEATED_DEVELOPMENT_SURVIVOR","reason":"two strict target wins and control preserved twice","next_run":None}
    return {"decision":"NEXT_RUN","reason":"prerequisite pairs passed" if observations else "CPU contracts passed",
            "next_run":schedule[len(observations)]}

def request_accounting(capture):
    """Count every admitted generation, including incomplete/summary requests."""
    starts = sorted(capture.glob("*-incoming.body"))
    requests = []
    problems = []
    for path in starts:
        body = load(path)
        if not body.get("messages"): continue  # GET /models is not generation.
        meta_path = path.with_name(path.name.replace("-incoming.body","-meta.json"))
        meta = load(meta_path) if meta_path.exists() else {}
        count = meta.get("usage",{}).get("completion_tokens") if isinstance(meta.get("usage"),dict) else None
        complete = meta.get("complete") is True and meta.get("generation_forwarded") is True and isinstance(count,int) and count >= 0
        if not complete: problems.append(path.name+": request/tokens incomplete")
        requests.append({"request":reference(path),"metadata":reference(meta_path) if meta_path.exists() else None,
            "kind":"root-or-child" if body.get("tools") else "summary", "tool_declarations":body.get("tools",[]),
            "completion_tokens":count if isinstance(count,int) else None,"complete":complete,
            "termination":meta.get("stop_type"),"transport_error":meta.get("error_type")})
    if not requests: problems.append("no physical generation evidence")
    return {"physical_requests":len(requests),"completion_tokens":sum(r["completion_tokens"] or 0 for r in requests),
            "unknown_token_requests":sum(r["completion_tokens"] is None for r in requests),
            "complete":not problems,"problems":problems,"requests":requests}

def validate_receipt(path, expected, plan):
    row = load(path)
    correction = Path(path).with_name("adjudication-r2.json")
    if correction.exists():
        adjudication = load(correction)
        if adjudication["source_receipt"] != reference(path):
            raise ValueError("Adjudication source changed")
        for ref in adjudication["basis"]: check_ref(ref)
        native = load(check_ref(row["verifier"]))
        if (adjudication["status"] != "FAIL" or row["status"] != "UNVERIFIED"
            or native["resolved"] is not False or native["test_exit_code"] != 124
            or native.get("infrastructure_error") or row.get("launch_error")
            or not row.get("evidence_complete") or row.get("phase_overrun")
            or native.get("submitted_patch_lost")):
            raise ValueError("Adjudication does not establish a valid timeout failure")
        row = {**row, "status":"FAIL", "adjudication":reference(correction)}
    binding = load(check_ref(row["binding"]))
    if binding["plan_sha256"] != digest(HERE/"discovery-plan.json"):
        raise ValueError("Different discovery plan")
    if binding["runtime_sha256"] != digest(HERE/"runtime.json") or binding["execution_lock_sha256"] != digest(HERE/"execution-lock.json"):
        raise ValueError("Runtime or execution instrumentation changed")
    for key in ("id","task_id","arm","trial"):
        if row[key] != expected[key] or binding[key] != expected[key]: raise ValueError("Run identity differs")
    if binding["archive_sha256"] != plan["bundles"][expected["arm"]]["archive"]["sha256"]:
        raise ValueError("Different candidate archive")
    for ref in row["evidence_refs"]: check_ref(ref)
    for name in ("agent_seconds","setup_seconds","verifier_seconds","cleanup_seconds"):
        if not isinstance(row.get(name),(float,int)) or not math.isfinite(row[name]) or row[name] < 0: raise ValueError("Missing measured "+name)
    maxima = {"agent_seconds":60*plan["bundles"][expected["arm"]]["limits"]["max_time_minutes"],
              "setup_seconds":plan["setup_seconds_per_run"],"verifier_seconds":plan["verifier_seconds_per_run"],"cleanup_seconds":plan["cleanup_seconds_per_run"]}
    if any(row[k] > limit+1 for k,limit in maxima.items()): raise ValueError("Bounded phase overrun")
    if row.get("status") in ("PASS","FAIL"):
        verifier = load(check_ref(row["verifier"]))
        if verifier["task_id"] != expected["task_id"] or verifier["returned_patch_sha256"] != row["returned_patch_sha256"]:
            raise ValueError("Verifier/patch identity mismatch")
        if verifier["resolved"] != (row["status"] == "PASS"): raise ValueError("Contradictory verifier verdict")
        usage = load(check_ref(row["usage"]))
        if not usage["complete"] or usage["physical_requests"] != row["physical_requests"] or usage["completion_tokens"] != row["completion_tokens"]:
            raise ValueError("Incomplete physical usage")
        for request in usage["requests"]:
            check_ref(request["request"])
            if request["metadata"]:check_ref(request["metadata"])
    return row

def observed_prefix(schedule):
    """A completed prefix followed by UNRUN is normal; a later existing slot is a gap."""
    rows = []
    missing = False
    for slot in schedule:
        directory = HERE/"runs"/slot["id"]
        if not directory.exists():
            missing = True
            continue
        if missing: raise ValueError("Schedule gap")
        receipt = directory/"receipt.json"
        if not receipt.exists(): raise ValueError("Incomplete attempt; no retry: "+slot["id"])
        rows.append(validate_receipt(receipt,slot,load(HERE/"discovery-plan.json")))
    return rows

def preflight():
    revision = load(HERE/"continuation-lock-r2.json")
    check_ref(revision["prior_execution_lock"])
    for ref in revision["artifacts"]: check_ref(ref)
    plan = load(HERE/"discovery-plan.json")
    inputs = load(check_ref(plan["inputs"]))
    for ref in inputs["protected_files"]+inputs["prior_artifacts"]+inputs["sources"]+plan["runtime_wheels"]:
        check_ref(ref)
    frozen_ledgers = {r["path"] for r in inputs["sources"] if r["path"].endswith("/ledger.jsonl")}
    current_ledgers = {p.relative_to(ROOT).as_posix() for p in (ROOT/"experiments").rglob("ledger.jsonl")}
    if current_ledgers != frozen_ledgers: raise ValueError("Consumption sources changed; reconcile before launch")
    check_ref(plan["plan"])
    for arm, bundle in plan["bundles"].items():
        archive = check_ref(bundle["archive"])
        for ref in bundle["members"].values(): check_ref(ref)
        with zipfile.ZipFile(archive) as contents:
            if set(contents.namelist()) != set(bundle["members"]): raise ValueError("Unexpected archive members")
            for name,ref in bundle["members"].items():
                if hashlib.sha256(contents.read(name)).hexdigest() != ref["sha256"]: raise ValueError("Archive member changed")
    for task in inputs["tasks"].values():
        if task["excluded"] or not task["consumed"] or task["eligibility"] != "PERMITTED_EXPOSED_DEVELOPMENT_ONLY": raise ValueError("Task ineligible")
        for key in ("snapshot","verifier_controls","verifier_manifest"): check_ref(task[key])
    cpu_path = HERE/"cpu-receipt-r2.json"
    cpu = load(cpu_path)
    if cpu["plan_sha256"] != digest(HERE/"discovery-plan.json"): raise ValueError("Compile receipt plan changed")
    for arm, receipt in cpu["compiled"].items():
        if not receipt["compiled"] or receipt["archive_sha256"] != plan["bundles"][arm]["archive"]["sha256"]:raise ValueError("Compile archive differs")
    lock=load(HERE/"execution-lock.json")
    for ref in lock["artifacts"]:check_ref(ref)
    for ref in lock["runtime_support"]:check_ref(ref)
    runtime=load(HERE/"runtime.json")
    for ref in runtime["assets"]+runtime["support"]+runtime["source_receipts"]:check_ref(ref)
    for profile in runtime["task_profiles"].values():
        check_ref(profile["task_source"])
        for ref in profile["wheels"]:check_ref(ref)
    result = {"mode":"DRY_RUN_NO_INFERENCE_SERVICES_OR_DOCKER", "studies":[],"next_run":None,
              "promotion_eligible":False,"physical_model_requests":0,"setup_limits_seconds":{k:plan[k] for k in (
                  "setup_seconds_per_run","verifier_seconds_per_run","cleanup_seconds_per_run","model_startup_seconds")},
              "startup_interpretation":"120 seconds per fresh server attempt; identical cold runtime for both arms",
              "fresh_validation_ready":False,"future_run_requires_explicit_execute":True}
    for study in plan["studies"]:
        rows = observed_prefix(study["schedule"])
        decision = decide(study,rows,cpu["discovery_contracts"][study["candidate"]])
        result["decision"]=decision["decision"]
        result["studies"].append({"id":study["id"],**decision,"observed_runs":len(rows),
            "schedule":[{**slot,"status":rows[i]["status"] if i<len(rows) else "UNRUN"} for i,slot in enumerate(study["schedule"])]})
        if decision["next_run"]:
            slot = decision["next_run"]
            result["next_run"]={**slot,"output_directory":(HERE/"runs"/slot["id"]).relative_to(ROOT).as_posix(),
                "archive":plan["bundles"][slot["arm"]]["archive"],"task_metadata":inputs["tasks"][slot["task_id"]]}
        if not decision["decision"].startswith("REJECTED"): break
    if result["studies"] and all(s["decision"].startswith("REJECTED") for s in result["studies"]):
        result["decision"]="BUDGET_HYPOTHESIS_CLOSED"
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt",type=Path)
    args = parser.parse_args()
    try: result = preflight()
    except Exception as error: result={"decision":"BLOCKED","reason":str(error),"next_run":None,"physical_model_requests":0}
    if args.receipt:
        with args.receipt.open("x",encoding="utf-8") as stream: json.dump(result,stream,indent=2);stream.write("\n")
    print(json.dumps(result,indent=2))
    if result.get("decision") == "BLOCKED": raise SystemExit(1)

if __name__ == "__main__": main()
