"""Freeze execution sources and CPU evidence; no model/service/Docker launch."""
from __future__ import annotations
import ast
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys
import time
from discovery import HERE,ROOT,digest,load,reference

def save(path,value):
    with Path(path).open("x",encoding="utf-8") as stream:json.dump(value,stream,indent=2);stream.write("\n")

def support_closure():
    directory=ROOT/"official/probes"
    queue=[ROOT/r["path"] for r in load(HERE/"runtime.json")["support"]]+[directory/"gguf_speed_trial.py"]
    seen=set()
    while queue:
        path=queue.pop()
        if path in seen:continue
        seen.add(path)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            names=[a.name for a in node.names] if isinstance(node,ast.Import) else [node.module] if isinstance(node,ast.ImportFrom) and node.module else []
            for name in names:
                candidate=directory/(name.split(".")[0]+".py")
                if candidate.is_file() and candidate not in seen:queue.append(candidate)
    return [reference(p) for p in sorted(seen)]

def main():
    tests=[]
    checks=HERE/"verification";checks.mkdir(exist_ok=True)
    linux_path="/mnt/c/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp/experiments/score-first-discovery-2026-10-03/test_worker.py"
    for name,command,count in [("decisions",[sys.executable,"-B","-X","utf8",str(HERE/"test_discovery.py")],21),
         ("owner",[sys.executable,"-B","-X","utf8",str(HERE/"test_launch.py")],8),
         ("worker",["wsl.exe","-d","Ubuntu-22.04","--exec","/home/raydestar/gemma4-recon/.venv-harness/bin/python","-B",linux_path],8)]:
        if (checks/"receipt.json").exists():
            tests=load(checks/"receipt.json")["suites"]
            assert all(digest(ROOT/t["log"]["path"])==t["log"]["sha256"] and t["exit_code"]==0 for t in tests)
            break
        start=time.perf_counter();result=subprocess.run(command,capture_output=True,timeout=60)
        log=checks/(name+".log");log.write_bytes(result.stdout+result.stderr)
        assert result.returncode==0,(name,result.stderr.decode(errors="replace"))
        tests.append({"suite":name,"test_count":count,"exit_code":result.returncode,"elapsed_seconds":time.perf_counter()-start,"log":reference(log)})
    if not (checks/"receipt.json").exists():save(checks/"receipt.json",{"suites":tests,"formal_tests_passed":sum(r["test_count"] for r in tests),"real_model_requests":0,"real_docker_tasks":0})
    audit=load(ROOT/"experiments/downstream-audit-2026-10-03/audit-r2.json")
    comparison=[r for r in audit["runs"] if r["stratum"].startswith("comparison")]
    assert len(comparison)==12
    cpu=load(HERE/"cpu-receipt-r2.json")
    rejected=next(c for c in cpu["cases"] if c["id"]=="turns80-charged-tools")["observed"]
    historical={"source":reference(ROOT/"experiments/downstream-audit-2026-10-03/audit-r2.json"),
        "comparison_runs":len(comparison),"distinct_tasks":len({r["task_id"] for r in comparison}),
        "passing_at_40_root_calls":[r["run_id"] for r in comparison if r["qualified_outcome"]=="PASS" and r["root_call_limit_reached"]],
        "selected_history":[{"run_id":r["run_id"],"task_id":r["task_id"],"status":r["qualified_outcome"],"native_result":r["native_result"],
                             "timeline_reference":r["run_id"]+":audit.timeline"} for r in comparison if r["task_id"] in ("rich_4006","rich_3934","fastapi_14786")]}
    save(HERE/"process-value.json",{"measurement_scope":"CPU contract decision and existing result metadata only",
        "cpu_contract_elapsed_seconds":cpu["cpu_elapsed_seconds"],"preparation_cpu_seconds":load(HERE/"preparation-receipt.json")["elapsed_seconds"],
        "profile_hash_cpu_seconds":load(HERE/"runtime.json")["cpu_hash_seconds"],"unit_test_process_seconds":sum(t["elapsed_seconds"] for t in tests),
        "real_agent_seconds":0,"real_physical_requests":0,"real_completion_tokens":0,
        "turn_rejection":{"physical_requests":rejected["physical_requests"],"charged_tools":rejected["tool_calls_used"],"fake_completion_tokens":rejected["completion_tokens"]},
        "historical_consistency_review":historical,"candidate_quality_false_rejection_rate":"UNKNOWN",
        "development_solve_rate_gain":"UNMEASURED","process_improvement":"NOT_ESTABLISHED",
        "reason":"Historical candidate budget outcomes do not exist. Saturation alone is not a sound rejection rule; three preserved passing runs also reached 40 root calls.",
        "preparation_human_agent_work_wall_time":"not separately instrumented; CPU case elapsed is not total implementation decision latency"})
    original=load(ROOT/"experiments/downstream-audit-2026-10-03/admission.json")
    budget=next(m for m in original["mechanisms"] if "budget" in m["id"])
    base=load(HERE/"discovery-plan.json")["bundles"]["b00"]
    for arm in ("time6","turns80"):
        bundle=load(HERE/"discovery-plan.json")["bundles"][arm]
        gate_plan={"schema_version":1,"created_at_utc":datetime.now(timezone.utc).isoformat(),
            "policy_sha256":digest(ROOT/"experiments/process-v1/policy.json"),"hypothesis":"Discovery-only budget probe; no qualification protocol or real paired evidence yet.",
            "mechanism_count":1,"confidence":{"scores":budget["scores"],"hard_disqualifiers":[] if arm=="time6" else ["Newly exposed tool-budget termination failure"],
                "rubric_sha256":original["rubric_sha256"],"assessment_source":reference(ROOT/"experiments/downstream-audit-2026-10-03/admission.json"),
                "scope":"Preserved hypothesis grade; no new candidate admission or inflation"},
            "baseline_files":{k:v["sha256"] for k,v in base["members"].items()},"candidate_files":{k:v["sha256"] for k,v in bundle["members"].items()},
            "runtime":reference(HERE/"runtime.json"),"evaluator":reference(HERE/"cpu-receipt-r2.json"),"eligibility":reference(HERE/"frozen-inputs.json"),
            "design_task_ids":["rich_4006","rich_3934","fastapi_14786"],"stages":{},"discovery_only":True}
        p=HERE/("gate-plan-"+arm+".json");save(p,gate_plan)
        e=HERE/("gate-evidence-"+arm+".json");save(e,{"schema_version":1,"plan_sha256":digest(p),"runs":[],"reviews":{}})
        sys.path.insert(0,str(ROOT/"official/probes"));from promotion_gate import evaluate
        gate=evaluate(p,e,ROOT/bundle["archive"]["path"])
        assert gate["decision"]=="BLOCKED" and not gate["promotion_review_ready"]
        save(HERE/("promotion-gate-"+arm+".json"),gate)
    stable=[p for p in HERE.iterdir() if p.is_file() and p.name not in ("execution-lock.json","manifest.json","REPORT.md")]
    save(HERE/"execution-lock.json",{"created_at_utc":datetime.now(timezone.utc).isoformat(),"artifacts":[reference(p) for p in sorted(stable)]+[reference(checks/"receipt.json")],
        "runtime_support":support_closure(),"frozen_before_real_runs":True,"real_model_requests":0})
    print(json.dumps({"formal_tests":37,"contract_cases":len(cpu["cases"]),"time_probe":"CPU_PASS_UNRUN","turn_probe":cpu["discovery_contracts"]["turns80"],"promotion":"BLOCKED"}))

if __name__=="__main__":main()
