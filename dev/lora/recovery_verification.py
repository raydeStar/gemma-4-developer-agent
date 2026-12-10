"""Explicit pytest identities/outcomes for recovery-data admission; no stdout verdicts.

As a script: python recovery_verification.py config.json report.json
The caller runs this in a fresh verifier environment with a separate 300-second
process cap. It must bind source/test hashes and keep the report away from agents.
"""
import json
from pathlib import Path
import sys


def classify(report, *, expected_ids, nonce, process_exit_code):
    """All expected calls and both fixture phases must be observed exactly once."""
    result={'state':'ERROR','passed':0,'failed':0,'expected':len(expected_ids),'outcomes':{}}
    if (not expected_ids or any(not isinstance(x,str) or not x for x in expected_ids)
            or len(set(expected_ids))!=len(expected_ids)):
        return {**result,'reason':'INVALID_EXPECTED_IDS'}
    if not isinstance(report,dict) or report.get('schema')!='recovery-pytest-events-v1' or report.get('nonce')!=nonce:
        return {**result,'reason':'MISSING_OR_UNBOUND_REPORT'}
    if process_exit_code not in (0,1) or report.get('pytest_exit_code')!=process_exit_code:
        return {**result,'reason':'INVALID_OR_MISMATCHED_EXIT_CODE'}
    if report.get('collection_errors'):
        return {**result,'reason':'COLLECTION_ERROR'}
    collected=report.get('collected',[])
    if len(collected)!=len(set(collected)) or set(collected)!=set(expected_ids):
        return {**result,'state':'INCOMPLETE','reason':'COLLECTED_IDS_DIFFER_FROM_EXPECTED'}
    phases={node:{} for node in expected_ids}
    for event in report.get('events',[]):
        node,phase=event.get('nodeid'),event.get('when')
        if node not in phases or phase not in ('setup','call','teardown') or phase in phases[node]:
            return {**result,'reason':'UNEXPECTED_OR_REPEATED_TEST_PHASE'}
        phases[node][phase]=event
    for node,events in phases.items():
        if set(events)!=set(('setup','call','teardown')):
            if any(e.get('outcome')=='failed' for e in events.values()):
                return {**result,'reason':'FIXTURE_OR_MISSING_PHASE_ERROR'}
            return {**result,'state':'INCOMPLETE','reason':'TEST_PHASE_MISSING'}
        if any(events[p].get('outcome')=='failed' for p in ('setup','teardown')):
            return {**result,'reason':'FIXTURE_ERROR'}
        if (any(e.get('wasxfail',False) or e.get('outcome')=='skipped' for e in events.values())
                or any(events[p].get('outcome')!='passed' for p in ('setup','teardown'))):
            return {**result,'state':'INCOMPLETE','reason':'SKIPPED_OR_EXPECTED_FAILURE'}
        outcome=events['call'].get('outcome')
        if outcome not in ('passed','failed'):
            return {**result,'reason':'UNKNOWN_CALL_OUTCOME'}
        result['outcomes'][node]=outcome
        result[outcome]+=1
    expected_exit=1 if result['failed'] else 0
    if process_exit_code!=expected_exit:
        return {**result,'reason':'OUTCOMES_DISAGREE_WITH_EXIT'}
    return {**result,'state':'FAIL' if result['failed'] else 'PASS','reason':'ALL_EXPECTED_TESTS_ACCOUNTED_FOR'}


def classify_initial_controls(empty, reference, *, f2p_ids, p2p_ids):
    """Do not call an environment ready merely because some test failed."""
    expected=set(f2p_ids)|set(p2p_ids)
    if not f2p_ids or set(f2p_ids)&set(p2p_ids) or len(expected)!=len(f2p_ids)+len(p2p_ids):
        return {'state':'NOT_READY','reason':'INVALID_CONTROL_IDENTITIES'}
    if (empty.get('state')!='FAIL' or reference.get('state')!='PASS'
            or set(empty.get('outcomes',{}))!=expected or set(reference.get('outcomes',{}))!=expected):
        return {'state':'NOT_READY','reason':'CONTROL_RUNS_NOT_COMPLETE'}
    if (any(empty['outcomes'][n]!='failed' for n in f2p_ids)
            or any(empty['outcomes'][n]!='passed' for n in p2p_ids)
            or any(reference['outcomes'][n]!='passed' for n in expected)):
        return {'state':'NOT_READY','reason':'CONTROL_BEHAVIOR_MISMATCH'}
    return {'state':'INITIAL_CONTROLS_PASS','f2p_count':len(f2p_ids),'p2p_count':len(p2p_ids),
            'repeat_stability_verified':False}


class EventCollector:
    def __init__(self,nonce):
        self.report={'schema':'recovery-pytest-events-v1','nonce':nonce,'collected':[],
                     'collection_errors':[],'events':[],'pytest_exit_code':None}
    def pytest_collection_finish(self,session):
        self.report['collected']=[item.nodeid for item in session.items]
    def pytest_collectreport(self,report):
        if report.failed:
            self.report['collection_errors'].append(report.nodeid)
    def pytest_runtest_logreport(self,report):
        self.report['events'].append({'nodeid':report.nodeid,'when':report.when,
                                     'outcome':report.outcome,'wasxfail':hasattr(report,'wasxfail')})
    def pytest_sessionfinish(self,session,exitstatus):
        self.report['pytest_exit_code']=int(exitstatus)


def main():
    import pytest
    config_path,report_path=map(Path,sys.argv[1:])
    config=json.loads(config_path.read_text())
    ids=config['expected_ids']
    if (not isinstance(ids,list) or not ids or any(not isinstance(x,str) or not x or x.startswith('-') for x in ids)
            or len(ids)!=len(set(ids)) or not isinstance(config.get('nonce'),str) or not config['nonce']):
        raise ValueError('Explicit unique test selectors and nonce required')
    collector=EventCollector(config['nonce'])
    # Reserve the receipt before executing tests. Yesterday's success gets no second chair.
    with report_path.open('x',encoding='utf-8') as stream:
        code=pytest.main(['-q','--tb=short','-o','addopts=','--rootdir=.',*ids],plugins=[collector])
        collector.report['pytest_exit_code']=int(code)
        json.dump(collector.report,stream,indent=2);stream.write('\n')
    raise SystemExit(int(code))


if __name__=='__main__':main()
