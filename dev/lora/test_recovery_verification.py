"""Real CPU pytest subprocess fixtures, with no task or reference-patch material."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from recovery_verification import classify,classify_initial_controls


def report_for(outcomes):
    return {'schema':'recovery-pytest-events-v1','nonce':'fixture-nonce','collected':list(outcomes),
        'collection_errors':[],'pytest_exit_code':int('failed' in outcomes.values()),
        'events':[{'nodeid':node,'when':phase,'outcome':outcome if phase=='call' else 'passed','wasxfail':False}
                  for node,outcome in outcomes.items() for phase in ('setup','call','teardown')]}


class VerificationTests(unittest.TestCase):
    def classify(self,report,expected=None,exit_code=None):
        return classify(report,expected_ids=expected or ['test_a.py::test_one','test_a.py::test_two'],
            nonce='fixture-nonce',process_exit_code=report['pytest_exit_code'] if exit_code is None else exit_code)

    def test_all_named_tests_and_exit_are_required(self):
        report=report_for({'test_a.py::test_one':'passed','test_a.py::test_two':'passed'})
        self.assertEqual(self.classify(report)['state'],'PASS')
        self.assertEqual(self.classify(report,exit_code=124)['state'],'ERROR')
        report['collected'].pop()
        self.assertEqual(self.classify(report)['state'],'INCOMPLETE')

    def test_repeated_skipped_unknown_and_fixture_phases_cannot_pass(self):
        original=report_for({'test_a.py::test_one':'passed','test_a.py::test_two':'passed'})
        duplicate=copy.deepcopy(original);duplicate['events'].append(duplicate['events'][1])
        self.assertEqual(self.classify(duplicate)['state'],'ERROR')
        skipped=copy.deepcopy(original);skipped['events'][1]['outcome']='skipped'
        self.assertEqual(self.classify(skipped)['state'],'INCOMPLETE')
        fixture=copy.deepcopy(original);fixture['events'][0]['outcome']='failed';fixture['pytest_exit_code']=1
        self.assertEqual(self.classify(fixture)['reason'],'FIXTURE_ERROR')
        unknown=copy.deepcopy(original);unknown['events'][1]['outcome']='unknown'
        self.assertEqual(self.classify(unknown)['state'],'ERROR')

    def test_failure_must_be_the_declared_bug_test_and_regressions_must_pass(self):
        nodes=['test_a.py::test_one','test_a.py::test_two']
        empty=self.classify(report_for({nodes[0]:'failed',nodes[1]:'passed'}))
        reference=self.classify(report_for(dict.fromkeys(nodes,'passed')))
        self.assertEqual(classify_initial_controls(empty,reference,f2p_ids=nodes[:1],p2p_ids=nodes[1:])['state'],'INITIAL_CONTROLS_PASS')
        wrong=self.classify(report_for({nodes[0]:'passed',nodes[1]:'failed'}))
        self.assertEqual(classify_initial_controls(wrong,reference,f2p_ids=nodes[:1],p2p_ids=nodes[1:])['state'],'NOT_READY')

    def test_real_pytest_success_failure_skip_and_bad_selector(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            (root/'test_fixture.py').write_text('import pytest\ndef test_ok(): assert True\ndef test_bad(): assert False\n@pytest.mark.skip(reason="fixture")\ndef test_skip(): pass\n')
            runner=Path(__file__).with_name('recovery_verification.py')
            for index,(name,state) in enumerate([('test_ok','PASS'),('test_bad','FAIL'),('test_skip','INCOMPLETE'),('test_absent','ERROR')]):
                config=root/f'config{index}.json';report_path=root/f'report{index}.json'
                expected=['test_fixture.py::'+name]
                config.write_text(json.dumps({'expected_ids':expected,'nonce':'fixture-nonce'}))
                environment={**os.environ,'CUDA_VISIBLE_DEVICES':'','PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1'}
                result=subprocess.run([sys.executable,str(runner),str(config),str(report_path)],cwd=root,
                    env=environment,capture_output=True,text=True,timeout=20)
                self.assertTrue(report_path.exists(),(result.returncode,result.stdout,result.stderr))
                report=json.loads(report_path.read_text())
                verdict=classify(report,expected_ids=expected,nonce='fixture-nonce',process_exit_code=result.returncode)
                self.assertEqual(verdict['state'],state,(name,result.stdout,result.stderr,verdict))


if __name__=='__main__':unittest.main(verbosity=2)
