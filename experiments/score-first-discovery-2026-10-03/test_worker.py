"""New runner contracts with fake providers/Docker; no real task is opened."""
from __future__ import annotations
import asyncio
from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import task_worker as w
import discovery as d

class Selection(unittest.TestCase):
    def test_select_only_named_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"tasks.jsonl"
            p.write_text('invalid unselected material\n{"instance_id":"synthetic_ok","problem_statement":"toy"}\n{"instance_id":"synthetic_excluded","other":"never parse"}\n')
            self.assertEqual(w.selected_row(p,"synthetic_ok")["problem_statement"],"toy")
    def test_missing_or_duplicated_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"tasks.jsonl";p.write_text('{"instance_id":"synthetic_ok"}\n'*2)
            for task in ("synthetic_ok","synthetic_missing"):
                with self.assertRaises(ValueError):w.selected_row(p,task)

class Worker(unittest.IsolatedAsyncioTestCase):
    async def exercise(self,scenario):
        from cpu_contracts import load_fixture_library
        f,_=load_fixture_library()
        import docker
        import swegemma.evaluate as evaluation
        import swegemma.models as models
        captured={"models":None,"task":None,"removed":[],"stopped":[],"tags":[]}
        class Images:
            def get(self,name):
                if name.startswith("gemma-score-discovery:"):raise docker.errors.ImageNotFound("synthetic absent")
                return SimpleNamespace(id="synthetic_image",tag=lambda *a:captured["tags"].append(a) or True)
            def remove(self,tag,**kwargs):captured["removed"].append(tag)
        class Container:
            def __init__(self,name):self.attrs={"Config":{"Image":name}}
            def reload(self):pass
            def stop(self,**kwargs):captured["stopped"].append(self.attrs["Config"]["Image"])
            def remove(self):pass
        client=SimpleNamespace(images=Images(),containers=SimpleNamespace(list=lambda **kw:[
            Container("gemma-score-discovery:synthetic-1"),Container("unrelated-project:running")]),close=lambda:None)
        class Evaluator:
            def __init__(self,config):self.config=config;self.docker=f.FakeManager()
            async def evaluate_task(self,task,context=None):
                captured["task"]=task
                if scenario=="setup_timeout":await asyncio.sleep(.04)
                if scenario=="provider_error":raise ConnectionError("synthetic provider unavailable")
                context.start_agent_session();context.stop_agent_session()
                if scenario=="verifier_timeout":
                    return await evaluation.verify_task()
                return SimpleNamespace(agent_patch=f.PATCH_TEXT,resolved=scenario=="pass",test_exit_code=0 if scenario=="pass" else 1,
                    total_llm_calls=2,tool_calls=1,error_message=None)
        async def slow_verify():await asyncio.sleep(.04)
        def registry(**kwargs):captured["models"]=kwargs;return f.model_registry(f.ScriptedModel([]))
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            folder=Path(tmp);slot={"id":"synthetic-1","arm":"time6","task_id":"synthetic_task","trial":1,"status":"UNRUN"}
            (folder/"runs"/slot["id"]).mkdir(parents=True)
            meta={"sandbox_profile":"synthetic","cache_tmpdir":tmp,"repository":"synthetic/toy","image_id":"synthetic_image",
                  "verifier_controls":{"path":"synthetic-controls"}}
            plan=d.load(d.HERE/"discovery-plan.json")
            plan.update(inputs={"path":"synthetic-inputs"},studies=[{"schedule":[slot]}],setup_seconds_per_run=.01,verifier_seconds_per_run=.01)
            runtime={"image_tag":"synthetic_base","task_profiles":{"synthetic":{"task_source":{"path":"synthetic-source"},"wheel_dir":"synthetic-wheels"}},
                "compaction":{"compaction_interval":5,"overlap_size":2,"token_threshold":14336,"event_retention_size":5},
                "context_cache":{"min_tokens":2048,"ttl_seconds":1800,"cache_intervals":10}}
            real_load=w.load;real_check=w.check_ref
            def read(path):
                if Path(path).name=="discovery-plan.json":return plan
                if Path(path).name=="runtime.json":return runtime
                if str(path)=="synthetic-inputs":return {"tasks":{"synthetic_task":meta}}
                if str(path)=="synthetic-controls":return {"qualified":True}
                return real_load(path)
            def ref(r):return Path(r["path"]) if r["path"].startswith("synthetic") else real_check(r)
            stack.enter_context(patch.object(w,"HERE",folder));stack.enter_context(patch.object(w,"load",read));stack.enter_context(patch.object(w,"check_ref",ref))
            stack.enter_context(patch.object(w,"selected_row",lambda *a:{"instance_id":"synthetic_task","repo":"synthetic/toy","base_commit":"toy",
                "problem_statement":"inspect toy","patch":"synthetic GOLD NEVER PROPAGATED","test_patch":"synthetic private verifier"}))
            stack.enter_context(patch.dict(os.environ,{"TMPDIR":tmp},clear=False))
            stack.enter_context(patch.object(docker,"from_env",lambda **kw:client))
            stack.enter_context(patch.object(evaluation,"Evaluator",Evaluator));stack.enter_context(patch.object(evaluation,"verify_task",slow_verify))
            stack.enter_context(patch.object(models,"setup_gemma_model_registry",registry))
            code=await w.run({"slot":slot})
            receipt=d.load(folder/"runs"/slot["id"]/"verifier.json")
            self.assertEqual(captured["models"],{"num_retries":0})
            if captured["task"]:self.assertEqual(captured["task"].patch,"")
            self.assertEqual(captured["stopped"],["gemma-score-discovery:synthetic-1"])
            self.assertEqual(captured["removed"],["gemma-score-discovery:synthetic-1"])
            self.assertEqual(receipt["returned_patch_sha256"],d.digest(folder/"runs"/slot["id"]/"returned.patch"))
            return code,receipt
    async def test_pass_patch_and_owned_cleanup(self):
        code,r=await self.exercise("pass");self.assertEqual(code,0);self.assertTrue(r["resolved"])
    async def test_valid_failure_kept(self):
        code,r=await self.exercise("fail");self.assertEqual(code,0);self.assertFalse(r["resolved"]);self.assertEqual(r["test_exit_code"],1)
    async def test_setup_timeout_no_retry(self):
        code,r=await self.exercise("setup_timeout");self.assertEqual(code,1);self.assertEqual(r["infrastructure_error"],"TimeoutError")
    async def test_verifier_timeout_no_retry(self):
        code,r=await self.exercise("verifier_timeout");self.assertEqual(code,1);self.assertEqual(r["infrastructure_error"],"TimeoutError")
    async def test_provider_failure_not_model_rejection(self):
        code,r=await self.exercise("provider_error");self.assertEqual(code,1);self.assertEqual(r["infrastructure_error"],"ConnectionError")
    async def test_official_retry_interfaces_zero(self):
        from cpu_contracts import load_fixture_library
        load_fixture_library()
        from swegemma.models import setup_gemma_model_registry
        from adk_eval_core.plugins import ModelRetryPlugin
        registry=setup_gemma_model_registry(api_base="http://127.0.0.1:1/v1",api_key="synthetic",num_retries=0)
        self.assertTrue(all(model._additional_args["num_retries"]==0 for model in registry.get_all()))
        model=SimpleNamespace(generate_content_async=lambda *a:(_ for _ in ()).throw(AssertionError("would retry")))
        context=SimpleNamespace(agent=SimpleNamespace(canonical_model=model))
        result=await ModelRetryPlugin(max_retries=0).on_model_error_callback(callback_context=context,llm_request=None,error=ConnectionError("synthetic"))
        self.assertIsNone(result)

if __name__=="__main__":unittest.main(verbosity=2)
