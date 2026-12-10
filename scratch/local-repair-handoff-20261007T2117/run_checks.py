"""One modest CPU worker; save new results once, never rerun old Tier0 checks."""
import datetime as dt
import hashlib
import io
import json
import unittest

from screen_contract import HERE, ROOT, check
import test_screen_contract


def main():
    destination = HERE / 'cpu-tests.json'
    if destination.exists():
        raise SystemExit('This dated check is already recorded; inspect its receipt instead of rerunning.')
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_screen_contract)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    (HERE / 'cpu-tests.txt').write_text(stream.getvalue(), encoding='utf-8')
    plan = json.loads((HERE / 'paired-screen.json').read_bytes())
    contract = check(plan)
    receipt = {'utc': dt.datetime.now(dt.timezone.utc).isoformat(),
               'status': 'PASS' if result.wasSuccessful() else 'FAIL',
               'new_tests_run': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
               'test_scope': 'Real frozen archive/configuration metadata plus synthetic scheduled outcomes; no repair attempt.',
               'contract': contract,
               'existing_26_tests': 'Preserved; not rerun',
               'full_V25_ADK_compilation': 'NOT_RUN; current CPU environment lacks required runtime dependencies',
               'model_requests': 0, 'GPU_minutes_used': 0, 'graders': 0, 'uploads': 0,
               'protected_content_read': False,
               'files': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                         (HERE / n for n in ('paired-screen.json', 'screen_contract.py', 'test_screen_contract.py', 'freeze.py'))}}
    with destination.open('x', encoding='utf-8', newline='\n') as output:
        json.dump(receipt, output, indent=2)
        output.write('\n')
    print(json.dumps(receipt, indent=2))
    if not result.wasSuccessful():
        raise SystemExit(1)
    print('CPU checks passed. No fans were summoned, and no repair win was invented.')


if __name__ == '__main__':
    main()
