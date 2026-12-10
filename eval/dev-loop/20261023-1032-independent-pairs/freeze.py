"""Freeze certified pair selection, contexts, scoring, and one bounded allocation."""
import ast
from collections import Counter
from datetime import datetime,timezone
import random
from prepare_sources import ROOT,OUT,PRIOR,INVENTORY,load,save,sha
from prepare_packets import CASES
from protocol import prompt,parse_content

def main():
    assert not (OUT/'freeze.json').exists()
    inv=load(INVENTORY)
    for r in inv['eligibility_sources_rechecked']+inv['archive_sources']:assert sha(ROOT/r['path'])==r['sha256']
    cases=load(OUT/'packet-index.private.json');labels=load(OUT/'labels.private.json')['cases']
    assert len(cases)==16 and len({r['task'] for r in cases})==8
    repos=Counter(r['repo'] for r in cases);assert len(repos)>=6 and max(repos.values())<=4
    old_repos={r['repo'] for r in load(PRIOR/'packet-index.private.json')}
    assert len(set(repos)-old_repos)>=3
    assert Counter(r['label'] for r in labels)=={'control':8,'defect':8}
    for case in cases:
        result=load(OUT/case['cpu_receipt'])
        assert sha(OUT/case['cpu_receipt'])==case['cpu_receipt_sha256']
        assert result['probe_sha256']==sha(OUT/'probe_cpu.py')
        assert result['state']=='EXECUTED' and result['observation']['satisfied']==(next(g for t,g in CASES if t==case['task'])==case['version'])
        for item in case['source_manifest']:assert sha(OUT/'intake'/case['task']/case['version']/item['path'])==item['file_sha256']
    assert sha(OUT/'protocol.py')==sha(PRIOR/'protocol.py'),'Protocol changed'
    parse_content('```json\n{"behavior":["x"],"unknowns":[]}\n```',1)
    parse_content('{"verdict":"NO_DEFECT_FOUND","findings":[],"reason":"x"}',2)
    for bad in ['', '{"verdict":"DEFECT","findings":[],"reason":"x"}', 'prefix {}']:
        try:parse_content(bad,2)
        except (AssertionError,ValueError):pass
        else:raise AssertionError('Invalid output accepted')
    for path in OUT.glob('*.py'):ast.parse(path.read_text(encoding='utf-8'))
    for r in cases:
        issue=(OUT/'packets'/r['packet']/'issue.txt').read_text(encoding='utf-8')
        blind=prompt(r['packet'],'independent',1);aware=prompt(r['packet'],'ordinary',1)
        assert issue not in blind and aware.replace('PUBLIC ISSUE:\n'+issue+'\n\n','',1)==blind
        assert prompt(r['packet'],'ordinary',2,'same')==prompt(r['packet'],'independent',2,'same')
    # Within each quality class, four packets start with each arm; balance which
    # version of each task appears first while separating the counterparts.
    ordered=[];shuffled=CASES[:];random.Random(231064).shuffle(shuffled)
    for half in [0,1]:
        for i,(task,good) in enumerate(shuffled):
            version=good if (i+half)%2==0 else ('b' if good=='a' else 'a')
            ordered.append(next(r for r in cases if r['task']==task and r['version']==version))
    schedule=[];counts=Counter()
    labelmap={r['packet']:r['label'] for r in labels}
    for r in ordered:
        label=labelmap[r['packet']];first='ordinary' if counts[label]%2==0 else 'independent';counts[label]+=1
        for arm in [first,'independent' if first=='ordinary' else 'ordinary']:
            for stage in [1,2]:schedule.append({'call':len(schedule)+1,'packet':r['packet'],'arm':arm,'stage':stage})
    assert len(schedule)==64 and len({(r['packet'],r['arm'],r['stage']) for r in schedule})==64
    save(OUT/'plan.json',{'authorized_by':'Owner requested CPU certification then the 64-call test, with GPU handoff before launch; no training or uploads.',
      'study':'Separate eight-task matched good/bad follow-up; no pooling with the failed first pilot',
      'backend':'local llama.cpp Gemma 4 31B Q4_0 + MTP; screening stand-in, not competition W4A16-CT',
      'sampling':{'temperature':0.2,'top_p':0.95,'seed':17,'max_tokens':1536},'reasoning_budget':512,'context':32768,
      'allocation_seconds':1200,'request_timeout_seconds':180,'max_generation_requests':64,'retries':0,'repeats':0,'training':False,'uploads':0,'schedule':schedule,
      'sample':{'tasks':8,'patches':16,'repositories':len(repos),'repositories_new_to_pilot':sorted(set(repos)-old_repos),'max_tasks_per_repository':2},
      'advance_gate':{'additional_real_catches_min':2,'additional_catch_repositories_min':2,'each_extra_catch_good_counterpart_accepted':True,'lost_real_catches_max':0,'independent_control_false_alarms_max':0,'independent_unsupported_claims_no_more_than_ordinary':True,'missing_invalid_leaked_inadequate_packets_max':0},
      'scoring':'Per task: actionable real catch on bad, correct acceptance on good, and both together. A false-reason DEFECT is a miss plus unsupported criticism. Count unsupported individual findings on both labels. Abstentions do not accept a control. Invalid/missing outputs remain in denominators and fail gate.',
      'judgment':'Shuffle 32 finals under opaque IDs and save judgments before opening arm/version key. Same-curator single-analyst adjudication, not independent human rating. Any real patch-introduced defect supported by source can count; private witness not the only permissible finding. Preserve disputed CPU verification separately.',
      'stop':'64 physical attempts, transport/server/host-resource failure or 20-minute allocation. No retries, repairs, automatic relaunch or repeat.',
      'allocation_estimate':'Prior 32 calls: 358.16 seconds. Expanded contexts fit CPU tokenizer; retain conservative 20-minute cap, about 12-20 minutes expected. No guarantee.',
      'decision':'Pass only earns proposing unchanged repeat. Small/mixed result parks expansion; no new cohorts until one passes.',
      'limits':'Purposive already-exposed training tasks, small control count, single quantized backend and same curator. No held-out, repair-lift, training or promotion claim.'})
    exclusions={'werkzeug_2938':'Both address public wrong-413 issue; opposite grade does not establish an unambiguous defect.',
      'markdown_1440':'One version only adds a reproduction script, with no production patch to compare.',
      'attrs_1009':'Public issue permits rejection or mapping after schema change; label/control adequacy ambiguous.',
      'cfn-lint_4026':'Focused wildcard check initially separated versions; added bracket-class negative found a defect in the proposed good control. Both are defective; excluded before inference.',
      'werkzeug_2673':'Both fix the requested Response behavior; only related dump_cookie breadth distinguishes CPU results, excluded as debatable scope.',
      'RDT_970':'Both own patches address the reported object-dtype rounding failure; no unambiguous bad label established.'}
    save(OUT/'certification.json',{'state':'EIGHT_PAIRS_CERTIFIED','utc':datetime.now(timezone.utc).isoformat(),'pairs':CASES,'tasks':8,'repositories':len(repos),'new_repositories':sorted(set(repos)-old_repos),'same_witness_pass_good_fail_bad':8,'actual_package_execution':True,'behavioral_dependency_stubs':False,'controlled_inputs':'packaging_218 substitutes documented sys/platform input values, executes actual package logic and mappings.','excluded_in_order':exclusions,'not_admitted':['werkzeug_2995','cfn-lint_3866','werkzeug_2692'],'lookahead':'Own issue/patch for werkzeug_2995 inspected in intake batch; no CPU certification or admission after eighth pair reached at cfn-lint_3965.','cpu_infrastructure':'Initial Flask per-task environment path missing; reused existing public Flask environment. No dependency installs. Old probe receipts preserved; final certification uses current probe hash throughout.','production_projection':'Exact own production-package hunks only. Root reproduction scripts omitted to exclude solver rationale. Full own patches and omission manifest retained. No production edit or planted bug.','control_claim':'Passing a focused public-contract witness supports a control label but does not prove universal correctness. Real defects in controls are reported as control contamination and fail the study, not silently dismissed.'})
    fit=load(OUT/'context-fit.json');assert len(fit['packets'])==16 and max(r['conservative_total_bound'] for r in fit['packets'])<32768
    for rel,h in load(OUT/'backend-files.json').items():assert sha(ROOT/rel)==h,rel
    files=set(p for p in OUT.iterdir() if p.is_file() and p.suffix in ['.py','.json','.txt'])
    files.update(p for p in (OUT/'packets').rglob('*') if p.is_file())
    files.update(p for p in (OUT/'cpu-probes').glob('*.json'))
    for r in cases:
        folder=OUT/'intake'/r['task'];files.update(folder/name for name in ['provenance.json','issue.txt',f'own-{r["version"]}.diff',f'production-{r["version"]}.diff'])
        files.update(folder/r['version']/s['path'] for s in r['source_manifest'])
    save(OUT/'freeze.json',{'utc':datetime.now(timezone.utc).isoformat(),'files':{str(p.relative_to(OUT)):sha(p) for p in sorted(files)},'generation_calls_before_freeze':0})
    print('Frozen: 8 certified pairs, 7 repositories, 64 calls, 20-minute cap. No training or uploads.')

if __name__=='__main__':main()
