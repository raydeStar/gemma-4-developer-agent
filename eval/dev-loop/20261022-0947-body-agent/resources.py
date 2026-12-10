"""Read account balances and active jobs; never launch or cancel anything."""
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import subprocess
from kaggle.api.kaggle_api_extended import KaggleApi

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
api = KaggleApi(); api.authenticate()
record = {'at_utc': datetime.now(timezone.utc).isoformat()}
with api.build_kaggle_client() as c:
    record['kaggle_api'] = c.models.model_proxy_api_client.get_model_proxy_quotas().to_dict()
    record['kaggle_accelerators'] = c.kernels.kernels_api_client.get_accelerator_quota_statistics().to_dict()
record['local_gpu'] = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total,memory.used,utilization.gpu', '--format=csv,noheader'], capture_output=True, text=True).stdout.strip()
spec = importlib.util.spec_from_file_location('vertex_readonly', ROOT/'eval/vertex/submit_job.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
try:
    rows, summary = m.ledger(m.list_jobs())
    record['vertex'] = {'jobs': rows, 'summary': summary, 'conservative_room_usd': round(175-summary['committed_worst_usd'], 2)}
except (Exception, SystemExit) as exc:
    record['vertex'] = {'refresh_error': str(exc)[:300]}
record['colab'] = {'last_observation': json.loads((ROOT/'eval/dev-loop/20261022-0901-context-pair/colab-observation.json').read_text()), 'refresh': 'Browser inventory has no existing Colab tab; refresh required before any allocation.'}
record['billing'] = {'last_observation': json.loads((ROOT/'eval/execution-20261022/billing-observation.json').read_text()), 'refresh': 'No Vertex allocation authorized; billing UI refresh pending if accessible.'}
path = OUT / ('resources-' + datetime.now(timezone.utc).strftime('%H%M%S') + '.json')
with path.open('x', encoding='utf-8') as f: json.dump(record, f, indent=2, default=str)
print(json.dumps({'path': str(path), 'kaggle_api': record['kaggle_api'], 'gpu': record['local_gpu'], 'vertex': record['vertex'].get('summary', record['vertex'])}, indent=2))
