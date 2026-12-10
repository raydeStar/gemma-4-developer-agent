"""One pass on the explicitly frozen untouched RDT and tqdm tasks."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from run_phase4 import HERE, one

files = [HERE / 'forward-environment-plan-r6-rdt.json', HERE / 'forward-environment-plan-r6-tqdm.json']
plans = {}
for path in files:
    plans.update(json.loads(path.read_text()))
report = {'started_utc': datetime.now(timezone.utc).isoformat(), 'state': 'RUNNING', 'model_calls': 0,
          'source_hashes': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                            [*files, HERE / 'validate.py', HERE / 'metadata_env.py']}, 'results': []}
receipt = HERE / 'dependency-forward-process.json'
with receipt.open('x') as out:
    json.dump(report, out, indent=2)
with ThreadPoolExecutor(max_workers=2) as pool:
    jobs = [pool.submit(one, (name, entry['tasks']), 'dependency-forward') for name, entry in plans.items()]
    for job in as_completed(jobs):
        report['results'].append(job.result())
        receipt.write_text(json.dumps(report, indent=2))
report.update(state='PROCESSES_FINISHED', finished_utc=datetime.now(timezone.utc).isoformat())
receipt.write_text(json.dumps(report, indent=2))
