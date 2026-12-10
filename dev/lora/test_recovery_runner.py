"""Exercise installed swegemma runner lifecycle with a CPU-only fake sandbox."""
import os
os.environ.update(OTEL_SDK_DISABLED='true',LITELLM_LOCAL_MODEL_COST_MAP='true',CUDA_VISIBLE_DEVICES='')
import asyncio
import hashlib
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from adk_submission import ModelRegistry
from google.adk.agents import LlmAgent
from swegemma.config import EvalConfig
from swegemma.models import Task
from swegemma.harness import agent_runner
from test_recovery_boundary import ScriptedLlm
from recovery_runner import collect_agent


class FakeSandbox:
    def __init__(self):
        self.started=[];self.stopped=[];self.commands=[]
    def start(self):
        self.started.append('synthetic-sandbox');return 'synthetic-sandbox'
    def stop(self, sandbox_id):
        self.stopped.append(sandbox_id)
    def exec(self, sandbox_id, command, *, timeout=None):
        self.commands.append(command)
        return SimpleNamespace(exit_code=0,stdout='sample.py\n',stderr='')


class RunnerTests(unittest.TestCase):
    def fixture(self, *, save_fails=False):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            cfg=EvalConfig(tasks_path=root/'tasks.jsonl',snapshots_dir=root,results_dir=root/'results',
                submission_dir=root,models=ModelRegistry(),sandbox='subprocess',timeout_seconds=300,
                max_tool_calls=36,max_turns=80,max_time_minutes=8,display_mode='quiet',
                graph_dir=str(root/'graphs'),embeddings_dir=str(root/'embeddings'))
            task=Task(instance_id='synthetic_recovery',repo='test/mock_repo',base_commit='123456',
                      problem_statement='Synthetic tool error fixture only')
            model=ScriptedLlm(missing_parameter=True)
            def edit_file(filepath:str,old_string:str,new_string:str)->dict:
                """Synthetic edit that must not execute with a missing argument."""
                raise AssertionError('Malformed tool call executed')
            agent=LlmAgent(name='fixture',model=model,tools=[edit_file],instruction='CPU fixture')
            manager=FakeSandbox()
            saves=[]
            async def save(context,record):
                saves.append({'container_id':context.container_id,'record':record})
                if save_fails:raise OSError('Synthetic failed snapshot')
                return {'state':'SYNTHETIC_BOUNDARY_SAVED'}
            noop=lambda *args,**kwargs:None
            replacements={name:noop for name in ['setup_container_wheels','extract_snapshot',
                'setup_git_exclude','install_editable_package','install_test_dependencies',
                'setup_workspace_test_config','setup_baseline_commit']}
            replacements['compile_submission']=lambda **kwargs:agent
            source_hash=hashlib.sha256(Path(agent_runner.__file__).read_bytes()).hexdigest()
            original_app=agent_runner.App
            original_context=agent_runner.SwegemmaContext
            original_retry=agent_runner.ModelRetryPlugin
            with patch.dict(agent_runner.__dict__,replacements):
                result=asyncio.run(collect_agent(manager,cfg,task,root/'synthetic.tgz',
                    on_boundary=save,expected_runner_sha256=source_hash))
            self.assertIs(agent_runner.App,original_app)
            self.assertIs(agent_runner.SwegemmaContext,original_context)
            self.assertIs(agent_runner.ModelRetryPlugin,original_retry)
            return result,saves,manager,model

    def test_actual_runner_counters_stop_and_cleanup_without_global_patches(self):
        result,saves,manager,model=self.fixture()
        self.assertEqual(result['state'],'BOUNDARY_STOPPED')
        self.assertEqual(result['stop_reason'],'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE')
        self.assertEqual(len(saves),1)
        self.assertEqual(result['model_calls_used'],1)
        self.assertEqual(model.calls,1)
        self.assertEqual(result['tool_calls_used'],0)
        self.assertEqual(saves[0]['record']['budget_at_capture']['remaining_calls'],79)
        self.assertEqual(saves[0]['record']['budget_at_capture']['remaining_tool_calls'],36)
        self.assertEqual(result['harness_model_retries'],0)
        self.assertTrue(result['agent_clock_stopped'])
        self.assertEqual(manager.stopped,manager.started)
        self.assertFalse(any('git add -N' in command for command in manager.commands))

    def test_failed_capture_still_stops_sandbox_without_more_model_calls(self):
        result,saves,manager,model=self.fixture(save_fails=True)
        self.assertEqual(result['state'],'BOUNDARY_STOPPED')
        self.assertEqual(result['stop_reason'],'BOUNDARY_SAVE_FAILED:OSError')
        self.assertEqual(model.calls,1)
        self.assertEqual(manager.stopped,manager.started)
        self.assertTrue(result['agent_clock_stopped'])


if __name__=='__main__':
    unittest.main(verbosity=2)
