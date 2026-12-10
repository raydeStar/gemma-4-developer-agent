"""Check actual imports and installed wheel bytes before changing the default."""
import hashlib
import importlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import sys
import zipfile

os.environ.update(CUDA_VISIBLE_DEVICES='', OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true')
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/'dev/loop'))
from runtime_identity import capture

expected = {'swegemma':'0.2.11','adk-submission':'0.2.13','google-adk':'1.36.1','litellm':'1.82.4'}
freeze_path = ROOT/'eval/colab-bench/colab2-lookup2-panel/pip_freeze.txt'
freeze = freeze_path.read_text()
for package, version in expected.items():
    assert md.version(package) == version, package
    assert (package+'=='+version in freeze or package.replace('-','_')+'-'+version+'-' in freeze), package
for module in ['swegemma.evaluate','adk_submission','google.adk','litellm']:
    importlib.import_module(module)
assert sys.version_info[:2] == (3,12)
receipt = json.loads((HERE/'wheelhouse-sha256.json').read_text())
installed = []
for filename, sha in receipt['sha256'].items():
    wheel = HERE/'wheelhouse'/filename
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == sha
    package = filename.split('-')[0].replace('_','-')
    dist = md.distribution(package)
    direct = json.loads(dist.read_text('direct_url.json'))
    recorded = direct.get('archive_info',{}).get('hashes',{}).get('sha256')
    if recorded:
        assert recorded == sha
    from urllib.parse import unquote, urlparse
    assert Path(unquote(urlparse(direct['url']).path)).resolve() == wheel.resolve()
    count = 0
    with zipfile.ZipFile(wheel) as archive:
        for name in archive.namelist():
            if name.endswith(('.py','.so')) and '.data/' not in name:
                assert hashlib.sha256(archive.read(name)).digest() == hashlib.sha256(Path(dist.locate_file(name)).read_bytes()).digest(), name
                count += 1
    installed.append({'package':package,'filename':filename,'sha256':sha,'url':direct['url'],'verified_code_files':count})
install_receipt = Path(sys.prefix)/'harness-wheel-receipt.json'
with install_receipt.open('x') as f:
    json.dump({'installed_wheels':installed,'verification':'All installed Python and binary extension members match downloaded wheel bytes'},f,indent=2)
identity = capture()
(HERE/'runtime-identity.json').write_text(json.dumps(identity,indent=2)+'\n')
(HERE/'import-wheel-verification.json').write_text(json.dumps({'status':'PASS','packages':expected,
    'colab_freeze_sha256':hashlib.sha256(freeze_path.read_bytes()).hexdigest(),'installed_wheels':installed,
    'model_calls':0,'gpu_used':False},indent=2)+'\n')
print(json.dumps({'imports':'PASS','versions':expected,'installed_wheels_verified':len(installed)}))
