"""Prepare only public issue, public source and our own archived patch. No grader bodies."""
import ast
import hashlib
import json
from pathlib import Path
import re
import tarfile

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
POOL = ROOT / 'eval/lora-rft-20261016/pool'
CASES = [('flask_4992','a',False),('mpmath_889','a',False),('packaging_734','b',False),
         ('polyfactory_636','a',False),('flask_5014','a',True),('packaging_165','a',True),
         ('pystac_1361','a',True),('wtforms_808','a',True)]

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(4*1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def digest(text): return hashlib.sha256(text.encode()).hexdigest()
def load(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,obj): Path(path).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')

def apply_exact(base,patch):
    """Apply unified hunks with exact line/context matching; the butler declines guesswork."""
    source=base.splitlines(keepends=True); lines=patch.splitlines(keepends=True)
    out=[]; cursor=0; i=0; hunks=0
    while i<len(lines):
        match=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',lines[i])
        if not match: i+=1; continue
        start=int(match[1])-1; assert start>=cursor
        out.extend(source[cursor:start]); cursor=start; old=new=0; i+=1; hunks+=1
        while i<len(lines) and not lines[i].startswith(('@@ ','diff --git ')):
            line=lines[i]; i+=1
            if line.startswith('\\'): continue
            if line[:1] in (' ','-'):
                assert source[cursor].rstrip('\r\n')==line[1:].rstrip('\r\n'), (cursor,line)
                cursor+=1; old+=1
            if line[:1] in (' ','+'): out.append(line[1:]); new+=1
        assert old==int(match[2] or 1) and new==int(match[4] or 1)
    assert hunks; out.extend(source[cursor:]); return ''.join(out)

def main():
    assert not (OUT/'freeze.json').exists()
    eligible=load(ROOT/'eval/execution-20261022/training-audit-eligibility.json')
    for s in eligible['sources']: assert sha(ROOT/s['path'])==s['sha256'],s['path']
    approved={x['task']:x['repo'] for x in eligible['eligible']}
    assert all(t in approved for t,_,_ in CASES)
    manifest=load(POOL/'pool-manifest.json'); rows={}
    for raw in (POOL/'tasks.jsonl').read_bytes().splitlines():
        if any(('"'+t+'"').encode() in raw for t,_,_ in CASES):
            row=json.loads(raw); t=row.get('instance_id',row.get('task_id'))
            if t in approved: rows[t]={'issue':row['problem_statement'],'row_sha256':hashlib.sha256(raw).hexdigest()}
    runs={}
    for arm in ['a','b']:
        path=ROOT/f'eval/lora-rft-20261020-v2gen/gen-{arm}/evidence/working/generation/summary.json'
        runs[arm]={r['task']:{'patch':r['patch'],'resolved':r['resolved']} for r in load(path)['runs'] if r['task'] in rows}
    index=[]
    for task,arm,expected in CASES:
        own=runs[arm][task]; assert own['resolved'] is expected
        patch=own['patch']; paths=re.findall(r'^\+\+\+ b/(.+)$',patch,re.M); assert len(paths)==1
        path=paths[0]; assert not any(x in path.lower() for x in ['test','reference'])
        snap=POOL/f'snapshots/{task}.tgz'; snap_sha=sha(snap)
        assert snap_sha==manifest['files'][f'snapshots/{task}.tgz']['sha256']
        with tarfile.open(snap) as archive:
            found=[n for n in archive.getnames() if n.removeprefix('./')==path]; assert len(found)==1
            base=archive.extractfile(found[0]).read().decode('utf-8')
        after=apply_exact(base,patch); ast.parse(after)
        packet_id='p'+digest(task)[:10]; folder=OUT/'packets'/packet_id; folder.mkdir(parents=True,exist_ok=True)
        (folder/'issue.txt').write_text(rows[task]['issue'],encoding='utf-8')
        (folder/'patch.diff').write_text(patch,encoding='utf-8')
        (folder/'before.py').write_text(base,encoding='utf-8')
        (folder/'after.py').write_text(after,encoding='utf-8')
        context=f'FILE: {path}\nPOST-PATCH SOURCE (full changed file):\n{after}\n\nPROPOSED DIFF AGAINST BASE:\n{patch}'
        (folder/'context.txt').write_text(context,encoding='utf-8')
        index.append({'packet':packet_id,'task':task,'repo':approved[task],'source_run':arm,
                      'historical_resolved':expected,'path':path,'issue_row_sha256':rows[task]['row_sha256'],
                      'snapshot_sha256':snap_sha,'patch_sha256':digest(patch),'base_sha256':digest(base),
                      'after_sha256':digest(after),'context_chars':len(context)})
    save(OUT/'packet-index.private.json',index)
    save(OUT/'eligibility-recheck.json',{'sources':eligible['sources'],'eligible_tasks':[x['task'] for x in index],
         'all_hashes_match':True,'fresh_tasks_consumed':0,'reference_or_test_patch_used':False})
    print(json.dumps([{k:r[k] for k in ['packet','task','historical_resolved','context_chars']} for r in index],indent=2))

if __name__=='__main__':main()
