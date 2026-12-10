"""Create and run the private smoke once; status reads cannot re-dispatch it."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.benchmarks.types.benchmark_tasks_api_service import (
    ApiCreateBenchmarkTaskRequest,ApiGetBenchmarkTaskRequest,ApiBenchmarkTaskSlug,
    ApiListBenchmarkTaskRunsRequest,ApiBatchScheduleBenchmarkTaskRunsRequest)

OUT=Path(__file__).resolve().parent
NAME='gemma-body-agent-smoke-20261022'

def save(name,obj):
    with (OUT/name).open('x',encoding='utf-8') as f:json.dump(obj,f,indent=2,default=str)

def main(action):
    api=KaggleApi();api.authenticate()
    slug=ApiBenchmarkTaskSlug();slug.owner_slug='raydestar';slug.task_slug=NAME
    with api.build_kaggle_client() as c:
        client=c.benchmarks.benchmark_tasks_api_client
        if action=='create':
            assert json.loads((OUT/'cpu-integration-v3-results.json').read_text())['ready']
            bind=json.loads((OUT/'smoke-binding.json').read_text())
            source=(OUT/'smoke_benchmark.py').read_text(encoding='utf-8')
            assert hashlib.sha256(source.encode()).hexdigest()==bind['source_sha256']
            save('smoke-create-started.json',{'at_utc':datetime.now(timezone.utc).isoformat(),'source_sha256':bind['source_sha256'],'creation_model_calls':0})
            req=ApiCreateBenchmarkTaskRequest();req.slug=NAME;req.text=api._convert_py_to_notebook(source)
            result=client.create_benchmark_task(req).to_dict()
            save('smoke-create-result.json',result);print(json.dumps(result));return
        request=ApiGetBenchmarkTaskRequest();request.slug=slug
        task=client.get_benchmark_task(request).to_dict()
        runsreq=ApiListBenchmarkTaskRunsRequest();runsreq.task_slug=slug
        runs=client.list_benchmark_task_runs(runsreq).to_dict()
        quota=c.models.model_proxy_api_client.get_model_proxy_quotas().to_dict()
        result={'at_utc':datetime.now(timezone.utc).isoformat(),'task':task,'runs':runs,'quota':quota}
        save('smoke-status-'+datetime.now(timezone.utc).strftime('%H%M%S')+'.json',result)
        print(json.dumps(result,indent=2))
        if action=='run':
            assert 'COMPLETE' in task.get('creationState',''), 'Task registration did not complete'
            assert not task.get('isPublic') and not task.get('isBackingNotebookPublished')
            existing=runs.get('runs',[])
            assert not any(r.get('modelVersionSlug')=='gemma-4-31b-it' for r in existing),'Gemma run already exists'
            assert datetime.now(timezone.utc)<datetime(2026,10,22,18,0,tzinfo=timezone.utc)
            req=ApiBatchScheduleBenchmarkTaskRunsRequest();req.task_slugs=[slug];req.model_version_slugs=['gemma-4-31b-it']
            save('smoke-run-started.json',{'at_utc':datetime.now(timezone.utc).isoformat(),'model':'gemma-4-31b-it','attempts':1})
            response=client.batch_schedule_benchmark_task_runs(req).to_dict()
            save('smoke-run-result.json',response);print(json.dumps(response,indent=2))

if __name__=='__main__':main(sys.argv[1])
