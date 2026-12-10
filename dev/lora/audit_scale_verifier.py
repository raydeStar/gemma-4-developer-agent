"""Exercise the pinned publisher verifier with synthetic, contradictory receipts."""
import asyncio
from datetime import datetime,timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'eval/lora/recovery-review-20261012'
SOURCE=OUT/'prospective-roster/source-environment-docs/aweagent__core__eval__utils.py'


def main():
    references=json.loads((SOURCE.parent/'upstream-helper-receipt.json').read_text())['rows']
    reference=next(r for r in references if r['path']=='aweagent/core/eval/utils.py')
    actual=hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    if actual!=reference['sha256']:raise ValueError('Upstream source changed')
    spec=importlib.util.spec_from_file_location('pinned_scale_verifier_audit',SOURCE)
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    cases=[
        {'name':'success_marker_despite_timeout_exit','exit_code':124,'stdout':'<pytest>true</pytest>',
         'our_required_classification':'ERROR'},
        {'name':'one_pass_for_two_expected_tests_without_xml','exit_code':0,'stdout':'1 passed in 0.01s',
         'our_required_classification':'INCOMPLETE'},
        {'name':'success_marker_with_one_skipped_test','exit_code':0,'stdout':'1 passed, 1 skipped\n<pytest>true</pytest>',
         'our_required_classification':'INCOMPLETE'},
    ]
    expected=['test_fixture.py::test_one','test_fixture.py::test_two']
    results=[]
    async def run(case):
        class Session:
            async def upload_file(self,*args):pass
            async def execute(self,*args,**kwargs):
                return SimpleNamespace(output=case['stdout'],exit_code=case['exit_code'])
            async def download_file(self,*args):raise FileNotFoundError('Synthetic missing XML')
        accepted,_,details=await module.run_tests_with_runner(Session(),'/synthetic',expected,timeout=300)
        return {**case,'expected_tests':len(expected),'upstream_accepted':accepted,'upstream_details':details}
    for case in cases:
        result=asyncio.run(run(case))
        if result['upstream_accepted'] is not True:raise AssertionError('Source behavior changed; inspect before adopting finding')
        results.append(result)
    receipt={'at_utc':datetime.now(timezone.utc).isoformat(),'state':'PINNED_UPSTREAM_FALSE_POSITIVE_PATHS_REPRODUCED',
        'scope':'Three synthetic fake-session cases against the unmodified pinned run_tests_with_runner. No real task, test patch or container.',
        'source_url':reference['url'],'source_commit':reference['commit'],'source_sha256':actual,'cases':results,
        'historical_dataset_error_rate_established':False,'inference_calls':0,'container_calls':0}
    with (OUT/'scale-verifier-source-audit-20261012.json').open('x',encoding='utf-8') as stream:
        json.dump(receipt,stream,indent=2);stream.write('\n')
    print(json.dumps({'cases':len(results),'upstream_accepted_invalid_fixtures':sum(r['upstream_accepted'] for r in results),
                      'historical_error_rate':'NOT_ESTABLISHED'}))


if __name__=='__main__':main()
