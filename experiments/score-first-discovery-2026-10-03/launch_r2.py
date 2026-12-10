"""Default: offline preflight. --execute starts exactly one admitted attempt."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
from discovery_r2 import HERE, ROOT, check_ref, digest, load, preflight, reference, request_accounting

LINUX_PYTHON="/home/raydestar/gemma4-recon/.venv-harness/bin/python"

def save(path,value):
    with Path(path).open("x",encoding="utf-8") as stream:json.dump(value,stream,indent=2);stream.write("\n")

def linux_path(path):
    path=Path(path).resolve()
    return "/mnt/"+path.drive[0].lower()+str(path)[2:].replace("\\","/")

def stop_linux_owner(output):
    """Signal only the receipt-bound PID group after checking its creation identity."""
    identity=output/"linux-ownership.json"
    if not identity.exists():return False
    code="""import json,os,pathlib,signal,sys
p=json.loads(pathlib.Path(sys.argv[1]).read_text());pid=p['pid']
proc=pathlib.Path('/proc')/str(pid)
if not proc.exists():sys.exit(0)
if proc.joinpath('stat').read_text().split(')',1)[1].split()[19]!=p['start_ticks']:raise RuntimeError('PID identity changed')
if os.getpgid(pid)!=p['process_group'] or p['process_group']!=pid:raise RuntimeError('Owner group changed')
if b'task_worker.py' not in proc.joinpath('cmdline').read_bytes():raise RuntimeError('Owner command changed')
os.killpg(pid,signal.SIGTERM)
"""
    result=subprocess.run(["wsl.exe","-d","Ubuntu-22.04","--exec",LINUX_PYTHON,"-B","-c",code,linux_path(identity)],capture_output=True,timeout=10)
    return result.returncode==0

def finalize(output,slot,phases,launch_error=None):
    try:
        usage=request_accounting(output/"capture") if (output/"capture").exists() else {"complete":False,"physical_requests":0,"completion_tokens":0,"requests":[],"problems":["no capture"]}
    except (ValueError,OSError) as exc:
        usage={"complete":False,"physical_requests":None,"completion_tokens":None,"requests":[],"problems":["Malformed or missing capture: "+type(exc).__name__]}
    save(output/"usage.json",usage)
    native=load(output/"verifier.json") if (output/"verifier.json").exists() else {}
    error=launch_error or native.get("infrastructure_error")
    status="ERROR" if error else "PASS" if native.get("resolved") else "FAIL" if native.get("test_exit_code") in (0,1,124) or native.get("termination") in ("time_budget","turn_budget") else "UNVERIFIED"
    limits=load(HERE/"discovery-plan.json")["bundles"][slot["arm"]]["limits"]
    for field in ("setup_seconds","agent_seconds","verifier_seconds","cleanup_seconds"):
        phases[field]=(native.get(field,0.0)+phases.get(field,0.0)) if field=="cleanup_seconds" else native.get(field,phases.get(field,0.0))
    bounds={"setup_seconds":120,"verifier_seconds":120,"agent_seconds":60*limits["max_time_minutes"],"cleanup_seconds":30}
    overrun=any(phases[k] is None or phases[k]>v+1 for k,v in bounds.items())
    patch_path=output/"returned.patch"
    patch_matches=patch_path.exists() and digest(patch_path)==native.get("returned_patch_sha256")
    complete=usage["complete"] and not error and not overrun and patch_matches and not native.get("submitted_patch_lost",False)
    refs=[reference(p) for p in (output/"binding.json",output/"usage.json")]
    if native:refs.append(reference(output/"verifier.json"))
    row={**slot,"status":status,"measurement":"REAL_OBSERVED","evidence_complete":complete,
        "binding":reference(output/"binding.json"),"verifier":reference(output/"verifier.json") if native else None,
        "usage":reference(output/"usage.json"),"evidence_refs":refs,"returned_patch_sha256":native.get("returned_patch_sha256"),
        "physical_requests":usage["physical_requests"],"completion_tokens":usage["completion_tokens"],
        "termination":native.get("termination"),"launch_error":error,"phase_overrun":overrun,
        "finished_at_utc":datetime.now(timezone.utc).isoformat(),**phases}
    save(output/"receipt.json",row)
    return row

def execute(slot):
    if os.name!="nt":raise RuntimeError("Windows owner required")
    plan=load(HERE/"discovery-plan.json");runtime=load(HERE/"runtime.json")
    for ref in runtime["assets"]+runtime["support"]+runtime["source_receipts"]:check_ref(ref)
    for profile in runtime["task_profiles"].values():
        check_ref(profile["task_source"])
        for ref in profile["wheels"]:check_ref(ref)
    sys.path.insert(0,str(ROOT/"official/probes"))
    from e05_compaction_proxy import CompactionProxy
    from e03j_forward_decoder import ForwardDecoder
    from gguf_speed_trial import gpu_state
    output=HERE/"runs"/slot["id"];output.parent.mkdir(exist_ok=True);output.mkdir()
    save(output/"binding.json",{**slot,"plan_sha256":digest(HERE/"discovery-plan.json"),
        "archive_sha256":plan["bundles"][slot["arm"]]["archive"]["sha256"],"runtime_sha256":digest(HERE/"runtime.json"),
        "execution_lock_sha256":digest(HERE/"execution-lock.json"),"continuation_lock_sha256":digest(HERE/"continuation-lock-r2.json"),"launcher_revision":"r2_bookkeeping_only","started_at_utc":datetime.now(timezone.utc).isoformat(),
        "fresh_server_per_attempt":True,"provider_retries":0,"task_retries":0})
    server=helper=capture=decoder=None;error=None;start=time.perf_counter()
    phases={"model_startup_seconds":0.0,"setup_seconds":0.0,"agent_seconds":0.0,"verifier_seconds":0.0,"cleanup_seconds":0.0}
    try:
        route=subprocess.run(["wsl.exe","-d","Ubuntu-22.04","--exec","ip","-j","route","show","default"],capture_output=True,text=True,check=True,timeout=10)
        routes=json.loads(route.stdout)
        if len(routes)!=1:raise RuntimeError("Ambiguous local adapter")
        host=routes[0]["gateway"]
        for port in (8001,8002):
            with socket.socket() as guard:guard.bind((host,port))
        before=gpu_state()
        if before["total_mib"]-before["used_mib"]<21500:raise RuntimeError("Insufficient free VRAM; existing jobs preserved")
        save(output/"gpu-before.json",before)
        meta=load(check_ref(plan["inputs"]))["tasks"][slot["task_id"]]
        token=secrets.token_hex(32);env=os.environ.copy();env["LLAMA_API_KEY"]=token
        command=runtime["command_template"].copy()
        command[command.index("--host")+1]=host
        command[command.index("--alias")+1]+=",gemma-4-31b-it-qat-w4a16-ct"
        save(output/"server-command.json",command)
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        began=time.perf_counter()
        with (output/"private-server.log").open("w",encoding="utf-8") as log:
            server=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        while time.perf_counter()-began<120:
            if server.poll() is not None:raise RuntimeError("Model startup failed")
            try:
                request=urllib.request.Request(f"http://{host}:8001/health",headers={"Authorization":"Bearer "+token})
                with opener.open(request,timeout=1) as response:
                    if response.status==200:break
            except OSError:time.sleep(.25)
        else:raise TimeoutError("Model startup budget exhausted")
        phases["model_startup_seconds"]=time.perf_counter()-began
        decoder=ForwardDecoder(Path(command[command.index("-m")+1]),Path(command[0]).parent)
        capture=CompactionProxy(host,8002,host,8001,token,output/"capture",enabled=False,decoder=decoder,stop_path=output/"fatal-contract.json")
        capture.start()
        settings={"slot":slot}
        worker=["wsl.exe","-d","Ubuntu-22.04","--exec","env","TMPDIR="+meta["cache_tmpdir"],
            "MODEL_PROXY_URL="+f"http://{host}:8002/v1","MODEL_PROXY_API_KEY="+token,"NO_PROXY="+host,"no_proxy="+host,
            LINUX_PYTHON,"-B",linux_path(HERE/"task_worker.py")]
        # Keys cross stdin/process environment only; never store this command.
        with (output/"private-worker.log").open("w",encoding="utf-8") as log:
            helper=subprocess.Popen(worker,stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            helper.stdin.write(json.dumps(settings).encode());helper.stdin.close()
            deadline=time.perf_counter()+120+60*plan["bundles"][slot["arm"]]["limits"]["max_time_minutes"]+120+30
            while helper.poll() is None:
                if (output/"fatal-contract.json").exists():raise RuntimeError("Transport contract failure")
                if time.perf_counter()>deadline:raise TimeoutError("Owned worker watchdog exhausted")
                time.sleep(.1)
            if helper.returncode!=0:raise RuntimeError("Worker failed; no retry")
    except Exception as exc:error=type(exc).__name__+": "+str(exc) if "token" not in str(exc).lower() else type(exc).__name__
    finally:
        cleanup=time.perf_counter()
        if helper is not None and helper.poll() is None:
            try:owner_stopped=stop_linux_owner(output)
            except (OSError,subprocess.TimeoutExpired):owner_stopped=False
            helper.terminate()
            try:helper.wait(timeout=5)
            except subprocess.TimeoutExpired:helper.kill();helper.wait(timeout=5)
            error=error or "Owned worker terminated; Linux cleanup needs reconciliation"
            if owner_stopped and (output/"docker-ownership.json").exists():
                try:
                    recovery=subprocess.run(["wsl.exe","-d","Ubuntu-22.04","--exec",LINUX_PYTHON,"-B",linux_path(HERE/"task_worker.py"),
                                             "--cleanup-only",linux_path(output/"binding.json")],capture_output=True,timeout=10)
                    if recovery.returncode: error+="; owned Docker cleanup unconfirmed"
                except (OSError,subprocess.TimeoutExpired):error+="; owned Docker cleanup unconfirmed"
        if server is not None and server.poll() is None:
            server.terminate()
            try:server.wait(timeout=5)
            except subprocess.TimeoutExpired:server.kill();server.wait(timeout=5)
        if capture is not None:capture.close()
        if decoder is not None:decoder.close()
        phases["cleanup_seconds"]+=time.perf_counter()-cleanup
        phases["total_owner_seconds"]=time.perf_counter()-start
    save(output/"owner-phases.json",phases)
    return finalize(output,slot,phases,error)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute",action="store_true")
    parser.add_argument("--run-id")
    args=parser.parse_args()
    check=preflight()
    if not args.execute:print(json.dumps(check,indent=2));return
    slot=check["next_run"]
    if not slot or args.run_id!=slot["id"]:raise ValueError("Only the next admitted slot may execute")
    frozen=next(s for study in load(HERE/"discovery-plan.json")["studies"] for s in study["schedule"] if s["id"]==args.run_id)
    result=execute(frozen)
    print(json.dumps({"id":result["id"],"status":result["status"],"evidence_complete":result["evidence_complete"],
        "physical_requests":result["physical_requests"],"completion_tokens":result["completion_tokens"],"quip":"The butler records the bill, even when the repair fails."}))

if __name__=="__main__":main()
