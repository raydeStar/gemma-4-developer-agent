"""Read-only release audit: artifact membership, base Git history, and result bindings."""
import collections
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile

HERE=Path(__file__).resolve().parent


def main():
    manifest=json.loads((HERE/'manifest.json').read_text())
    tasks=[json.loads(l) for l in (HERE/'tasks.jsonl').read_text().splitlines()]
    fields=set('instance_id repo base_commit patch test_patch problem_statement hints_text created_at'.split())
    assert 40<=len(tasks)<=60
    counts=collections.Counter(t['repo'] for t in tasks)
    assert len(counts)>=4 and max(counts.values())/len(tasks)<=.4
    assert len({t['instance_id'] for t in tasks})==len(tasks)
    assert all(set(t)==fields and t['hints_text']=='' for t in tasks)
    kept={m['instance_id']:m for m in manifest['instances'] if m['status']=='kept'}
    assert set(kept)=={t['instance_id'] for t in tasks}
    assert len(manifest['instances'])==225
    exclusions=json.loads((HERE/'training-exclusions.json').read_text())
    assert set(kept)<=set(exclusions['instance_ids'])
    routes=json.loads((HERE/'routing.json').read_text())
    assert set(kept)==set(routes)
    results=[]
    for t in tasks:
        iid=t['instance_id'];m=kept[iid]
        assert not m['prior_exposure_sources'] and not m['prefilter_reasons']
        path=HERE/'snapshots'/f'{iid}.tgz'
        assert hashlib.sha256(path.read_bytes()).hexdigest()==m['snapshot_sha256']
        with tempfile.TemporaryDirectory(prefix='heldout-audit-',dir='/home/raydestar/gemma4-heldout-v2-20261011') as tmp:
            with tarfile.open(path) as archive:
                names=archive.getnames()
                assert '.' in names and './.git/HEAD' in names
                assert all(n=='.' or n.startswith('./') for n in names)
                assert not any('..' in Path(n).parts for n in names)
                archive.extractall(tmp,members=[a for a in archive.getmembers() if a.name=='./.git' or a.name.startswith('./.git/')],filter='data')
            def git(*args):return subprocess.check_output(['git','-C',tmp,*args],text=True).strip()
            assert git('rev-parse','HEAD')==t['base_commit']
            assert git('rev-parse','--is-shallow-repository')=='false'
            assert not git('remote')
            refs=git('show-ref').splitlines()
            assert all(line.startswith(t['base_commit']+' ') for line in refs)
            assert not (Path(tmp)/'.git/objects/info/alternates').exists()
            results.append({'instance_id':iid,'base_commit':t['base_commit'],
                            'reachable_commits':int(git('rev-list','--count','HEAD')),'snapshot_sha256':m['snapshot_sha256']})
    output=HERE/'release-audit-2026-10-11.json'
    assert not output.exists(),'Preserve earlier release audits; choose a new filename for a new audit.'
    output.write_text(json.dumps({'status':'PASS','tasks':len(tasks),'repos':dict(counts),
                                  'manifest_sha256':hashlib.sha256((HERE/'manifest.json').read_bytes()).hexdigest(),
                                  'snapshots':results},indent=2)+'\n')
    print(json.dumps({'status':'PASS','tasks':len(tasks),'repos':dict(counts)}))


if __name__=='__main__':main()
