"""Build per-base distribution metadata offline; never install a repository wheel's code."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

HERE=Path(__file__).resolve().parent
WORK=Path('/home/raydestar/gemma4-onpolicy-rebenchv2-20261013')
BASE=Path('/home/raydestar/gemma4-recon/.venv-harness-0213live-20261011')
UV='/home/raydestar/.local/bin/uv'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def prepare(iid):
    name=iid.rsplit('_',1)[0];parent=WORK/'envs'/name;target=WORK/'envs'/iid
    revisions = [HERE / 'forward-environment-plan.json', *sorted(HERE.glob('forward-environment-plan-r*.json'))]
    for revision_path in revisions:
        if revision_path.exists():
            revision = json.loads(revision_path.read_text()).get(name)
            if revision and iid in revision['tasks']:
                parent = WORK / 'envs' / revision['environment']
    if not (parent/'ready.json').exists():raise RuntimeError(f'Repository environment not ready: {parent}')
    if (target/'metadata-ready.json').exists():return target/'bin/python'
    if target.exists():raise RuntimeError(f'Incomplete metadata environment preserved: {target}')
    subprocess.run([UV,'venv','--python',str(BASE/'bin/python'),str(target)],check=True,capture_output=True)
    site=target/'lib/python3.12/site-packages'
    (site/'_heldout_harness.pth').write_text(str(parent/'lib/python3.12/site-packages')+'\n'+str(BASE/'lib/python3.12/site-packages')+'\n')
    (site/'sitecustomize.py').write_bytes((HERE/'workspace_sitecustomize.py').read_bytes())
    with tempfile.TemporaryDirectory(prefix='metadata-',dir=WORK) as tmp:
        tmp=Path(tmp);source=tmp/'source';source.mkdir();wheels=tmp/'wheels';wheels.mkdir()
        subprocess.run(['tar','-xzf',str(HERE/'snapshots'/f'{iid}.tgz'),'-C',str(source)],check=True)
        with (target/'metadata-build.log').open('x') as log:
            subprocess.run(['unshare','-Urn','env','PIP_NO_INDEX=1',str(target/'bin/python'),'-m','build',
                            '--wheel','--no-isolation','--outdir',str(wheels)],cwd=source,
                           stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
        built=list(wheels.glob('*.whl'));assert len(built)==1
        copied=[]
        with zipfile.ZipFile(built[0]) as archive:
            for entry in archive.namelist():
                parts=Path(entry).parts
                if not parts or not parts[0].endswith('.dist-info') or entry.endswith('/'):continue
                assert '..' not in parts and not Path(entry).is_absolute()
                dest=site/entry;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(archive.read(entry));copied.append(entry)
        assert copied
        receipt={'instance_id':iid,'parent':str(parent),'source':'Offline wheel metadata built from the unmodified base snapshot; only .dist-info copied.',
                 'snapshot_sha256':digest(HERE/'snapshots'/f'{iid}.tgz'),
                 'built_wheel_sha256':hashlib.sha256(built[0].read_bytes()).hexdigest(),'copied_metadata_files':copied}
    (target/'metadata-ready.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return target/'bin/python'
