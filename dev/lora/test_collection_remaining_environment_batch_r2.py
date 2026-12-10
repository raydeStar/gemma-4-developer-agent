import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import collection_remaining_environment_batch_r2 as batch


class BatchExecutionTests(unittest.TestCase):
    def run_fixture(self,mode):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);out=root/'batch';out.mkdir();roster=root/'roster';roster.mkdir()
            scheduled=['failed-preparation','first-ready','later-ready']
            plan={'scheduled':scheduled,'source_hashes':{},'max_batch_wall_seconds':60,'max_task_worker_wall_seconds':20}
            (out/'plan.json').write_text(json.dumps(plan))
            prepared=[]
            for iid in scheduled:
                row={'instance_id':iid,'exit_code':1 if iid=='failed-preparation' else 0}
                if row['exit_code']==0:
                    task=roster/'initial-controls-v2'/iid;task.mkdir(parents=True)
                    (task/'plan.json').write_text('{}');row['plan_sha256']=batch.sha(task/'plan.json')
                prepared.append(row)
            (out/'prepared.json').write_text(json.dumps({'plan_sha256':batch.sha(out/'plan.json'),'rows':prepared}))
            invoked=[];client=SimpleNamespace(containers=SimpleNamespace(list=lambda **kwargs:[]),close=lambda:None)
            def execute(command,**kwargs):
                iid=command[-1];invoked.append(iid)
                if mode=='timeout':raise subprocess.TimeoutExpired(command,20)
                if mode=='complete':
                    target=roster/'initial-controls-v2'/iid/'result.json'
                    target.write_text(json.dumps({'state':'INITIAL_CONTROLS_FINISHED','controls_passed':True}))
                return SimpleNamespace(returncode=0)
            with patch.multiple(batch,ROOT=root,ROSTER=roster,OUT=out), patch.object(batch.subprocess,'run',side_effect=execute), \
                 patch.dict('sys.modules',{'docker':SimpleNamespace(from_env=lambda **kwargs:client)}), contextlib.redirect_stdout(io.StringIO()):
                batch.execute()
            return invoked,json.loads((out/'result.json').read_text())

    def test_failed_preparation_never_runs_and_all_slots_remain(self):
        calls,result=self.run_fixture('complete')
        self.assertEqual(calls,['first-ready','later-ready'])
        self.assertEqual((result['scheduled_tasks'],result['accounted_slots'],result['started_tasks']),(3,3,2))
        self.assertEqual(result['preparation_failed_slots'],1)
        self.assertEqual(result['initial_controls_passed'],2)
    def test_timeout_stops_without_retry_or_starting_later_slot(self):
        calls,result=self.run_fixture('timeout')
        self.assertEqual(calls,['first-ready'])
        self.assertEqual(result['stop_reason'],'WORKER_TIMEOUT')
        self.assertEqual(result['unstarted'],['later-ready'])
    def test_absent_terminal_receipt_is_not_treated_as_finished(self):
        calls,result=self.run_fixture('missing')
        self.assertEqual(calls,['first-ready'])
        self.assertEqual(result['stop_reason'],'MISSING_TERMINAL_RECEIPT')
        self.assertEqual(result['unstarted'],['later-ready'])


if __name__=='__main__':unittest.main(verbosity=2)
