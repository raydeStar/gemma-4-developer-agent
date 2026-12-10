"""One bounded synthetic request; authentication stays in memory, where it belongs."""
from pathlib import Path
from datetime import datetime, timezone
import json
import time
import requests
from kaggle.api.kaggle_api_extended import KaggleApi

out = Path(__file__).parent
dest = out / 'api-preflight.json'
assert not dest.exists(), 'No automatic retries.'
api = KaggleApi()
api.authenticate()
record = {'at_utc': datetime.now(timezone.utc).isoformat(), 'attempts': 1,
          'model': 'google/gemma-4-31b', 'max_tokens': 64, 'synthetic': True}
with api.build_kaggle_client() as client:
    svc = client.models.model_proxy_api_client
    record['quota_before'] = svc.get_model_proxy_quotas().to_dict()
    auth = svc.create_default_model_proxy_token()
    t = time.perf_counter()
    try:
        r = requests.post(auth.base_uri.rstrip('/') + '/openapi/chat/completions',
            headers={'Authorization': 'Bearer ' + auth.token},
            json={'model': record['model'], 'messages': [{'role': 'user', 'content': 'Reply with OK.'}],
                  'max_tokens': 64}, timeout=90)
        record['http_status'] = r.status_code
        record['response'] = r.json() if 'json' in r.headers.get('Content-Type', '') else r.text[:1000]
    except Exception as exc:
        record['error_type'] = type(exc).__name__
    record['seconds'] = time.perf_counter() - t
    record['quota_after'] = svc.get_model_proxy_quotas().to_dict()
with dest.open('x', encoding='utf-8') as f:
    json.dump(record, f, indent=2)
print(json.dumps(record))
