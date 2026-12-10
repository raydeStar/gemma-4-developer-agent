"""Named pytest outcomes with explicit main-report and subtest provenance.

Standalone verifier for a future admitted environment. Old v1 receipts cannot be
upgraded: they do not contain the report classes this version requires.
"""
import hashlib
import importlib
import json
from pathlib import Path
import platform
import re
import sys

MAIN_REPORT='_pytest.reports.TestReport'
SUBTEST_REPORTS={'pytest_subtests.plugin.SubTestReport','_pytest.subtests.SubtestReport'}
SCHEMA='recovery-pytest-events-v2'


def classify(report, *, expected_ids, nonce, process_exit_code):
    result={'state':'ERROR','passed':0,'failed':0,'expected':len(expected_ids) if isinstance(expected_ids,list) else 0,'outcomes':{},
            'subtest_counts':{'passed':0,'failed':0,'skipped':0},'subtest_reports':0}
    def reject(reason,state='ERROR'):
        return {**result,'state':state,'reason':reason}
    if (not isinstance(expected_ids,list) or not expected_ids
            or any(not isinstance(x,str) or not x for x in expected_ids)
            or len(set(expected_ids))!=len(expected_ids)):
        return reject('INVALID_EXPECTED_IDS')
    if not isinstance(report,dict) or report.get('schema')!=SCHEMA or report.get('nonce')!=nonce:
        return reject('MISSING_OR_UNBOUND_REPORT')
    if process_exit_code not in (0,1) or report.get('pytest_exit_code')!=process_exit_code:
        return reject('INVALID_OR_MISMATCHED_EXIT_CODE')
    if report.get('collection_errors'):return reject('COLLECTION_ERROR')
    collected=report.get('collected',[])
    if (not isinstance(collected,list) or any(not isinstance(x,str) for x in collected)
            or len(collected)!=len(set(collected)) or set(collected)!=set(expected_ids)):
        return reject('COLLECTED_IDS_DIFFER_FROM_EXPECTED','INCOMPLETE')
    provenance=report.get('report_types')
    if not isinstance(provenance,dict) or MAIN_REPORT not in provenance:
        return reject('REPORT_TYPE_PROVENANCE_MISSING')
    for key,entry in provenance.items():
        if (key not in SUBTEST_REPORTS|{MAIN_REPORT} or not isinstance(entry,dict)
                or not isinstance(entry.get('source_sha256'),str) or not re.fullmatch('[0-9a-f]{64}',entry['source_sha256'])):
            return reject('REPORT_TYPE_PROVENANCE_INVALID')
    mains={node:{} for node in expected_ids};subs={node:[] for node in expected_ids}
    events=report.get('events')
    if not isinstance(events,list):return reject('EVENT_LIST_MISSING')
    for sequence,event in enumerate(events):
        if not isinstance(event,dict) or type(event.get('sequence')) is not int or event['sequence']!=sequence:
            return reject('EVENT_SEQUENCE_INVALID')
        node,phase=event.get('nodeid'),event.get('when')
        if not isinstance(node,str) or node not in mains or phase not in ('setup','call','teardown'):
            return reject('UNEXPECTED_TEST_OR_PHASE')
        if event.get('outcome')=='rerun' or event.get('rerun_index',0) not in (None,0):
            return reject('RETRY_REPORT_NOT_ADMITTED')
        if event.get('outcome') not in ('passed','failed','skipped'):
            return reject('UNKNOWN_OUTCOME')
        if type(event.get('wasxfail')) is not bool:
            return reject('XFAIL_PROVENANCE_MISSING')
        kind,report_type=event.get('kind'),event.get('report_class')
        if report_type not in provenance:return reject('UNBOUND_REPORT_TYPE')
        if kind=='test' and report_type==MAIN_REPORT:
            if phase in mains[node]:return reject('REPEATED_MAIN_TEST_PHASE')
            mains[node][phase]=event
        elif kind=='subtest' and report_type in SUBTEST_REPORTS:
            if (phase!='call' or not isinstance(event.get('subtest_context'),dict)
                    or event.get('subtest_index')!=len(subs[node])
                    or 'setup' not in mains[node] or 'call' in mains[node] or 'teardown' in mains[node]):
                return reject('SUBTEST_BOUNDARY_OR_CONTEXT_INVALID')
            subs[node].append(event);result['subtest_reports']+=1
            result['subtest_counts'][event['outcome']]+=1
        else:return reject('UNKNOWN_REPORT_CLASS_OR_KIND')
    for node,phases in mains.items():
        if set(phases)!=set(('setup','call','teardown')):
            if any(e['outcome']=='failed' for e in phases.values()):return reject('FIXTURE_OR_MISSING_PHASE_ERROR')
            return reject('TEST_PHASE_MISSING','INCOMPLETE')
        if not phases['setup']['sequence']<phases['call']['sequence']<phases['teardown']['sequence']:
            return reject('MAIN_PHASE_ORDER_INVALID')
        if any(phases[p]['outcome']=='failed' for p in ('setup','teardown')):
            return reject('FIXTURE_ERROR')
        all_events=list(phases.values())+subs[node]
        if any(e['wasxfail'] or e['outcome']=='skipped' for e in all_events):
            return reject('SKIPPED_OR_EXPECTED_FAILURE','INCOMPLETE')
        outcome='failed' if phases['call']['outcome']=='failed' or any(e['outcome']=='failed' for e in subs[node]) else 'passed'
        result['outcomes'][node]=outcome;result[outcome]+=1
    if process_exit_code!=int(result['failed']>0):return reject('OUTCOMES_DISAGREE_WITH_EXIT')
    return {**result,'state':'FAIL' if result['failed'] else 'PASS','reason':'ALL_EXPECTED_TESTS_ACCOUNTED_FOR'}


def classify_initial_controls(empty,reference, *, f2p_ids,p2p_ids):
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
        import pytest
        self.classes={};self.indices={}
        provenance={}
        for qualified in (MAIN_REPORT,*sorted(SUBTEST_REPORTS)):
            module_name,class_name=qualified.rsplit('.',1)
            try:module=importlib.import_module(module_name);cls=getattr(module,class_name)
            except (ImportError,AttributeError):continue
            source=Path(module.__file__)
            self.classes[cls]=qualified
            provenance[qualified]={'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
                                   'module_file':str(source)}
        self.report={'schema':SCHEMA,'nonce':nonce,'collected':[],'collection_errors':[],
            'events':[],'pytest_exit_code':None,'report_types':provenance,
            'runtime':{'python':platform.python_version(),'pytest':pytest.__version__},
            'subtest_context_policy':'Diagnostic repr plus occurrence index; context values are not serialized Python objects.'}

    def pytest_collection_finish(self,session):
        self.report['collected']=[item.nodeid for item in session.items]

    def pytest_collectreport(self,report):
        if report.failed:self.report['collection_errors'].append(report.nodeid)

    def pytest_runtest_logreport(self,report):
        from _pytest._io.saferepr import saferepr
        qualified=type(report).__module__+'.'+type(report).__qualname__
        known=self.classes.get(type(report))
        kind='test' if known==MAIN_REPORT else 'subtest' if known in SUBTEST_REPORTS else 'unknown'
        event={'sequence':len(self.report['events']),'nodeid':report.nodeid,'when':report.when,
               'outcome':report.outcome,'wasxfail':hasattr(report,'wasxfail'),
               'report_class':qualified,'kind':kind,'rerun_index':getattr(report,'rerun',None)}
        if kind=='subtest':
            context=report.context
            event['subtest_context']={'msg':saferepr(context.msg,maxsize=2048),
                'kwargs':{str(k):saferepr(v,maxsize=2048) for k,v in context.kwargs.items()}}
            event['subtest_index']=self.indices.get(report.nodeid,0)
            self.indices[report.nodeid]=event['subtest_index']+1
        self.report['events'].append(event)

    def pytest_sessionfinish(self,session,exitstatus):
        self.report['pytest_exit_code']=int(exitstatus)


def main():
    import pytest
    config_path,report_path=map(Path,sys.argv[1:])
    config=json.loads(config_path.read_text());ids=config['expected_ids']
    if (not isinstance(ids,list) or not ids or any(not isinstance(x,str) or not x or x.startswith('-') for x in ids)
            or len(ids)!=len(set(ids)) or not isinstance(config.get('nonce'),str) or not config['nonce']):
        raise ValueError('Explicit unique test selectors and nonce required')
    collector=EventCollector(config['nonce'])
    with report_path.open('x',encoding='utf-8') as stream:
        code=pytest.main(['-q','--tb=short','-o','addopts=','--rootdir=.',*ids],plugins=[collector])
        collector.report['pytest_exit_code']=int(code)
        json.dump(collector.report,stream,indent=2);stream.write('\n')
    raise SystemExit(int(code))


if __name__=='__main__':main()
