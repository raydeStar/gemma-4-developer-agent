"""Pure pre-run admission. Passing checks is never automatic launch authorization."""
import shutil
from common import ROOT, HERE, read, sha

PREP = ROOT / 'eval/fast-tier/v6-preparation'
def admit(authorize_sha256):
    plan = PREP / 'v6-plan.json'
    assert authorize_sha256 and plan.exists() and sha(plan) == authorize_sha256, 'EXACT_V6_PLAN_AUTHORIZATION_REQUIRED'
    receipt = PREP / 'checks-completion.json'
    assert receipt.exists(), 'C_AND_D_NOT_RUN'
    checks = read(receipt)
    assert checks.get('C') == 'PASS', 'C_SMOKE_NOT_PASSED'
    assert checks.get('D_regression') == 'PASS', 'D_REGRESSION_NOT_PASSED'
    assert checks.get('cleanup', {}).get('cleanup_verified'), 'PREPARATION_CLEANUP_UNVERIFIED'
    assert checks.get('regression_cleanup', {}).get('cleanup_verified'), 'REGRESSION_CLEANUP_UNVERIFIED'
    assert shutil.disk_usage(ROOT).free >= 30 * 1024**3, 'DISK_TARGET_30_GiB_NOT_MET'
    snapshot = read(PREP / 'preparation-frozen-final.json')
    required = {str(path.resolve()) for path in [HERE / 'worker.py', HERE / 'bundle_config.py',
                HERE / 'runner.py', HERE / 'config.json', HERE / 'B00/eval_config.yaml',
                HERE / 'PROBE-tier0/eval_config.yaml']}
    assert required <= {str(__import__('pathlib').Path(item['path']).resolve()) for item in snapshot['files']}, 'V6_SNAPSHOT_REQUIRED'
    for item in snapshot['files']:
        assert sha(item['path']) == item['sha256'], 'FROZEN_FILE_CHANGE:' + item['path']
    return {'status': 'ADMITTED', 'plan_sha256': authorize_sha256, 'no_launch_performed_by_admission': True}
