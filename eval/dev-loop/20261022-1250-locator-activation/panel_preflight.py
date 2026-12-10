"""Actual-host preflight for synthetic-only inference; does not open repository tasks."""
import importlib.metadata as md
import json
from pathlib import Path
import py_compile
import sys
from prepare_activation import OUT, ROOT, members, save, sha


def main():
    assert sys.platform == 'linux'
    plan = json.loads((OUT / 'plan.json').read_text())
    for arm in ['old', 'new']:
        assert members(ROOT / plan[arm + '_bundle']) == plan[arm + '_members']
    for row in plan['fixtures']:
        assert members(OUT / row['name']) == row['files']
    assert json.loads((OUT / 'cpu-proof.json').read_text())['ready']
    for name, digest in json.loads((OUT / 'code-freeze.json').read_text()).items():
        assert sha(OUT / name) == digest, name
        if name.endswith('.py'):
            py_compile.compile(str(OUT / name), doraise=True)
    prior = json.loads((ROOT / 'eval/dev-loop/20261022-1102-body-relaunch/local-screen/1-click_2397-control/episode/result.json').read_text())['packages']
    current = {n: md.version(n) for n in prior}
    assert current == prior
    assert 0 < plan['test_allocation_seconds'] <= 14400 - plan['prior_gpu_seconds_today']
    name = sys.argv[1]
    assert Path(name).name == name
    save(OUT / name, {'ready': True, 'host': sys.platform, 'packages': current, 'inference_calls': 0, 'repository_attempts': 0})
    print('Synthetic preflight passed; no GPU was stirred.')


if __name__ == '__main__':
    main()
