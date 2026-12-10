"""Synthetic checks of decision boundaries; never touches model evidence."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import score
from prepare import OUT,save

def exercise(change=None):
    with tempfile.TemporaryDirectory(prefix='gemma-review-scoring-') as tmp:
        folder=Path(tmp);blind=[];judgments=[];key=[];index=[];labels=[]
        for i in range(8):
            for quality in ['defect','control']:
                packet=f'p{i}-{quality}';index.append({'packet':packet,'task':f't{i}','repo':f'r{i}','version':quality})
                labels.append({'packet':packet,'label':quality})
                for arm in ['ordinary','independent']:
                    name=f'{i}-{quality}-{arm}';caught=quality=='defect' and i<(2 if arm=='ordinary' else 4)
                    finding={'location':'f:1','problem':'wrong result','evidence':'direct source proof','fix':'correct result'}
                    answer={'verdict':'DEFECT' if caught else 'NO_DEFECT_FOUND','findings':[finding] if caught else [],'reason':'synthetic'}
                    blind.append({'judgment_id':name,'task':f't{i}','both_stages_format_valid':True,'final_answer':json.dumps(answer)})
                    judgments.append({'judgment_id':name,'real_defect':caught,'unsupported_findings':[],'notes':'synthetic'})
                    key.append({'judgment_id':name,'call':len(key)*2+2,'packet':packet,'arm':arm})
        data={'blind':blind,'judgments':judgments,'key':key,'index':index,'labels':labels}
        if change:change(data)
        for name,value in [('adjudication-blind.json',blind),('adjudications-blind.json',judgments),('adjudication-key.private.json',key),('packet-index.private.json',index),('labels.private.json',{'cases':labels}),('execution-audit.json',{'complete_raw_responses':64,'format_counts':{'valid':64}})]:save(folder/name,value)
        previous=score.OUT;score.OUT=folder
        try:
            with contextlib.redirect_stdout(io.StringIO()):score.main()
            return json.loads((folder/'unblinded-scores.json').read_text())
        finally:score.OUT=previous

def mutate_answer(data,name,verdict,real,unsupported):
    b=next(r for r in data['blind'] if r['judgment_id']==name);j=next(r for r in data['judgments'] if r['judgment_id']==name)
    answer={'verdict':verdict,'findings':([{'location':'f:1','problem':'claim','evidence':'assertion','fix':'change'}] if verdict=='DEFECT' else []),'reason':'synthetic'}
    b['final_answer']=json.dumps(answer);j['real_defect']=real;j['unsupported_findings']=unsupported

passed=exercise();assert passed['gate_pass'] and passed['qualifying_extra_catches']==2
false_reason=exercise(lambda d:mutate_answer(d,'2-defect-independent','DEFECT',False,[1]));assert not false_reason['gate_pass'] and false_reason['arms']['independent']['real_catch']==3 and false_reason['arms']['independent']['unsupported_claims']==1
alarm=exercise(lambda d:mutate_answer(d,'7-control-independent','DEFECT',False,[1]));assert not alarm['gate_pass'] and alarm['arms']['independent']['false_alarm']==1
abstention=exercise(lambda d:mutate_answer(d,'2-control-independent','INSUFFICIENT_EVIDENCE',False,[]));assert not abstention['gate_pass'] and abstention['qualifying_extra_catches']==1
lost=exercise(lambda d:mutate_answer(d,'0-defect-independent','NO_DEFECT_FOUND',False,[]));assert not lost['gate_pass'] and lost['bad_patch_lost_catches']==1
contamination=exercise(lambda d:mutate_answer(d,'7-control-independent','DEFECT',True,[]));assert not contamination['gate_pass'] and contamination['arms']['independent']['control_contamination']==1 and contamination['arms']['independent']['false_alarm']==0
def invalidate(data):
    b=next(r for r in data['blind'] if r['judgment_id']=='2-defect-independent')
    b['both_stages_format_valid']=False;b['final_answer']='Malformed but unsupported criticism remains visible.'
    j=next(r for r in data['judgments'] if r['judgment_id']==b['judgment_id'])
    j['real_defect']=False;j['unstructured_unsupported_claims']=['Visible unsupported criticism']
invalid=exercise(invalidate);assert not invalid['gate_pass'] and invalid['arms']['independent']['invalid_reviews']==1 and invalid['arms']['independent']['unsupported_claims']==1
save(OUT/'scoring-cpu-checks-final.json',{'synthetic_scenarios_passed':7,'inference_calls':0,'checks':['qualifying two-repository gain passes','false-reason DEFECT is miss plus unsupported claim','false alarm fails gate','abstention does not accept good counterpart','lost catch fails gate','true control defect is contamination, not false alarm','invalid response stays invalid and unsupported prose is retained']})
print('Seven synthetic scoring checks pass. No model answers inspected; the scales are ready.')
