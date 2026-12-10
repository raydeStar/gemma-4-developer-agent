"""Record the final dependency locks and local overlay identity after setup."""
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
WORK=Path('/home/raydestar/gemma4-heldout-v2-20261011')
UV='/home/raydestar/.local/bin/uv'


def main():
    for directory in (HERE/'env').iterdir():
        if not directory.is_dir():continue
        python=WORK/'envs'/directory.name/'bin/python'
        if not python.exists():continue
        freeze=subprocess.check_output([UV,'pip','freeze','--python',str(python)],text=True)
        (directory/'requirements.lock').write_text(freeze)
        script=directory/'rebuild.sh'
        text=script.read_text()
        copy='cp "$HERE/../../workspace_sitecustomize.py" "$TARGET/lib/python3.12/site-packages/sitecustomize.py"\n'
        if copy not in text:script.write_text(text+copy)
        # Pydicom's validated environment has no startup shim; preserve that identity.
        has_shim=(python.parent.parent/'lib/python3.12/site-packages/sitecustomize.py').exists()
        if not has_shim:script.write_text(script.read_text().replace(copy,''))
        metadata={'python':str(python),'sitecustomize':has_shim,
                  'requirements_sha256':hashlib.sha256(freeze.encode()).hexdigest(),
                  'inherited_base_requirements_sha256':hashlib.sha256((HERE/'env/base-requirements.lock').read_bytes()).hexdigest()}
        (directory/'identity.json').write_text(json.dumps(metadata,indent=2)+'\n')
    if (HERE/'routing.json').exists():
        routes=json.loads((HERE/'routing.json').read_text())
        identities={}
        for python in sorted({r['python'] for r in routes.values()}):
            identities[python]=json.loads(subprocess.check_output([python,str(HERE/'check_runtime.py'),'--print'],text=True))
        (HERE/'env/runtime-identities.json').write_text(json.dumps(identities,indent=2)+'\n')


if __name__=='__main__':main()
