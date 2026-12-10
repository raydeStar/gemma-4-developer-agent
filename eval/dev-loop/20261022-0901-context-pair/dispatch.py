"""One private task creation, with mutation retries disabled."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.benchmarks.types.benchmark_tasks_api_service import ApiCreateBenchmarkTaskRequest

out=Path(__file__).parent
binding=json.loads((out/'remote-binding.json').read_text())
assert hashlib.sha256((out/'benchmark.py').read_bytes()).hexdigest()==binding['benchmark_sha256']
with (out/'dispatch-started.json').open('x') as f:
    json.dump({'at_utc':datetime.now(timezone.utc).isoformat(),'operation':'create_private_benchmark_once','source_sha256':binding['benchmark_sha256']},f,indent=2)
api=KaggleApi(); api.authenticate()
req=ApiCreateBenchmarkTaskRequest()
req.slug='gemma-context-pair-20261022-0901'
req.text=api._convert_py_to_notebook((out/'benchmark.py').read_text(encoding='utf-8'))
with api.build_kaggle_client() as c:
    result=c.benchmarks.benchmark_tasks_api_client.create_benchmark_task(req).to_dict()
with (out/'dispatch-result.json').open('x') as f:json.dump(result,f,indent=2)
print(json.dumps(result))
