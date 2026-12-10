"""CPU admission only; check frozen evidence and dispatcher without inference."""
import importlib.metadata as md
import py_compile
import time
from common import OUT, ROOT, load, save, sha
from run_pair import bindings, can_continue
from host_resource import validate_snapshot


def main():
    plan = bindings()
    for name in plan['prototype_files']:
        if name.endswith('.py'):
            py_compile.compile(str(OUT / name), doraise=True)
    prior = ROOT / 'eval/dev-loop/20261022-1955-source-refresh-skill'
    for name, digest in load(prior / 'evidence-hashes.json')['files'].items():
        assert sha(prior / name) == digest, name
    for name, digest in plan['runtime_files'].items():
        assert sha(name) == digest, name
    expected = load(prior / 'cpu-fixture-proof.json')['rows'][0]['packages']
    assert {name: md.version(name) for name in expected} == expected
    assert load(OUT / 'cpu-fixture-proof.json')['ready']
    assert plan['prior_gpu_seconds_today'] + plan['allocation_seconds'] <= 14400
    ok = {'attempts': 1, 'status': 200, 'response': {'usage': {'completion_tokens': 1}}}
    cap = {'attempts': 0, 'status': 502, 'error': 'Physical request cap reached'}
    checks = [can_continue({'state': 'PASS'}, [ok]), can_continue({'state': 'FAIL'}, [ok]),
              can_continue({'state': 'AGENT_INFRASTRUCTURE_ERROR'}, [ok] * 12 + [cap]),
              not can_continue({'state': 'PASS'}, [dict(ok, response={})]),
              not can_continue({'state': 'PASS'}, [ok] * 13),
              not can_continue({'state': 'PASS'}, []),
              not can_continue({'state': 'FAIL'}, [ok, dict(cap, error='unknown')])]
    assert all(checks)
    now = time.time()
    for age, active, expected_ok in [(0, False, True), (20, False, False), (0, True, False), (0, None, False)]:
        try:
            validate_snapshot({'at': now - age, 'status': 'ok', 'unreal_active': active}, now)
            accepted = True
        except AssertionError:
            accepted = False
        assert accepted == expected_ok
    receipt = {'ready': True, 'model_calls': 0, 'dispatch_checks': len(checks), 'host_checks': 4,
               'packages': expected, 'candidate_unchanged': True, 'cpu_actual_compaction_ready': True}
    target = OUT / 'startup-preflight.json'
    if target.exists():
        assert load(target) == receipt
    else:
        save(target, receipt)
    print('CPU admission passed. Both arms retain their original hats.', flush=True)


if __name__ == '__main__':
    main()
