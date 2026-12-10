"""Read-only release audit: artifact membership, base Git history, and result bindings."""
import collections
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
from catalog import alias_exclusions

HERE=Path(__file__).resolve().parent


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    manifest=json.loads((HERE/'manifest.json').read_text())
    tasks=[json.loads(l) for l in (HERE/'tasks.jsonl').read_text().splitlines()]
    fields=set('instance_id repo base_commit patch test_patch problem_statement hints_text created_at'.split())
    assert 80<=len(tasks)<=120
    counts=collections.Counter(t['repo'] for t in tasks)
    assert len(counts)>=8 and max(counts.values())/len(tasks)<=.2
    assert len({t['instance_id'] for t in tasks})==len(tasks)
    assert all(set(t)==fields and t['hints_text']=='' for t in tasks)
    kept={m['instance_id']:m for m in manifest['instances'] if m['status']=='kept'}
    assert set(kept)=={t['instance_id'] for t in tasks}
    assert len(manifest['instances'])==manifest['source']['rows_considered']==21336
    inventory=json.loads((HERE/'source/contamination-inventory.json').read_text())
    assert hashlib.sha256((HERE/'source/contamination-inventory.json').read_bytes()).hexdigest()==manifest['source']['contamination_inventory_sha256']
    assert hashlib.sha256((HERE/'tasks.jsonl').read_bytes()).hexdigest()==manifest['tasks_sha256']
    for source in manifest['source_revisions']:
        root=HERE/source['path']
        for filename,key in [('provenance.json','provenance_sha256'),('metadata.json','metadata_sha256'),('tasks-all.jsonl','tasks_sha256')]:
            assert hashlib.sha256((root/filename).read_bytes()).hexdigest()==source[key]
    assert hashlib.sha256((HERE/'source/repository-alias-exclusions-20261012.json').read_bytes()).hexdigest()==manifest['repository_alias_exclusions_sha256']
    exclusions=json.loads((HERE/'training-exclusions.json').read_text())
    assert set(kept)<=set(exclusions['instance_ids'])
    routes=json.loads((HERE/'routing.json').read_text())
    assert set(kept)==set(routes)
    results=[]
    for t in tasks:
        iid=t['instance_id'];m=kept[iid]
        assert not m['prefilter_reasons']
        assert t['repo'].lower() not in set(inventory['repositories'])|alias_exclusions()
        assert iid not in inventory['instances'] and m['source_instance_id'] not in inventory['instances']
        assert [(v['arm'],v['repetition']) for v in m['validations']]==[('gold',1),('empty',1),('gold',2),('empty',2)]
        for validation in m['validations']:
            directory=HERE/validation['artifact']
            assert hashlib.sha256((directory/'result.json').read_bytes()).hexdigest()==validation['result_sha256']
            assert hashlib.sha256((directory/'junit.xml').read_bytes()).hexdigest()==validation['junit_sha256']
        path=HERE/'snapshots'/f'{iid}.tgz'
        assert digest(path)==m['snapshot_sha256']
        generated=[]
        if m.get('base_build_receipt'):
            build_path=HERE/m['base_build_receipt']
            assert hashlib.sha256(build_path.read_bytes()).hexdigest()==m['base_build_receipt_sha256']
            build=json.loads(build_path.read_text())
            assert build['base_commit']==t['base_commit'] and build['instance_id']==iid
            generated=build['generated_ignored_files']
        with tempfile.TemporaryDirectory(prefix='heldout-audit-',dir='/home/raydestar/gemma4-heldout-v2-20261011') as tmp:
            with tarfile.open(path) as archive:
                names=archive.getnames()
                assert '.' in names and './.git/HEAD' in names
                assert all(n=='.' or n.startswith('./') for n in names)
                assert not any('..' in Path(n).parts for n in names)
                for item in generated:
                    assert item['path'].endswith('/_version.py')
                    assert hashlib.sha256(archive.extractfile('./'+item['path']).read()).hexdigest()==item['sha256']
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
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output=HERE/f'release-audit-{stamp}.json'
    assert not output.exists(),'Preserve earlier release audits; choose a new filename for a new audit.'
    output.write_text(json.dumps({'status':'PASS','tasks':len(tasks),'repos':dict(counts),
                                  'manifest_sha256':hashlib.sha256((HERE/'manifest.json').read_bytes()).hexdigest(),
                                  'snapshots':results},indent=2)+'\n')
    print(json.dumps({'status':'PASS','tasks':len(tasks),'repos':dict(counts)}))


if __name__=='__main__':main()
