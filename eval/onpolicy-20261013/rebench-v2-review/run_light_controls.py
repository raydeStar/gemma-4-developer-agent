"""One CPU-only pass over the newly frozen lightweight repository cohort."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from run_controls import run_repo

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'source/expansion-light-20261013'


def main(receipt_name='light-process.json'):
    rows = json.loads((SOURCE / 'metadata.json').read_text())
    assert all(not (HERE / 'validation' / r['instance_id']).exists()
               and not (HERE / 'snapshots' / (r['instance_id'] + '.tgz')).exists() for r in rows)
    profiles = json.loads((SOURCE / 'environment-profiles.json').read_text())
    report = {'started_utc': datetime.now(timezone.utc).isoformat(), 'state': 'RUNNING',
              'max_parallel_repositories': 2, 'model_calls': 0,
              'source_hashes': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                                [SOURCE / 'plan.json', HERE / 'validate.py', HERE / 'metadata_env.py']},
              'environment_revisions': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                        for p in HERE.glob('forward-environment-plan*.json')},
              'results': []}
    receipt = HERE / receipt_name
    with receipt.open('x') as stream:
        json.dump(report, stream, indent=2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run_repo, (name, profile['target_kept'])) for name, profile in profiles.items()]
        for future in as_completed(futures):
            report['results'].append(future.result())
            receipt.write_text(json.dumps(report, indent=2))
    report.update(state='PROCESSES_FINISHED', finished_utc=datetime.now(timezone.utc).isoformat())
    receipt.write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
