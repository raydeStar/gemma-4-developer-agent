"""Read eligible public source and our own archived patches; leave protected artifacts closed."""
import hashlib,json,re,sys,tarfile
from pathlib import Path,PurePosixPath

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
POOL=ROOT/'eval/lora-rft-20261016/pool'
PRIOR=ROOT/'eval/dev-loop/20261023-0938-independent-review'
INVENTORY=ROOT/'research/r16-20261023/followup-pair-inventory-20261023.json'
PREFIXES={'docformatter':'src/docformatter/','werkzeug':'src/werkzeug/','markdown':'markdown/',
 'packaging':'packaging/','RDT':'rdt/','attrs':'src/attr/','cfn-lint':'src/cfnlint/','jinja':'src/jinja2/',
 'flask':'src/flask/','pystac':'pystac/'}

def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,v):Path(p).write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for c in iter(lambda:f.read(4*1024*1024),b''):h.update(c)
 return h.hexdigest()
def digest(s):return hashlib.sha256(s.encode()).hexdigest()

def apply_exact(base,patch):
 lines=patch.splitlines(keepends=True);src=base.splitlines(keepends=True);out=[];cur=0;i=0;hunks=0
 while i<len(lines):
  m=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',lines[i])
  if not m:i+=1;continue
  start=max(0,int(m[1])-1);assert start>=cur;out.extend(src[cur:start]);cur=start;i+=1;old=new=0;hunks+=1
  while i<len(lines) and not lines[i].startswith(('@@ ','diff --git ')):
   line=lines[i];i+=1
   if line.startswith('\\'):continue
   if line[:1] in [' ','-']:
    assert src[cur].rstrip('\r\n')==line[1:].rstrip('\r\n'),(cur,line)
    cur+=1;old+=1
   if line[:1] in [' ','+']:out.append(line[1:]);new+=1
  assert old==int(m[2] if m[2] is not None else 1) and new==int(m[4] if m[4] is not None else 1)
 assert hunks;out.extend(src[cur:]);return ''.join(out)

def main():
 inv=load(INVENTORY)
 for r in inv['eligibility_sources_rechecked']+inv['archive_sources']:assert sha(ROOT/r['path'])==r['sha256']
 requested=sys.argv[1:];candidates=[r for r in inv['candidate_intake_order'] if r['task'] in requested]
 assert len(candidates)==len(requested)
 manifest=load(POOL/'pool-manifest.json');issues={}
 for raw in (POOL/'tasks.jsonl').read_bytes().splitlines():
  if any(('"'+t+'"').encode() in raw for t in requested):
   row=json.loads(raw);task=row.get('instance_id',row.get('task_id'))
   if task in requested:issues[task]={'public_issue':row['problem_statement'],'row_sha256':hashlib.sha256(raw).hexdigest()}
 runs={a:{r['task']:r for r in load(ROOT/f'eval/lora-rft-20261020-v2gen/gen-{a}/evidence/working/generation/summary.json')['runs']} for a in ['a','b']}
 for c in candidates:
  task=c['task'];dest=OUT/'intake'/task;assert not dest.exists(),task;dest.mkdir(parents=True)
  snap=POOL/f'snapshots/{task}.tgz';assert sha(snap)==manifest['files'][f'snapshots/{task}.tgz']['sha256']
  prefix=PREFIXES[task.rsplit('_',1)[0]];members={}
  with tarfile.open(snap) as archive:
   for m in archive.getmembers():
    name=m.name.removeprefix('./');parts=PurePosixPath(name).parts
    if not m.isfile() or not name.startswith(prefix) or '..' in parts or PurePosixPath(name).is_absolute():continue
    if any(p in ['test','tests','__pycache__'] or p.startswith('test_') for p in parts):continue
    members[name]=archive.extractfile(m).read()
  assert members
  (dest/'issue.txt').write_text(issues[task]['public_issue'],encoding='utf-8')
  records=[]
  for arm in ['a','b']:
   run=runs[arm][task];patch=run['patch'];(dest/f'own-{arm}.diff').write_text(patch,encoding='utf-8')
   projected=[];omitted=[];tree=dest/arm;tree.mkdir()
   for name,body in members.items():
    path=tree/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(body)
   for segment in re.split(r'(?=^diff --git )',patch,flags=re.M):
    if not segment.startswith('diff --git '):continue
    header=re.match(r'diff --git a/(.+) b/(.+)\n',segment);assert header and header[1]==header[2]
    name=header[2]
    if not name.startswith(prefix):omitted.append(name);continue
    assert not any(x in PurePosixPath(name).parts for x in ['tests','test','..'])
    assert not segment.startswith('deleted file') and '+++ /dev/null' not in segment
    base=members.get(name,b'').decode('utf-8');after=apply_exact(base,segment)
    path=tree/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(after,encoding='utf-8');projected.append(segment)
   prod=''.join(projected);(dest/f'production-{arm}.diff').write_text(prod,encoding='utf-8')
   records.append({'run':arm,'historical_resolved':run['resolved'],'own_patch_sha256':digest(patch),'production_patch_sha256':digest(prod),'omitted_nonpackage_paths':omitted,'production_change':bool(projected)})
  save(dest/'provenance.json',{'task':task,'repo':c['repo'],'prefix':prefix,'source_snapshot_sha256':sha(snap),'issue_row_sha256':issues[task]['row_sha256'],'base_source_files':{n:hashlib.sha256(b).hexdigest() for n,b in members.items()},'versions':records,
   'projection_policy':'Keep exact production-package hunks, omit root diagnostic/reproduction scripts from reviewer inputs. Preserve complete own patch separately. No changes to production hunks.'})
  print(task,[(r['run'],r['production_change']) for r in records],flush=True)

if __name__=='__main__':main()
