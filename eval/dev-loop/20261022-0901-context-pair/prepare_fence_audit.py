"""A secondary CPU payload audit, kept separate from the frozen format verdicts."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

OUT=Path(__file__).parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

audit=OUT/'fence-audit'
audit.mkdir(exist_ok=False)
with (audit/'audit-plan.json').open('x') as f:
    json.dump({'at_utc':datetime.now(timezone.utc).isoformat(),
               'purpose':'Audit whether any returned fenced JSON contains an applicable repair. This does not amend the primary protocol or its failed gate.',
               'selection':'Every one of the eight scheduled outputs, no selection by verifier result.',
               'transformation':'Remove exactly one enclosing ```json newline ... newline ``` pair; do not alter JSON or edit contents. Empty strings remain invalid. No other repairs.',
               'attempts_per_payload':1,'model_calls':0,'gpu':False,
               'promotion_use':'None; post-generation diagnostic only.'},f,indent=2)
source=OUT/'grade.py'
code=source.read_text().replace('OUT=Path(__file__).resolve().parent\nROOT=OUT.parents[2]',"OUT=Path(__file__).resolve().parent/'fence-audit'\nROOT=OUT.parents[3]")
compile(code,'grade_fence_audit.py','exec')
(OUT/'grade_fence_audit.py').write_text(code,encoding='utf-8',newline='')
(audit/'plan.json').write_bytes((OUT/'plan.json').read_bytes())
responses=json.loads((OUT/'generation-results.json').read_text())
changed=[]
for r in responses['rows']:
    s=r.get('response','')
    if s.startswith('```json\n') and s.endswith('\n```'):
        inner=s[len('```json\n'):-len('\n```')]
        json.loads(inner)  # Invalid JSON is not repaired.
        r['response']=inner
        changed.append({'task':r['task'],'arm':r['arm'],'original_sha256':hashlib.sha256(s.encode()).hexdigest(),'payload_sha256':hashlib.sha256(inner.encode()).hexdigest()})
(audit/'generation-results.json').write_text(json.dumps(responses,indent=2),encoding='utf-8')
(audit/'normalization-receipt.json').write_text(json.dumps({'primary_responses_sha256':sha(OUT/'generation-results.json'),'original_grade_script_sha256':sha(source),'audit_grade_script_sha256':sha(OUT/'grade_fence_audit.py'),'transformed':changed,'primary_verdicts_unchanged':True},indent=2))
print(json.dumps({'secondary_cpu_audit':True,'transformed_wrappers':len(changed),'model_calls':0}))
