"""Prepare a private Kaggle dataset locally. This script never uploads anything."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

ROOT=Path(__file__).resolve().parents[2]


def package(destination):
    source=ROOT/'eval/heldout'
    manifest=json.loads((source/'manifest.json').read_text())
    assert manifest['status']=='validated'
    destination.mkdir(parents=True,exist_ok=False)
    files=[source/'tasks.jsonl',source/'manifest.json',source/'README.md',source/'workspace_sitecustomize.py']
    kept=[r for r in manifest['instances'] if r['status']=='kept']
    for row in kept:
        snapshot=source/'snapshots'/f"{row['instance_id']}.tgz"
        assert hashlib.sha256(snapshot.read_bytes()).hexdigest()==row['snapshot_sha256']
        files.append(snapshot)
    for prefix in sorted({r['instance_id'].split('_')[0] for r in kept}):
        for filename in ['requirements.lock','rebuild.sh','identity.json']:
            files.append(source/'env'/prefix/filename)
    with tarfile.open(destination/'heldout.tar','w') as tar:
        for path in files:
            tar.add(path,arcname='heldout/'+path.relative_to(source).as_posix(),recursive=False)
    for name in ['bench_main_gemma.py','bench_heldout.py']:
        shutil.copyfile(ROOT/'dev/kaggle-bench/dataset'/name,destination/name)
    metadata={'title':'Gemma held-out repository evaluation','id':'raydestar/gemma-heldout',
              'isPrivate':True,'licenses':[{'name':'other'}],
              'description':'Public SWE-bench dev tasks validated offline with the swegemma subprocess grader. Prepared locally; no model results.'}
    (destination/'dataset-metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    receipt={'task_count':len(kept),'source_manifest_sha256':hashlib.sha256((source/'manifest.json').read_bytes()).hexdigest(),
             'files':{p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
             'archive_sha256':hashlib.sha256((destination/'heldout.tar').read_bytes()).hexdigest(),
             'runtime_code_sha256':{name:hashlib.sha256((destination/name).read_bytes()).hexdigest()
                                    for name in ['bench_main_gemma.py','bench_heldout.py']},
             'uploaded':False,'privacy':'private (Kaggle create default; never use --public)'}
    (destination/'package-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(f'Prepared {len(kept)} tasks at {destination}. Packed, not posted.')


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,default=ROOT/'eval/heldout-colab-20261011/dataset')
    package(ap.parse_args().out)
