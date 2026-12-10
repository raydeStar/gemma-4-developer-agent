"""Record the single authorized pre-panel fallback after bounded API registration readiness."""
from datetime import datetime,timezone
import json
from pathlib import Path
out=Path(__file__).resolve().parent
latest=sorted(out.glob('smoke-status-*.json'))[-1]
status=json.loads(latest.read_text())
created=datetime.fromisoformat(status['task']['createTime'].replace('Z','+00:00'))
assert (datetime.now(timezone.utc)-created).total_seconds()>=1800
assert status['task']['creationState'].endswith('_RUNNING')
assert not (out/'smoke-run-started.json').exists()
assert all(r.get('modelVersionSlug')!='gemma-4-31b-it' for r in status['runs'].get('runs',[]))
record={'at_utc':datetime.now(timezone.utc).isoformat(),'decision':'API_READINESS_UNAVAILABLE','fallback_to_local':True,'repository_attempts':0,'api_inference_calls':0,'additional_api_usd':0,
'reason':'Registration did not finalize within a bounded 30-minute readiness check despite a completed no-op kernel artifact. Taking the authorized local fallback before the noon latest cutoff. No inference retry or registration relaunch.',
'status_receipt':latest.name,'registration_run':5342949,'registration_calls':0,'backend_switches':1,'switch_back_authorized':False}
with (out/'api-readiness-decision.json').open('x') as f:json.dump(record,f,indent=2)
print(json.dumps(record))
