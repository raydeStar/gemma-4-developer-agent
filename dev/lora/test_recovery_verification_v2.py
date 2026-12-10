"""Real pytest fixture runs and forged-event rejection; no repository tasks."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from recovery_verification_v2 import classify,classify_initial_controls,MAIN_REPORT,SUBTEST_REPORTS,SCHEMA

NODE='test_fixture.py::test_one'
SUBTYPE='pytest_subtests.plugin.SubTestReport'


def report_fixture(sub_outcomes=(),main_outcome='passed'):
    events=[]
    def add(phase,outcome,kind='test'):
        event={'sequence':len(events),'nodeid':NODE,'when':phase,'outcome':outcome,'wasxfail':False,
               'report_class':MAIN_REPORT if kind=='test' else SUBTYPE,'kind':kind,'rerun_index':None}
        if kind=='subtest':event.update(subtest_index=len(events)-1,subtest_context={'msg':'fixture','kwargs':{}})
        events.append(event)
    add('setup','passed')
    for outcome in sub_outcomes:add('call',outcome,'subtest')
    add('call',main_outcome);add('teardown','passed')
    return {'schema':SCHEMA,'nonce':'fixture','collected':[NODE],'collection_errors':[],
            'events':events,'pytest_exit_code':int(main_outcome=='failed' or 'failed' in sub_outcomes),
            'report_types':{key:{'source_sha256':'a'*64} for key in (MAIN_REPORT,SUBTYPE)}}


def verdict(report,exit_code=None):
    return classify(report,expected_ids=[NODE],nonce='fixture',
                    process_exit_code=report['pytest_exit_code'] if exit_code is None else exit_code)


class EventClassificationTests(unittest.TestCase):
    def test_invalid_receipt_shapes_are_rejected(self):
        self.assertEqual(classify({},expected_ids=None,nonce='fixture',process_exit_code=0)['reason'],'INVALID_EXPECTED_IDS')
        report=report_fixture();report['events'][0]['nodeid']=[]
        self.assertEqual(verdict(report)['reason'],'UNEXPECTED_TEST_OR_PHASE')
        report=report_fixture();report['events'][1]['sequence']=True
        self.assertEqual(verdict(report)['reason'],'EVENT_SEQUENCE_INVALID')
        report=report_fixture();report['report_types'][MAIN_REPORT]['source_sha256']='z'*64
        self.assertEqual(verdict(report)['reason'],'REPORT_TYPE_PROVENANCE_INVALID')

    def test_failure_in_subtest_fails_parent_even_if_parent_report_passes(self):
        result=verdict(report_fixture(['passed','failed','passed']))
        self.assertEqual((result['state'],result['failed'],result['subtest_reports']),('FAIL',1,3))
        self.assertEqual(result['outcomes'][NODE],'failed')

    def test_duplicate_main_phase_unknown_class_and_retry_are_errors(self):
        original=report_fixture(['passed'])
        duplicate=copy.deepcopy(original)
        duplicate['events'].append({**duplicate['events'][-2],'sequence':len(duplicate['events'])})
        self.assertEqual(verdict(duplicate)['reason'],'REPEATED_MAIN_TEST_PHASE')
        unknown=copy.deepcopy(original);unknown['events'][1]['report_class']='unknown.Report'
        self.assertEqual(verdict(unknown)['reason'],'UNBOUND_REPORT_TYPE')
        retry=copy.deepcopy(original);retry['events'][2]['rerun_index']=1
        self.assertEqual(verdict(retry)['reason'],'RETRY_REPORT_NOT_ADMITTED')

    def test_subtest_skip_xfail_and_bad_order_are_not_success(self):
        skipped=report_fixture(['skipped'])
        self.assertEqual(verdict(skipped)['state'],'INCOMPLETE')
        xfail=report_fixture(['passed']);xfail['events'][1]['wasxfail']=True
        self.assertEqual(verdict(xfail)['state'],'INCOMPLETE')
        order=report_fixture(['passed']);order['events'][1]['subtest_index']=2
        self.assertEqual(verdict(order)['reason'],'SUBTEST_BOUNDARY_OR_CONTEXT_INVALID')
        order=report_fixture([]);order['events'][0]['when']='call';order['events'][1]['when']='setup'
        self.assertEqual(verdict(order)['reason'],'MAIN_PHASE_ORDER_INVALID')

    def test_old_receipts_and_inconsistent_exit_are_not_reinterpreted(self):
        old=report_fixture();old['schema']='recovery-pytest-events-v1'
        self.assertEqual(verdict(old)['reason'],'MISSING_OR_UNBOUND_REPORT')
        self.assertEqual(verdict(report_fixture(['failed']),exit_code=0)['reason'],'INVALID_OR_MISMATCHED_EXIT_CODE')
        timeout=report_fixture(['passed'])
        self.assertEqual(verdict(timeout,exit_code=124)['state'],'ERROR')

    def test_controls_require_declared_parent_test_to_change_outcome(self):
        empty=verdict(report_fixture(['failed']))
        reference=verdict(report_fixture(['passed']))
        self.assertEqual(classify_initial_controls(empty,reference,f2p_ids=[NODE],p2p_ids=[])['state'],'INITIAL_CONTROLS_PASS')
        self.assertEqual(classify_initial_controls(reference,reference,f2p_ids=[NODE],p2p_ids=[])['state'],'NOT_READY')


class RealPytestTests(unittest.TestCase):
    def fixture(self,source,node,expected,conftest=''):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'test_fixture.py').write_text(source)
            if conftest:(root/'conftest.py').write_text(conftest)
            config=root/'config.json';output=root/'report.json'
            ids=['test_fixture.py::'+node]
            config.write_text(json.dumps({'expected_ids':ids,'nonce':'fixture'}))
            env={**os.environ,'CUDA_VISIBLE_DEVICES':'','PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1'}
            if importlib.util.find_spec('pytest_subtests'):env['PYTEST_PLUGINS']='pytest_subtests.plugin'
            else:env.pop('PYTEST_PLUGINS',None)
            result=subprocess.run([sys.executable,str(Path(__file__).with_name('recovery_verification_v2.py')),str(config),str(output)],
                cwd=root,env=env,capture_output=True,text=True,timeout=25)
            self.assertTrue(output.exists(),(result.returncode,result.stdout,result.stderr))
            report=json.loads(output.read_text())
            actual=classify(report,expected_ids=ids,nonce='fixture',process_exit_code=result.returncode)
            self.assertEqual(actual['state'],expected,(actual,result.stdout,result.stderr))
            self.assertTrue(all('report_class' in e for e in report['events']))
            return report,actual

    def test_regular_pass_and_failure(self):
        for condition,state in [('True','PASS'),('False','FAIL')]:
            with self.subTest(state=state):self.fixture('def test_one(): assert '+condition+'\n','test_one',state)

    def test_pytest_fixture_subtests(self):
        for condition,state in [('i < 3','PASS'),('i < 2','FAIL')]:
            with self.subTest(state=state):
                report,result=self.fixture('def test_one(subtests):\n    for i in range(3):\n        with subtests.test(i=i):\n            assert '+condition+'\n','test_one',state)
                self.assertEqual(result['subtest_reports'],3)
                self.assertTrue(all(e['report_class'] in SUBTEST_REPORTS for e in report['events'] if e['kind']=='subtest'))

    def test_unittest_subtests(self):
        for condition,state in [('i < 3','PASS'),('i < 2','FAIL')]:
            with self.subTest(state=state):
                _,result=self.fixture('import unittest\nclass TestOne(unittest.TestCase):\n    def test_one(self):\n        for i in range(3):\n            with self.subTest(i=i):\n                self.assertTrue('+condition+')\n','TestOne::test_one',state)
                self.assertEqual(result['subtest_reports'],3)

    def test_skipped_and_xfailed_subtests_are_incomplete(self):
        for expression in ('pytest.skip("fixture")','pytest.xfail("fixture")'):
            with self.subTest(expression=expression):
                self.fixture('import pytest\ndef test_one(subtests):\n    with subtests.test(i=1):\n        '+expression+'\n','test_one','INCOMPLETE')

    def test_setup_and_teardown_errors(self):
        for fixture in ('raise RuntimeError("fixture")','yield\n    raise RuntimeError("fixture")'):
            with self.subTest(fixture=fixture):
                self.fixture('import pytest\n@pytest.fixture\ndef broken():\n    '+fixture+'\ndef test_one(broken): pass\n','test_one','ERROR')

    def test_duplicate_main_report_plugin_is_rejected(self):
        # Emit via the active plugin manager; no second test execution is needed.
        plugin=('seen=False\nmanager=None\ndef pytest_configure(config):\n    global manager\n    manager=config.hook\n'
                'def pytest_runtest_logreport(report):\n    global seen\n    if report.when=="call" and not seen:\n'
                '        seen=True\n        manager.pytest_runtest_logreport(report=report)\n')
        _,result=self.fixture('def test_one(): assert True\n','test_one','ERROR',conftest=plugin)
        self.assertEqual(result['reason'],'REPEATED_MAIN_TEST_PHASE')


if __name__=='__main__':unittest.main(verbosity=2)
