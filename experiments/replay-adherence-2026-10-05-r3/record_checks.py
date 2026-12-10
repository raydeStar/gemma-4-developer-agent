"""Record the focused owner checks and unchanged promotion gate on invented data."""
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import time
import unittest

from common import HERE, ROOT, load, ref, save


def main():
    stream = io.StringIO()
    started = time.perf_counter()
    suite = unittest.defaultTestLoader.discover(str(HERE), pattern='test_contracts.py')
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    save(HERE / 'cpu-owner-receipt.json', {
        'kind': 'R3_FAKE_PROVIDER_OWNER_CONTRACTS', 'tests_run': result.testsRun,
        'passed': result.wasSuccessful(), 'elapsed_seconds': time.perf_counter() - started,
        'log': stream.getvalue(), 'real_model_requests': 0, 'real_sandbox_commands': 0,
        'sources': [ref(HERE / name) for name in ['common.py', 'launch.py', 'transport.py', 'test_contracts.py', 'record_checks.py']]})
    if not result.wasSuccessful():
        raise RuntimeError(stream.getvalue())
    sys.path.insert(0, str(ROOT / 'official/probes'))
    import promotion_gate
    spec = importlib.util.spec_from_file_location('promotion_synthetic', ROOT / 'official/probes/test_promotion_gate.py')
    fixtures = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixtures)
    with tempfile.TemporaryDirectory(prefix='r3-gate-', dir=HERE) as name:
        fixture = fixtures.Fixture(Path(name))
        fixture.evidence['runs'] = []
        fixture.write('evidence.json', fixture.evidence)
        gate = promotion_gate.evaluate(fixture.plan_path, fixture.root / 'evidence.json', fixture.archive, root=fixture.root)
    assert gate['decision'] == 'BLOCKED', gate
    save(HERE / 'promotion-gate-cpu-receipt.json', {
        'kind': 'UNCHANGED_SCHEMA_1_ZERO_RUN_GATE_CHECK', 'passed': True,
        'gate_result': gate, 'invented_fixture_only': True, 'real_model_requests': 0,
        'sources': [ref(ROOT / 'official/probes' / name) for name in ['promotion_gate.py', 'test_promotion_gate.py']]})
    print(stream.getvalue())
    print('Zero-run promotion verdict: BLOCKED. Readiness is no substitute for a recital.')


if __name__ == '__main__':
    main()
