"""Collect every scheduled response once; a missing answer is still evidence."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys

OUT=Path(__file__).parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    rows={};sources=[]
    for p in sorted(OUT.glob('remote-log*.txt')):
        text=p.read_text(encoding='utf-8-sig',errors='replace')
        sources.append({'path':p.name,'sha256':sha(p)})
        for line in text.splitlines():
            if 'DIAGNOSTIC_RESULT ' not in line:continue
            try:r=json.loads(line.split('DIAGNOSTIC_RESULT ',1)[1])
            except ValueError:continue
            key=(r['task'],r['arm'])
            if key in rows:assert rows[key]==r,'Conflicting receipts must not be silently merged.'
            rows[key]=r
    plan=json.loads((OUT/'plan.json').read_text())
    ordered=[rows[(s['task'],s['arm'])] for s in plan['schedule'] if (s['task'],s['arm']) in rows]
    result={'at_utc':datetime.now(timezone.utc).isoformat(),'plan_sha256':sha(OUT/'plan.json'),
            'rows':ordered,'scheduled':8,'recorded':len(ordered),'cost_usd':sum(r.get('cost_usd',0) for r in ordered),'sources':sources}
    print(json.dumps({'recorded':len(ordered),'cost_usd':result['cost_usd'],'rows':[{**{k:r[k] for k in ['task','arm','state']},'response_chars':len(r.get('response','')),'output_tokens':r.get('usage',{}).get('output_tokens')} for r in ordered]}))
    if '--final' in sys.argv:
        assert len(ordered)==8,'Keep the scheduled denominator; do not replace missing arms.'
        with (OUT/'generation-results.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)

if __name__=='__main__':main()
