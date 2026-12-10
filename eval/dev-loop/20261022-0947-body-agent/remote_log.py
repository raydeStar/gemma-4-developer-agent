"""Bounded read-only remote log capture. Never dispatches an inference run."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.benchmarks.types.benchmark_tasks_api_service import ApiGetBenchmarkTaskRunLogsRequest

out=Path(__file__).resolve().parent
api=KaggleApi();api.authenticate()
dest=out/('remote-log-'+sys.argv[1]+'-'+datetime.now(timezone.utc).strftime('%H%M%S')+'.txt')
with api.build_kaggle_client() as c:
    http=c.http_client();http._init_session()
    send=http._session.send
    def bounded(request,**kwargs):
        kwargs['timeout']=(10,15);return send(request,**kwargs)
    http._session.send=bounded
    req=ApiGetBenchmarkTaskRunLogsRequest();req.run_id=int(sys.argv[1])
    start=time.monotonic()
    try:
        with c.benchmarks.benchmark_tasks_api_client.get_benchmark_task_run_logs(req) as response, dest.open('x',encoding='utf-8') as f:
            for line in response.iter_lines():
                if line:
                    s=line.decode(errors='replace');f.write(s+'\n');f.flush()
                    if len(s)<2000:print(s,flush=True)
                if time.monotonic()-start>25:break
    except Exception as exc:print('Read-only log stream ended:',type(exc).__name__)
print('Saved log:',dest.name)
