"""Freeze before the first model allocation. CPU-only preparation is freely repairable."""
from datetime import datetime, timezone
import random
import shutil
from prepare import ROOT, OUT, load, save, sha, digest
from protocol import prompt, parse_content

def main():
    assert not (OUT/'freeze.json').exists()
    prior=ROOT/'eval/dev-loop/20261022-2048-source-refresh-local'
    for name in ['owned_watchdog.py','host_resource.py']:shutil.copyfile(prior/name,OUT/name)
    cases=load(OUT/'packet-index.private.json'); assert len(cases)==8 and len({x['repo'] for x in cases})>=3
    labels=load(OUT/'labels.private.json'); assert sum(x['label']=='defect' for x in labels['cases'])==4
    # CPU checks cover failure behavior, isolation, and fixed call accounting.
    parse_content('```json\n{"behavior":["x"],"unknowns":[]}\n```',1)
    parse_content('{"verdict":"NO_DEFECT_FOUND","findings":[],"reason":"No contradiction found."}',2)
    for bad in ['', '{"verdict":"DEFECT","findings":[],"reason":"x"}', 'prefix {"verdict":"NO_DEFECT_FOUND","findings":[],"reason":"x"}']:
        try:parse_content(bad,2)
        except (AssertionError,ValueError):pass
        else:raise AssertionError('Malformed output accepted')
    random.Random(20261023).shuffle(cases); schedule=[]
    for i,row in enumerate(cases):
        for arm in (['ordinary','independent'] if i%2==0 else ['independent','ordinary']):
            for stage in [1,2]:schedule.append({'call':len(schedule)+1,'packet':row['packet'],'arm':arm,'stage':stage})
        blind=prompt(row['packet'],'independent',1)
        aware=prompt(row['packet'],'ordinary',1)
        issue=(OUT/'packets'/row['packet']/'issue.txt').read_text(encoding='utf-8')
        assert issue not in blind and aware.replace('PUBLIC ISSUE:\n'+issue+'\n\n','',1)==blind
        assert prompt(row['packet'],'independent',2,'same')==prompt(row['packet'],'ordinary',2,'same')
    assert len(schedule)==32
    save(OUT/'plan.json',{'authorized_by':'User: run the 32-call diagnostic; no training or uploads yet',
      'study':'R16 issue-blind patch understanding versus matched issue-aware description',
      'backend':'local llama.cpp Gemma 4 31B Q4_0 + MTP; not competition W4A16-CT runtime',
      'sampling':{'temperature':0.2,'top_p':0.95,'seed':17,'max_tokens':1536},
      'reasoning_budget':512,'context':32768,'allocation_seconds':2400,'request_timeout_seconds':180,
      'max_generation_requests':32,'retries':0,'repeats':0,'uploads':0,'training':False,
      'schedule':schedule,'judgment':'Shuffle final answers into opaque IDs and hide arm mapping during single-analyst adjudication. Not independent human raters.',
      'primary_metrics':['actionable true catches out of four defect packets','false alarms out of four control packets','paired extra catches and losses','invalids and abstentions'],
      'advance_gate':{'extra_valid_catches_min':2,'extra_catch_repositories_min':2,'extra_false_alarms_max':0,'invalid_or_missing_or_leaked_packets_max':0},
      'sensitivity':'Also report excluding flask_4992: public example shorthand is a narrower API-contract interpretation.',
      'stop':'After 32 generation attempts or any transport/server/host-resource failure or 40-minute allocation. No retry. Format-invalid outputs remain recorded; dependent stage receives exact final content, without repair.',
      'credit':'No paid API/Vertex calls. Free Kaggle quota refreshed but direct API path previously failed; no remote upload permitted.',
      'sampling_limits':'Purposive exposed tasks; eight fixed own patches, no heldout generalization, repair benefit, significance, training or promotion claim.'})
    save(OUT/'preparation-notes.json',{'rejected_ambiguous_labels':['attrs_806','packaging_199','RDT_992','click_2041','polyfactory_653','werkzeug_2639','cfn-lint_3890','docformatter_182','markdown_1448','docformatter_195','packaging_185','packaging_213','pystac_1018'],
      'reason':'Historical failures whose public issue/source defects were not established in intake; excluded before outputs, not counted as negative examples.',
      'cpu_setup_correction':'First witness run used a from_mapping stub returning a dict; corrected stub to expected boolean contract. No model calls had occurred.',
      'resource_delay':'UnrealEditor began using GPU at 09:38 MDT; no model started while active.'})
    old=load(prior/'local-runtime.json'); verified={}
    for rel,expected in old['files'].items():
        actual=sha(ROOT/rel);assert actual==expected,rel;verified[rel]=actual
    save(OUT/'backend-files.json',verified)
    fixed=[p for p in OUT.rglob('*') if p.is_file() and '__pycache__' not in str(p) and p.suffix in ['.py','.json','.txt','.diff']]
    save(OUT/'freeze.json',{'utc':datetime.now(timezone.utc).isoformat(),'files':{str(p.relative_to(OUT)):sha(p) for p in fixed},'generation_calls_before_freeze':0})
    print('Protocol frozen: 8 packets, 16 two-stage reviews, 32 calls. The dice have their instructions.')

if __name__=='__main__':main()
