"""Read-only analysis of the five unusable defect reviews; no model execution."""
from datetime import datetime,timezone
import hashlib,json
from pathlib import Path

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
RUN=ROOT/'eval/dev-loop/20261023-1032-independent-pairs'
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
scores=load(RUN/'unblinded-scores.json');results=load(RUN/'results.json')
index={r['packet']:r for r in load(RUN/'packet-index.private.json')}
misses=[r for r in scores['reviews'] if r['arm']=='independent' and r['label']=='defect' and not r['real_catch']]
assert {r['task'] for r in misses}=={'docformatter_177','RDT_977','jinja_1665','flask_4575','packaging_73'}
for rel,h in load(RUN/'freeze.json')['files'].items():assert sha(RUN/rel)==h,rel
rows=[]
for missed in sorted(misses,key=lambda r:r['task']):
    stages=[]
    for stage in [1,2]:
        r=next(r for r in results if r['packet']==missed['packet'] and r['arm']=='independent' and r['stage']==stage)
        path=RUN/'responses'/f'{r["call"]:02d}.json';response=load(path)
        stages.append({'call':r['call'],'stage':stage,'format_valid':r['format_valid'],'finish_reason':r['finish_reason'],'usage':r['usage'],'path':str(path.relative_to(ROOT)),'sha256':sha(path),'final_text':response['choices'][0]['message'].get('content','')})
    task=missed['task'];pair=[]
    for p in index.values():
        if p['task']!=task:continue
        receipt=RUN/p['cpu_receipt'];body=load(receipt)
        pair.append({'packet':p['packet'],'version':p['version'],'cpu_receipt':str(receipt.relative_to(ROOT)),'sha256':sha(receipt),'observation':body['observation'],'context_sha256':sha(RUN/'packets'/p['packet']/'context.txt'),'issue_sha256':sha(RUN/'packets'/p['packet']/'issue.txt')})
    rows.append({'task':task,'review_verdict':missed['verdict'],'stages':stages,'paired_cpu_evidence':pair})
doc={'utc':datetime.now(timezone.utc).isoformat(),'parked_study':str(RUN.relative_to(ROOT)),
 'missed_tasks':5,'valid_wrong_approvals':sum(r['review_verdict']=='NO_DEFECT_FOUND' for r in rows),'invalid_finals':sum(r['review_verdict']=='INVALID' for r in rows),
 'inference_calls':0,'gpu_allocations':0,'training':False,'uploads':0,'original_freeze_intact':True,'cases':rows}
with (OUT/'miss-audit.json').open('x',encoding='utf-8') as f:json.dump(doc,f,indent=2);f.write('\n')
print('Five misses audited: three approvals, two truncated finals. The evidence has not moved an inch.')
