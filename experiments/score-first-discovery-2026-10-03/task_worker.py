"""One privileged evaluator attempt; no campaign, model startup or retries.

Only the selected row enters the evaluator. Verification payloads stay private.
"""
from __future__ import annotations
import asyncio
import dataclasses
import hashlib
import json
import mmap
import os
import re
import sys
import time
import zipfile
from pathlib import Path
from unittest.mock import patch
from discovery import HERE, ROOT, check_ref, digest, load

def selected_row(path, task_id):
    """Select by public identifier without parsing other tasks or their payloads."""
    pattern=re.compile(rb'"instance_id"\s*:\s*"'+re.escape(task_id.encode())+rb'"')
    with Path(path).open("rb") as stream, mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
        hits=list(pattern.finditer(data))
        if len(hits)!=1:raise ValueError("Selected task identity absent or duplicated")
        hit=hits[0]
        start=data.rfind(b"\n",0,hit.start())+1
        end=data.find(b"\n",hit.end())
        row=json.loads(data[start:end if end!=-1 else len(data)])
    if row.get("instance_id")!=task_id:raise ValueError("Task identity mismatch")
    return row

def save(path,value):
    with Path(path).open("x",encoding="utf-8") as stream:json.dump(value,stream,indent=2);stream.write("\n")

def cleanup_owned(binding):
    """Recover only this attempt's proven image alias/containers after cancellation."""
    import docker
    binding=Path(binding).resolve();output=binding.parent
    row=load(binding);owned=load(output/"docker-ownership.json")
    if output!=HERE/"runs"/row["id"] or owned["id"]!=row["id"] or owned["tag"]!="gemma-score-discovery:"+row["id"]:
        raise ValueError("Cleanup ownership changed")
    client=docker.from_env(timeout=5);removed=[]
    try:
        for item in client.containers.list(all=True,filters={"ancestor":owned["image_id"]}):
            item.reload()
            if item.attrs["Config"]["Image"]==owned["tag"]:item.stop(timeout=2);item.remove();removed.append(item.id)
        try:client.images.remove(owned["tag"],noprune=True)
        except docker.errors.ImageNotFound:pass
        save(output/"recovery-cleanup.json",{"removed_owned_container_ids":removed,"tag":owned["tag"],"unrelated_containers_modified":False})
    finally:client.close()

async def run(settings):
    plan=load(HERE/"discovery-plan.json");runtime=load(HERE/"runtime.json")
    slot=settings["slot"];meta=load(check_ref(plan["inputs"]))["tasks"][slot["task_id"]]
    if slot not in [s for study in plan["studies"] for s in study["schedule"]]:raise ValueError("Unscheduled attempt")
    output=(HERE/"runs"/slot["id"]).resolve()
    if not output.is_dir() or output.parent!=HERE/"runs":raise ValueError("Owner must reserve exact run destination")
    if os.environ.get("TMPDIR")!=meta["cache_tmpdir"]:raise ValueError("Cache profile changed")
    for ref in plan["runtime_wheels"]:check_ref(ref)
    wheel_dir=ROOT/"experiments/runtime-contract-2026-10-03/wheels-v28"
    sys.path[:0]=[str(p) for p in wheel_dir.glob("*.whl") if p.name.startswith(("adk_submission-","swegemma-"))]
    os.environ.update(OTEL_SDK_DISABLED="true",LITELLM_LOCAL_MODEL_COST_MAP="true")
    import docker
    import yaml
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig
    from swegemma.config import EvalConfig
    from swegemma.context import SwegemmaContext
    from swegemma.models import Task, setup_gemma_model_registry
    import swegemma.evaluate as evaluation
    from swegemma.harness import agent_runner

    profile=runtime["task_profiles"][meta["sandbox_profile"]]
    source=check_ref(profile["task_source"])
    raw=selected_row(source,slot["task_id"])
    field_names={f.name for f in dataclasses.fields(Task)}
    # The gold solution is never requested or propagated. Tests are verifier-only.
    task=Task(**{k:v for k,v in raw.items() if k in field_names and k!="patch"},patch="")
    del raw
    if task.repo!=meta["repository"] or not task.test_patch:raise ValueError("Task/verifier binding incomplete")
    controls=load(check_ref(meta["verifier_controls"]))
    if not controls["qualified"]:raise ValueError("Verifier qualification absent")
    submission=output/"submission";submission.mkdir()
    archive=check_ref(plan["bundles"][slot["arm"]]["archive"])
    with zipfile.ZipFile(archive) as package:
        for name in ("agent.yaml","eval_config.yaml"):(submission/name).write_bytes(package.read(name))
    limits=yaml.safe_load((submission/"eval_config.yaml").read_text())["evaluation"]
    if limits!=plan["bundles"][slot["arm"]]["limits"]:raise ValueError("Submitted/effective limits mismatch")
    client=docker.from_env(timeout=10)
    tag="gemma-score-discovery:"+slot["id"]
    image=client.images.get(runtime["image_tag"])
    if image.id!=meta["image_id"]:raise ValueError("Sandbox image changed")
    try:client.images.get(tag)
    except docker.errors.ImageNotFound:pass
    else:raise ValueError("Owned alias already exists; no retry")
    config=EvalConfig(tasks_path=source,snapshots_dir=ROOT/"official/competition/snapshots",results_dir=output/"private-evaluation",
        submission_dir=submission,models=setup_gemma_model_registry(num_retries=0),image=tag,sandbox="docker",
        wheels_dir=ROOT/profile["wheel_dir"],graph_dir=None,embeddings_dir=None,task_ids=[task.instance_id],
        concurrency=1,display_mode="quiet",**limits,
        events_compaction_config=EventsCompactionConfig(**runtime["compaction"]),context_cache_config=ContextCacheConfig(**runtime["context_cache"]))
    config.results_dir.mkdir()
    # Transport failures stop the attempt. This override is identical in both arms.
    phases={"setup_seconds":None,"agent_seconds":None,"verifier_seconds":0.0,"cleanup_seconds":0.0}
    setup_start=time.perf_counter();start_event=asyncio.Event()
    real_verify=evaluation.verify_task
    async def bounded_verify(*args,**kwargs):
        start=time.perf_counter()
        try:return await asyncio.wait_for(real_verify(*args,**kwargs),plan["verifier_seconds_per_run"])
        finally:phases["verifier_seconds"]=time.perf_counter()-start
    class OneTaskEvaluator(evaluation.Evaluator):
        def _hydrate_task_from_secret(self,t):return t  # No broad secret/gold discovery.
        def _get_secret_bundle_data(self):raise RuntimeError("Broad secret discovery prohibited")
        async def _run_agent_sandbox(self,*args,**kwargs):
            try:return await super()._run_agent_sandbox(*args,**kwargs)
            finally:
                if context.agent_end_time is not None:
                    phases["cleanup_seconds"]+=max(0,time.perf_counter()-context.agent_end_time)
    evaluator=OneTaskEvaluator(config)
    context=SwegemmaContext(docker_manager=evaluator.docker,container_id="",task=task,repo=task.repo,
        problem_statement=task.problem_statement,hints_text=task.hints_text,budget=config.budget,harness=config.harness,graph_dir=None,embeddings_dir=None)
    original_start=context.start_agent_session
    def start_agent():
        original_start();phases["setup_seconds"]=time.perf_counter()-setup_start;start_event.set()
    context.start_agent_session=start_agent
    result=None;error=None;alias_owned=False
    try:
        if not image.tag(*tag.split(":")):raise RuntimeError("Image alias creation failed")
        alias_owned=True
        save(output/"docker-ownership.json",{"id":slot["id"],"tag":tag,"image_id":meta["image_id"]})
        retry_type=agent_runner.ModelRetryPlugin
        with patch.object(agent_runner,"ModelRetryPlugin",lambda:retry_type(max_retries=0)),patch.object(evaluation,"verify_task",bounded_verify):
            attempt=asyncio.create_task(evaluator.evaluate_task(task,context=context))
            begun=asyncio.create_task(start_event.wait())
            done,_=await asyncio.wait([attempt,begun],timeout=plan["setup_seconds_per_run"],return_when=asyncio.FIRST_COMPLETED)
            if not done:
                attempt.cancel();await asyncio.gather(attempt,return_exceptions=True);raise TimeoutError("setup budget exhausted")
            begun.cancel();await asyncio.gather(begun,return_exceptions=True)
            result=await asyncio.wait_for(attempt,60*limits["max_time_minutes"]+plan["verifier_seconds_per_run"]+plan["cleanup_seconds_per_run"])
    except Exception as exc:error=type(exc).__name__ # Never print private verifier exception text.
    finally:
        phases["agent_seconds"]=context.agent_elapsed_seconds
        if phases["setup_seconds"] is None:phases["setup_seconds"]=time.perf_counter()-setup_start
        cleanup_start=time.perf_counter()
        try:
            if alias_owned:
                for item in client.containers.list(all=True,filters={"ancestor":meta["image_id"]}):
                    item.reload()
                    if item.attrs["Config"]["Image"]==tag:item.stop(timeout=3);item.remove()
                client.images.remove(tag,noprune=True)
            if client.images.get(runtime["image_tag"]).id!=meta["image_id"]:raise RuntimeError("Original image binding changed")
        except Exception as exc:error=error or type(exc).__name__
        finally:client.close();phases["cleanup_seconds"]+=time.perf_counter()-cleanup_start
    returned=result.agent_patch if result else ""
    (output/"returned.patch").write_text(returned,encoding="utf-8")
    native={"task_id":task.instance_id,"resolved":bool(result and result.resolved),
            "returned_patch_sha256":digest(output/"returned.patch"),"test_exit_code":result.test_exit_code if result else None,
            "termination":("time_budget" if "timeout" in str(getattr(result,"error_message","")).lower() else
                           "turn_budget" if "turns budget" in str(getattr(result,"error_message","")).lower() else
                           "error" if getattr(result,"error_message",None) else "completed") if result else error,
            "root_calls":getattr(result,"total_llm_calls",None),"tool_calls":getattr(result,"tool_calls",None),
            "infrastructure_error":error,"submitted_patch_lost":bool(context.submitted_patch and context.submitted_patch!=returned),
            "submitted_patch_sha256":hashlib.sha256(context.submitted_patch.encode()).hexdigest() if context.submitted_patch is not None else None,**phases}
    save(output/"verifier.json",native)
    print(json.dumps({"task_id":task.instance_id,"resolved":native["resolved"],"infrastructure_error":error}),flush=True)
    return 1 if error else 0

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--cleanup-only":
        cleanup_owned(sys.argv[2]);raise SystemExit(0)
    settings=json.load(sys.stdin)
    if os.getpgrp()!=os.getpid():os.setsid()
    owned=HERE/"runs"/settings["slot"]["id"]/"linux-ownership.json"
    save(owned,{"id":settings["slot"]["id"],"pid":os.getpid(),"process_group":os.getpgrp(),
                "start_ticks":Path("/proc/self/stat").read_text().split(")",1)[1].split()[19]})
    raise SystemExit(asyncio.run(run(settings)))
