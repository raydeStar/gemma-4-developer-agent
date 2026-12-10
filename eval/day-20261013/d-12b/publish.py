"""Publish the prepared private Colab code once; this is not a competition submission."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from kaggle.api.kaggle_api_extended import KaggleApi

HERE = Path(__file__).resolve().parent
plan = json.loads((HERE / 'plan.json').read_text())
preflight = json.loads((HERE / 'preflight.json').read_text())
assert preflight['state'] == 'OFFLINE_PREFLIGHT_PASSED'
assert preflight['plan_sha256'] == hashlib.sha256((HERE / 'plan.json').read_bytes()).hexdigest()
for name, expected in {**plan['members'], 'launch.py': plan['launch_sha256']}.items():
    assert hashlib.sha256((HERE / 'dataset' / name).read_bytes()).hexdigest() == expected, name
api = KaggleApi(); api.authenticate()
matches = [d for d in api.dataset_list(mine=True, search='gemma-day-20261013') if d.ref == 'raydestar/gemma-day-20261013']
assert len(matches) == 1 and matches[0].is_private is True
report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'ATTEMPT_STARTED',
          'dataset': matches[0].ref, 'previous_version': matches[0].current_version_number,
          'launch_sha256': plan['launch_sha256'], 'competition_submission': False}
with (HERE / 'publish-receipt.json').open('x') as stream: json.dump(report, stream, indent=2)
result = api.dataset_create_version(str(HERE / 'dataset'), 'D: bounded 12B full-agent comparison, frozen model-only derivative',
                                    quiet=True, convert_to_csv=False, delete_old_versions=False, dir_mode='skip')
report.update(state='API_RETURNED', result=str(result))
(HERE / 'publish-receipt.json').write_text(json.dumps(report, indent=2))
print('Private Colab code version returned; remote bytes still need checking.')
