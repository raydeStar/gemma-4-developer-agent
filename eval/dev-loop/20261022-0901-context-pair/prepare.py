"""Freeze an eight-call development diagnostic, without consulting solution patches."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import tarfile

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
POOL = ROOT/'eval/lora-rft-20261016/pool'
AUDIT = ROOT/'eval/execution-20261022'
CASES = [('click_2397','a'), ('werkzeug_2692','a'), ('cfn-lint_3947','b'), ('cfn-lint_4023','b')]

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p, v):
    with Path(p).open('x',encoding='utf-8') as f: json.dump(v,f,indent=2)

def words(s):
    return set(re.findall(r'[a-z][a-z0-9_]{2,}',s.lower())) - {'the','and','for','with','this','that','from','return','none','self','true','false'}

def section(path, lines, start, end):
    return f'\nFILE {path}, lines {start}-{end}\n```python\n'+''.join(lines[start-1:end])+'\n```\n'

def main():
    eligibility=read(AUDIT/'training-audit-eligibility.json')
    for source in eligibility['sources']:
        assert sha(ROOT/source['path']) == source['sha256'], source['path']
    eligible={r['task'] for r in eligibility['eligible']}
    assert all(i in eligible for i,_ in CASES)
    details=read(AUDIT/'rejected-edit-details.json')
    env=read(AUDIT/'replay-preflight-v2.json')
    manifest=read(POOL/'pool-manifest.json')
    prompts=[]; rows=[]
    for index,(iid,arm) in enumerate(CASES):
        d=next(r for r in details if (r['task'],r['arm'])==(iid,arm))
        tp=ROOT/d['trace_path']; assert sha(tp)==d['trace_sha256']
        trace=read(tp)
        # Only paths and read ranges before the first typed mutation are used.
        # No later edits, winning patches, test output or reference answers enter.
        paths=[]
        for s in trace['steps']:
            stop=False
            for c in s.get('tool_calls',[]):
                if c['function_name'] in ('edit_file','write_file'): stop=True; break
                if c['function_name']!='read_file':continue
                a=c['arguments']; p=a.get('filepath','')
                if p.endswith('.py') and 'test' not in p.lower() and p not in [x['filepath'] for x in paths]: paths.append(a)
            if stop or len(paths)>=3:break
        snapshot=POOL/'snapshots'/f'{iid}.tgz'
        assert sha(snapshot)==manifest['files'][f'snapshots/{iid}.tgz']['sha256']
        # Read only the selected public issue. Protected fields are not retained.
        for line in (POOL/'tasks.jsonl').read_bytes().splitlines():
            hit=re.search(rb'"instance_id"\s*:\s*"([^"\\]+)"',line)
            if hit and hit[1].decode()==iid:
                td=json.loads(line); issue=td['problem_statement']; repo=td['repo']; task_sha=hashlib.sha256(line).hexdigest(); del td; break
        sources={}; windows=[]; units=[]
        with tarfile.open(snapshot) as tf:
            members={m.name.removeprefix('./'):m for m in tf.getmembers() if m.isfile()}
            for a in paths:
                p=a['filepath']; code=tf.extractfile(members[p]).read().decode('utf-8'); lines=code.splitlines(keepends=True)
                sources[p]=code
                start=a.get('start_line') or 1; end=min(a.get('end_line') or start+149,len(lines),start+149)
                windows.append(section(p,lines,start,end))
                tree=ast.parse(code)
                for node in ast.walk(tree):
                    if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
                    first=min([node.lineno]+[n.lineno for n in node.decorator_list])
                    txt=section(p,lines,first,node.end_lineno)
                    score=8*len(words(node.name)&words(issue))+len(words(txt)&words(issue))
                    units.append((score,p,first,txt))
        control=''.join(windows)[:18000]
        # Identical allowance; whole bodies must fit. No mid-function slicing.
        body=''; chosen=[]
        for score,p,line,txt in sorted(units,key=lambda x:(-x[0],x[1],x[2])):
            if len(body)+len(txt)<=len(control):body+=txt;chosen.append({'path':p,'line':line,'score':score})
        assert body and body!=control
        case_dir=OUT/'inputs'/iid;case_dir.mkdir(parents=True,exist_ok=False)
        save(case_dir/'public-sources.json',sources)
        prefix=('Fix the public repository issue below using only the supplied source context. '
                'Produce one JSON object, with no markdown or explanation: '
                '{"edits":[{"filepath":"path","old_string":"exact existing text","new_string":"replacement"}]}. '
                'Use at most six nonempty exact-string replacements, applied in order. '
                'Only edit the supplied source files. Do not edit tests, configuration or dependencies. '
                'Return {"edits":[]} if you cannot identify a sound source repair.\n\nISSUE\n'+issue+'\n\nSOURCE CONTEXT\n')
        for label,context in [('windows',control),('bodies',body)]:
            prompt=prefix+context
            target=case_dir/f'{label}.txt';target.write_text(prompt,encoding='utf-8',newline='')
            prompts.append({'task':iid,'arm':label,'prompt':prompt,'sha256':sha(target)})
        er=next(r for r in env['rows'] if r['task']==iid)
        rows.append({'task':iid,'repo':repo,'historically_resolved':d['resolved'],'trace_arm':arm,
            'trace_sha256':sha(tp),'snapshot_sha256':sha(snapshot),'task_row_sha256':task_sha,
            'python':er['python'],'requirements_sha256':er['requirements_sha256'],'environment':er['environment'],
            'paths':[a['filepath'] for a in paths], 'window_chars':len(control),'body_chars':len(body),'bodies_selected':chosen})
    schedule=[]
    for i,(iid,_) in enumerate(CASES):
        for a in (['windows','bodies'] if i%2==0 else ['bodies','windows']):schedule.append({'task':iid,'arm':a})
    save(OUT/'prompts.json',prompts)
    plan={'state':'FROZEN_BEFORE_GENERATION','at_utc':datetime.now(timezone.utc).isoformat(),
        'selection':'Four previously CPU-replayed tasks with consistent exit 0/1: two historical failures and both solved controls; three repositories. Selected diagnostic, not random sample.',
        'mechanism':'Issue-ranked complete function bodies may improve one-shot patch validity over read windows under the same character ceiling.',
        'scope':'One-shot public-issue diagnostic, initial snapshot, same first three Python source paths read before first typed mutation. Not a full agent or continuation replay.',
        'schedule':schedule,'rows':rows,'prompts_sha256':sha(OUT/'prompts.json'),'prepare_sha256':sha(__file__),
        'model':'google/gemma-4-31b','backend':'Kaggle server-side Benchmarks; generic 31B, exact CT parity unverified',
        'max_calls':8,'max_output_tokens_per_call':6144,'max_prompt_characters':60000,'attempts_per_arm':1,
        'no_automatic_retries':True,'no_temperature_or_seed_override':'Proxy does not support temperature override; backend defaults shared, stochasticity remains.',
        'spend_guard_usd':1.0,'quota_source':'Free Kaggle Model Proxy credits only; no Vertex, local GPU, or Colab allocation',
        'promising_gate':'At least one paired verified rescue, no paired losses, both historical solved controls solved by both arms, no infrastructure errors. Then consider a separate exact-repeat/full-agent test; no automatic repeat.',
        'metrics':['resolved/attempted','paired wins/losses/ties','JSON/edit validity','input/output tokens','wall seconds','credit spend'],
        'limitations':['Tiny selected exposed cohort; no inference about leaderboard lift.','Character ceiling is shared; actual token counts may differ.','No tool-use loop or retries. Historical solved controls might fail under one-shot restrictions.']}
    assert all(len(p['prompt'])<=60000 for p in prompts)
    save(OUT/'plan.json',plan)
    print(json.dumps({'state':plan['state'],'rows':[{k:r[k] for k in ['task','paths','window_chars','body_chars','historically_resolved']} for r in rows]}))

if __name__=='__main__':main()
