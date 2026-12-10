"""Record passed CPU checks and the static pre-inference packaging adjustment."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil

out=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for name in ['smoke_benchmark.py','smoke-binding.json']:
    shutil.copyfile(out/name,out/('registration-v1-'+name))
record={'at_utc':datetime.now(timezone.utc).isoformat(),'unit_tests_passed':15,'unit_tests_total':15,
        'official_harness_mock_episodes_passed':2,'official_harness_mock_episodes_total':2,'model_inference_calls':0,
        'environment_preflight':json.loads((out/'environment-preflight.json').read_text())['ready'],
        'sources':{n:sha(out/n) for n in ['test_cpu.py','test_gates.py','cpu_integration.py','episode.py','strict_proxy.py','readout.py']},
        'adjustment':'Before model inference, move the remote virtualenv to /tmp so output export contains evidence only; remove upstream credentials from worker environment. No candidate content change.'}
with (out/'cpu-readiness.json').open('x') as f:json.dump(record,f,indent=2)
print('CPU receipt saved. Every useful precaution has earned its place.')
