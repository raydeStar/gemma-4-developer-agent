"""Prepare conversations through the first missing-parameter observation. Never run a probe."""
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'dev/loop'))
from retry_waste import blocked_ids, calls_of, messages_through


def schema_for(bundle):
    agent=ROOT/'submissions'/bundle/'agent.yaml'
    text=agent.read_text()
    block=re.search(r'^tools:\n((?:[ \t]+.*\n)+)',text,re.M)
    assert block, bundle
    names=re.findall(r'^\s+-\s+(\w+)\s*$',block[1],re.M)
    skills=bool(re.search(r'^skills:',text,re.M))
    template='bf-verifyskill4' if skills else ('ext-budgetfit-v5' if bundle=='ext-budgetfit-v5' else 'bf-tools36')
    path=ROOT/'eval/lora'/f'tools_{template}.json'
    tools=json.loads(path.read_text())
    skill_names={'list_skills','load_skill','load_skill_resource','run_skill_script'} if skills else set()
    desired=set(names)|skill_names
    selected=[t for t in tools if t['function']['name'] in desired]
    assert {t['function']['name'] for t in selected}==desired,(bundle,desired)
    return selected,{'schema_template':str(path.relative_to(ROOT)),'schema_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                     'bundle_declaration':str(agent.relative_to(ROOT)),'bundle_declaration_sha256':hashlib.sha256(agent.read_bytes()).hexdigest(),
                     'scope':'Stored tool schemas filtered by current bundle tool/skill declarations; historical trace messages are unchanged. Not an attestation of historical schema bytes.'}


def main():
    report=ROOT/'eval/parser-repro-20261011/retry-waste.json'
    rows=json.loads(report.read_text())['rows'];blocked=blocked_ids()
    contexts=[];skipped=[]
    for row in rows:
        if not row['has_spiral'] or row['duplicate_content_of']:continue
        if row['probe_cut_step'] is None:
            skipped.append({'trace':row['trace'],'reason':'Spiral has no missing-parameter error; no requested cutoff exists.'});continue
        assert row['task'] not in blocked
        path=Path(row['trace']);raw=path.read_bytes()
        assert hashlib.sha256(raw).hexdigest()==row['sha256']
        trace=json.loads(raw);calls=calls_of(trace)
        failed=next(c for c in calls if c['kind']=='missing_parameter')
        assert failed['step']==row['probe_cut_step']
        tools,source=schema_for(row['bundle'])
        messages=messages_through(trace,failed['step'])
        assert messages[-1]['role']=='tool' and 'mandatory input parameters are not present' in messages[-1]['content']
        contexts.append({'task':row['task'],'bundle':row['bundle'],'run':row['run'],'resolved':row['resolved'],
                         'step':failed['step'],'trace':row['trace'],'trace_sha256':row['sha256'],
                         'messages':messages,'tools':tools,'tools_provenance':source,
                         'failed_tool':failed['tool'],'failed_arguments':failed['arguments'],
                         'cut_is_in_identical_failure_spiral':any(s['first_call']<=failed['index']<=s['last_call'] for s in row['spirals']),
                         'spirals':row['spirals'],'cutoff':'Immediately after first missing-parameter error, before any later assistant action.',
                         'probe_executed':False})
    output=ROOT/'eval/probes/edit_spiral_contexts.jsonl';output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf-8') as f:
        for row in contexts:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    receipt={'contexts':len(contexts),'distinct_tasks':len({r['task'] for r in contexts}),
             'cut_inside_spiral':sum(r['cut_is_in_identical_failure_spiral'] for r in contexts),
             'cut_outside_spiral':sum(not r['cut_is_in_identical_failure_spiral'] for r in contexts),
             'skipped':skipped,'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'model_calls':0,
             'schema_caveat':'Existing archived schema templates matched to current bundle declarations; verify desired serving schemas before executing a later probe.'}
    (ROOT/'eval/parser-repro-20261011/probe-contexts-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({k:v for k,v in receipt.items() if k!='skipped'}))
    print('Contexts stop at the first error. No future answer has slipped into the envelope.')


if __name__=='__main__':main()
