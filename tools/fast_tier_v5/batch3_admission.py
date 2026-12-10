"""Pure pre-run admission. Passing checks is never automatic launch authorization."""
import shutil
from common import ROOT, HERE, read, sha

PREP = ROOT / 'eval/fast-tier/batch3-preparation-20261007'
def admit(authorize_sha256):
    plan = PREP / 'batch3-plan.json'
    assert authorize_sha256 and sha(plan) == authorize_sha256, 'EXACT_BATCH3_PLAN_AUTHORIZATION_REQUIRED'
    receipt = PREP / 'checks-completion.json'
    assert receipt.exists(), 'C_AND_D_NOT_RUN'
    checks = read(receipt)
    assert checks.get('C') == 'PASS', 'C_SMOKE_NOT_PASSED'
    assert checks.get('D_regression') == 'PASS', 'D_REGRESSION_NOT_PASSED'
    assert checks.get('cleanup', {}).get('cleanup_verified'), 'PREPARATION_CLEANUP_UNVERIFIED'
    assert checks.get('regression_cleanup', {}).get('cleanup_verified'), 'REGRESSION_CLEANUP_UNVERIFIED'
    assert shutil.disk_usage(ROOT).free >= 30 * 1024**3, 'DISK_TARGET_30_GiB_NOT_MET'
    snapshot = read(PREP / 'preparation-frozen-final.json')
    for item in snapshot['files']:
        assert sha(item['path']) == item['sha256'], 'FROZEN_FILE_CHANGE:' + item['path']
    return {'status': 'ADMITTED', 'plan_sha256': authorize_sha256, 'no_launch_performed_by_admission': True}
