"""Bind source distribution metadata to each SQLFluff base without installing a release."""
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
WORK = Path('/home/raydestar/gemma4-heldout-20261011')
BASE = Path('/home/raydestar/gemma4-recon/.venv-harness-0213')


def prepare(iid):
    name = iid.split('_')[0]
    parent = WORK/'envs'/name
    if name != 'sqlfluff':
        return parent/'bin/python'
    target = WORK/'envs'/iid
    if (target/'metadata-ready.json').exists():
        return target/'bin/python'
    if target.exists():
        raise RuntimeError(f'Incomplete environment {target}; inspect before rebuilding')
    subprocess.run(['/home/raydestar/.local/bin/uv','venv','--python',str(BASE/'bin/python'),str(target)],check=True)
    site=target/'lib/python3.12/site-packages'
    (site/'_heldout_harness.pth').write_text(str(parent/'lib/python3.12/site-packages')+'\n'+str(BASE/'lib/python3.12/site-packages')+'\n')
    (site/'sitecustomize.py').write_text((HERE/'workspace_sitecustomize.py').read_text())
    with tempfile.TemporaryDirectory(prefix='metadata-',dir=WORK) as tmp:
        subprocess.run(['tar','-xzf',str(HERE/'snapshots'/f'{iid}.tgz'),'-C',tmp],check=True)
        with (target/'metadata-build.log').open('w') as log:
            subprocess.run(['unshare','-Urn',str(target/'bin/python'),'setup.py','egg_info','--egg-base',str(site)],
                           cwd=tmp,stdout=log,stderr=subprocess.STDOUT,check=True)
    (target/'metadata-ready.json').write_text(json.dumps({'instance_id':iid,'source':'unmodified base_commit setup.py egg_info','parent':str(parent)}))
    return target/'bin/python'
