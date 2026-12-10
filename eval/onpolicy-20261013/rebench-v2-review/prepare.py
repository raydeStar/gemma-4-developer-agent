"""Freeze a disjoint public training cohort; metadata and dependency recipes only."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'dev/lora'))
import stage_onpolicy_controls as stage


def main():
    check = json.loads((HERE / 'canonical-repository-check.json').read_text())
    assert all(not row['reserved'] and row['canonical'].lower() == row['source'].lower() for row in check)
    stage.OUT = HERE
    stage.WORK = '/home/raydestar/gemma4-onpolicy-rebenchv2-20261013'
    stage.REPOS = [row['source'] for row in check]
    eligible = json.loads((HERE / 'eligible-metadata.json').read_text())
    stage.COUNTS = {repo: len(eligible[repo]) for repo in stage.REPOS}
    stage.DEPS = {
        'attrs': 'hypothesis==6.131.9\ncattrs==24.1.3\ncloudpickle==3.1.1\nzope-interface==7.2',
        'werkzeug': 'MarkupSafe==3.0.2\nrequests==2.32.3\npytest-timeout==2.3.1\npytest-xprocess==1.0.2',
        'markdown': 'PyYAML==6.0.2\npytidylib==0.3.2\ncoverage==7.8.0\nPygments==2.19.1',
        'mpmath': 'gmpy2==2.2.1\nnumpy==1.26.4\nhypothesis==6.131.9\nsympy==1.13.3',
        'click': 'colorama==0.4.6\npytest-xdist==3.6.1',
        'packaging': 'pretend==1.0.9\npyparsing==3.2.3',
        'jinja': 'MarkupSafe==3.0.2',
        'pluggy': 'pytest-xdist==3.6.1',
        'pystac': 'python-dateutil==2.9.0.post0\nrequests==2.32.3\njsonschema==4.23.0\nrequests-mock==1.12.1\npytest-recording==0.13.2\nJinja2==3.1.6',
        'narwhals': 'numpy==1.26.4\npandas==2.2.3\npolars==1.31.0\npyarrow==20.0.0\npytest-env==1.1.5\npytest-randomly==3.16.0\npytest-xdist==3.6.1\nhypothesis==6.131.9',
    }
    stage.main()
    # Fail closed at the first non-test/collection error, including pytest exit 1.
    path = HERE / 'validate.py'
    source = path.read_text()
    old = "                    m['reason']=f'{arm}_validation_failed'\n                    break"
    new = """                    m['reason']=f'{arm}_validation_failed'
                    tests = [c for c in r.get('commands', []) if ' -m pytest ' in c['command']]
                    if not tests or any(c.get('tests') is None or c.get('errors', 0) > 0 for c in tests):
                        m['reason'] = 'infrastructure_error'
                    break"""
    assert source.count(old) == 1
    path.write_text(source.replace(old, new))
    plan = json.loads((HERE / 'plan.json').read_text())
    plan['forward_preflight'] = {'validator_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                                 'change': 'Stop repository on missing test observations or any test errors, even exit 1.',
                                 'canonical_repositories_sha256': stage.sha(HERE / 'canonical-repository-check.json'),
                                 'source': 'nebius/SWE-rebench-V2 public training split; no teacher trajectories used'}
    (HERE / 'plan.json').write_text(json.dumps(plan, indent=2))


if __name__ == '__main__': main()
