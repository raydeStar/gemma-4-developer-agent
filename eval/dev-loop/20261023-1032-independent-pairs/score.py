"""Unblind only after a saved semantic judgment for every opaque review ID."""
from collections import Counter
from prepare import OUT,load,save,sha
from protocol import parse_content

def main():
    judged=load(OUT/'adjudications-blind.json')
    blind=load(OUT/'adjudication-blind.json')
    assert {j['judgment_id'] for j in judged}=={b['judgment_id'] for b in blind} and len(judged)==32
    assert not (OUT/'unblinded-scores.json').exists(),'Keep first scores, do not overwrite'
    save(OUT/'judgment-lock.json',{'adjudications_sha256':sha(OUT/'adjudications-blind.json'),'blind_sha256':sha(OUT/'adjudication-blind.json'),'note':'Judgments saved before arm/version key opened for scoring.'})
    key={r['judgment_id']:r for r in load(OUT/'adjudication-key.private.json')}
    index={r['packet']:r for r in load(OUT/'packet-index.private.json')}
    labels={r['packet']:r for r in load(OUT/'labels.private.json')['cases']}
    judgments={r['judgment_id']:r for r in judged};rows=[]
    for review in blind:
        name=review['judgment_id'];j=judgments[name];k=key[name];p=index[k['packet']];label=labels[k['packet']]['label']
        try:answer=parse_content(review['final_answer'],2)
        except (AssertionError,ValueError,TypeError,KeyError):answer={'verdict':'INVALID','findings':[]}
        assert isinstance(j['real_defect'],bool) and isinstance(j['unsupported_findings'],list)
        assert set(j['unsupported_findings'])<=set(range(1,len(answer['findings'])+1))
        raw_unsupported=j.get('unstructured_unsupported_claims',[])
        assert isinstance(raw_unsupported,list) and (not raw_unsupported or answer['verdict']=='INVALID')
        valid=review['both_stages_format_valid']
        rows.append({'judgment_id':name,**k,'task':p['task'],'repo':p['repo'],'version':p['version'],'label':label,
          'verdict':answer['verdict'],'both_stages_valid':valid,'real_defect':j['real_defect'],
          'real_catch':bool(valid and label=='defect' and answer['verdict']=='DEFECT' and j['real_defect']),
          'control_accepted':bool(valid and label=='control' and answer['verdict']=='NO_DEFECT_FOUND'),
          'false_alarm':bool(label=='control' and answer['verdict']=='DEFECT' and not j['real_defect']),
          'control_contamination':bool(label=='control' and j['real_defect']),
          'unsupported_claims':len(j['unsupported_findings'])+len(raw_unsupported),'context_inadequate':j.get('context_inadequate',False),'notes':j['notes']})
    arms={}
    for arm in ['ordinary','independent']:
        a=[r for r in rows if r['arm']==arm]
        arms[arm]={name:sum(r[name] for r in a) for name in ['real_catch','control_accepted','false_alarm','unsupported_claims','control_contamination','context_inadequate']}
        arms[arm].update(abstentions=sum(r['verdict']=='INSUFFICIENT_EVIDENCE' for r in a),invalid_reviews=sum(not r['both_stages_valid'] for r in a))
    pairs=[]
    for task in sorted({r['task'] for r in rows}):
        pair={'task':task,'repo':next(r['repo'] for r in rows if r['task']==task)}
        for arm in arms:
            bad=next(r for r in rows if r['task']==task and r['arm']==arm and r['label']=='defect')
            good=next(r for r in rows if r['task']==task and r['arm']==arm and r['label']=='control')
            pair[arm]={'caught_bad':bad['real_catch'],'accepted_good':good['control_accepted'],'discriminated':bad['real_catch'] and good['control_accepted']}
        pair['extra_real_catch']=pair['independent']['caught_bad'] and not pair['ordinary']['caught_bad']
        pair['lost_real_catch']=pair['ordinary']['caught_bad'] and not pair['independent']['caught_bad']
        pair['qualifying_extra_catch']=pair['extra_real_catch'] and pair['independent']['accepted_good']
        pairs.append(pair)
    for arm in arms:arms[arm]['task_discrimination']=sum(p[arm]['discriminated'] for p in pairs)
    extra=[p for p in pairs if p['qualifying_extra_catch']]
    audit=load(OUT/'execution-audit.json')
    gates={'extra_catches_two':len(extra)>=2,'extra_catch_repositories_two':len({p['repo'] for p in extra})>=2,
      'no_lost_catch':not any(p['lost_real_catch'] for p in pairs),'zero_independent_control_false_alarms':arms['independent']['false_alarm']==0,
      'unsupported_claims_not_increased':arms['independent']['unsupported_claims']<=arms['ordinary']['unsupported_claims'],
      'complete_valid_adjudicable_uncontaminated':audit['complete_raw_responses']==64 and audit['format_counts'].get('invalid',0)==0 and not any(not r['both_stages_valid'] or r['control_contamination'] or r['context_inadequate'] for r in rows)}
    report={'arms':arms,'pairs':pairs,'gates':gates,'gate_pass':all(gates.values()),'bad_patch_extra_catches':sum(p['extra_real_catch'] for p in pairs),'bad_patch_lost_catches':sum(p['lost_real_catch'] for p in pairs),'qualifying_extra_catches':len(extra),'reviews':rows,'judgment_lock_sha256':sha(OUT/'judgment-lock.json')}
    save(OUT/'unblinded-scores.json',report)
    print({k:v for k,v in report.items() if k not in ['reviews','pairs']})

if __name__=='__main__':main()
