"""No-inference startup check for the frozen synthetic pair."""
import importlib.metadata as md
import py_compile
import sys
from common import OUT, ROOT, PRIOR, load, save, sha, members
sys.path.insert(0, str(ROOT / 'tools'))
from trace_edit_detector import observation


def main():
    plan = load(OUT / 'plan.json')
    assert sys.platform == 'linux'
    assert load(OUT / 'cpu-unit-results-v2.json')['ready']
    assert load(OUT / 'cpu-proof-v2.json')['ready']
    for arm in plan['schedule']:
        trace = load(OUT / 'cpu-v2' / arm / 'episode/trace.json')
        reads = [observation(step)['content'] for step in trace['steps']
                 if any(call['function_name'] == 'read_file' for call in step.get('tool_calls', []))]
        assert len(reads) == 2 and reads[0] == reads[1], 'Rejected setup changed source bytes'
    assert members(ROOT / plan['bundle']) == plan['bundle_members']
    assert members(ROOT / 'submissions/v2-locator-activation-20261022') == plan['parked_candidate_members']
    assert members(OUT / 'fixture') == plan['fixture_members']
    for name, digest in load(OUT / 'code-freeze.json').items():
        assert sha(ROOT / name) == digest, name
        if name.endswith('.py'):
            py_compile.compile(str(ROOT / name), doraise=True)
    prior = load(PRIOR / 'local-screen/4-werkzeug_2692-control/episode/result.json')['packages']
    current = {name: md.version(name) for name in prior}
    assert current == prior
    assert 0 < plan['allocation_seconds'] <= 14400 - plan['prior_gpu_seconds_today']
    save(OUT / 'startup-preflight.json', {'ready': True, 'packages': current, 'inference_calls': 0})
    print('Preflight passed. No speculative sparks required.')


if __name__ == '__main__':
    main()
