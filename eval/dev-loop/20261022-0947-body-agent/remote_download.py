"""Download an existing run once and extract only into a fresh owned directory."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys
import zipfile
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.benchmarks.types.benchmark_tasks_api_service import ApiDownloadBenchmarkTaskRunOutputRequest

out=Path(__file__).resolve().parent
run=int(sys.argv[1]);dest=out/'remote-output'/str(run)
assert not dest.exists(),'Already downloaded; inspect the existing receipt'
api=KaggleApi();api.authenticate()
with api.build_kaggle_client() as c:
    request=ApiDownloadBenchmarkTaskRunOutputRequest();request.run_id=run
    response=c.benchmarks.benchmark_tasks_api_client.download_benchmark_task_run_output(request)
    archive=out/('remote-'+str(run)+'.zip')
    api.download_file(response,str(archive),c.http_client(),quiet=True)
dest.mkdir(parents=True,exist_ok=False)
with zipfile.ZipFile(archive) as z:
    for member in z.infolist():
        target=(dest/member.filename).resolve()
        assert target.is_relative_to(dest.resolve()),'Remote archive escapes destination'
    z.extractall(dest)
receipt={'at_utc':datetime.now(timezone.utc).isoformat(),'run_id':run,'zip_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
         'files':[str(p.relative_to(dest)) for p in dest.rglob('*') if p.is_file()]}
with (out/('remote-download-'+str(run)+'.json')).open('x') as f:json.dump(receipt,f,indent=2)
print(json.dumps({'run_id':run,'files':len(receipt['files']),'metadata':[p for p in receipt['files'] if p.endswith('.run.json') or p.endswith('smoke-results.json')]}))
