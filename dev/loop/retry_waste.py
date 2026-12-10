"""Offline error/spiral metrics for Colab, Kaggle and local ADK trace archives."""
from __future__ import annotations
import argparse
import ast
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]


def decoded(value):
    if not isinstance(value,str):return value
    try:return json.loads(value)
    except (ValueError,TypeError):
        try:return ast.literal_eval(value)
        except (ValueError,SyntaxError):return value


def error_kind(observation):
    if observation is None:return 'unknown'
    observation=decoded(observation)
    content=observation.get('content',observation) if isinstance(observation,dict) else observation
    obj=decoded(content)
    text=content if isinstance(content,str) else json.dumps(content)
    if 'mandatory input parameters are not present' in text:return 'missing_parameter'
    if isinstance(obj,dict):
        if obj.get('error') or str(obj.get('status','')).lower() in ('error','failed','failure'):
            return 'tool_error'
        if isinstance(obj.get('exit_code'),int) and obj['exit_code']!=0:return 'command_failure'
        return 'ok' if obj else 'unknown'
    if isinstance(text,str) and text.strip().lower().startswith(('error:','exception:')):return 'tool_error'
    return 'ok' if text else 'unknown'


def calls_of(trace):
    calls=[]
    for step_index,step in enumerate(trace.get('steps',[])):
        tools=decoded(step.get('tool_calls')) or []
        observation=decoded(step.get('observation'))
        for tool in tools:
            obs=observation if len(tools)==1 else None
            if isinstance(observation,list):
                obs=next((x for x in observation if x.get('tool_call_id')==tool.get('tool_call_id')),None)
            name=tool.get('function_name',tool.get('function',{}).get('name','unknown'))
            arguments=decoded(tool.get('arguments',tool.get('function',{}).get('arguments',{})))
            identity=json.dumps([name,arguments],sort_keys=True,separators=(',',':'),ensure_ascii=False)
            kind=error_kind(obs)
            calls.append({'index':len(calls),'step':step_index,'tool':name,'arguments':arguments,
                          'kind':kind,'failed':kind in ('missing_parameter','tool_error','command_failure'),
                          'identity':identity,'call_sha256':hashlib.sha256(identity.encode()).hexdigest(),
                          'observation':obs,'tool_call_id':tool.get('tool_call_id')})
    return calls


def spirals_of(calls):
    spirals=[]
    i=0
    while i<len(calls):
        if not calls[i]['failed']:
            i+=1;continue
        end=i+1
        while end<len(calls) and calls[end]['failed'] and calls[end]['identity']==calls[i]['identity']:
            end+=1
        if end-i>=3:
            spirals.append({'first_call':i,'last_call':end-1,'first_step':calls[i]['step'],
                            'last_step':calls[end-1]['step'],'tool':calls[i]['tool'],'failed_calls':end-i,
                            'wasted_retry_calls':end-i-1,'call_sha256':calls[i]['call_sha256'],
                            'error_kinds':dict(Counter(c['kind'] for c in calls[i:end]))})
        i=end
    return spirals


def analyze(trace):
    calls=calls_of(trace)
    tools=defaultdict(Counter)
    for call in calls:
        row=tools[call['tool']];row['calls']+=1;row[call['kind']]+=1
        row['failed']+=call['failed']
        row['rejected']+=call['kind'] in ('missing_parameter','tool_error')
    spirals=spirals_of(calls)
    return {'calls':len(calls),'tools':{k:dict(v) for k,v in tools.items()},'spirals':spirals,
            'has_spiral':bool(spirals),'spiral_failed_calls':sum(s['failed_calls'] for s in spirals),
            'wasted_retry_calls':sum(s['wasted_retry_calls'] for s in spirals)},calls


def blocked_ids():
    policy=ROOT/'experiments/process-v1/policy.json'
    split=ROOT/'official/competition/experiment-split-v1.json'
    p=json.loads(policy.read_text());s=json.loads(split.read_text())
    return set(p['excluded_task_ids'])|{r['instance_id'] for k in ['confirmation','singleton_sentinel'] for r in s['splits'][k]}


def run_metadata(path,task):
    """Resolve verdicts from neighboring reports, never infer unresolved from missing metadata."""
    group=path.parent.parent
    for ancestor in [group,*list(group.parents)[:4]]:
        summary=ancestor/'summary.json'
        if summary.exists():
            data=json.loads(summary.read_text(encoding='utf-8-sig'))
            match=next((r for r in data.get('runs',[]) if r.get('task',r.get('instance_id'))==task and r.get('bundle')==group.name),None)
            if match:return {'bundle':group.name,'resolved':match.get('resolved'),'summary':str(summary),'run':ancestor.name}
        results=ancestor/'task_results.jsonl'
        if results.exists():
            for line in results.read_text(encoding='utf-8-sig').splitlines():
                r=json.loads(line)
                if r.get('instance_id',r.get('task_id'))==task:
                    return {'bundle':ancestor.parent.name,'resolved':r.get('resolved'),'summary':str(results),'run':ancestor.parent.name}
    return {'bundle':group.name,'resolved':None,'summary':None,'run':group.parent.parent.name}


def messages_through(trace,stop):
    """Reconstruct the ADK chat up to and including one tool observation, with no future steps."""
    messages=[]
    for i,step in enumerate(trace.get('steps',[])):
        if i>stop:break
        source=step.get('source')
        if source in ('system','user'):
            messages.append({'role':source,'content':step.get('message','')});continue
        calls=decoded(step.get('tool_calls')) or []
        if not calls:
            if step.get('message'):messages.append({'role':'assistant','content':step['message']})
            continue
        if len(calls)!=1:raise ValueError('Multi-call observation cannot be reconstructed unambiguously')
        tool=calls[0];call_id=tool.get('tool_call_id') or f'trace-step-{i}'
        messages.append({'role':'assistant','content':'','reasoning_content':step.get('message') or '',
                         'tool_calls':[{'id':call_id,'type':'function','function':{'name':tool['function_name'],
                            'arguments':json.dumps(decoded(tool.get('arguments')) or {},ensure_ascii=False)}}]})
        obs=decoded(step.get('observation')) or {}
        content=obs.get('content','') if isinstance(obs,dict) else obs
        messages.append({'role':'tool','tool_call_id':call_id,
                         'content':content if isinstance(content,str) else json.dumps(content)})
    return messages


def summarize(rows):
    tools=defaultdict(Counter)
    for row in rows:
        for name,counts in row['tools'].items():tools[name].update(counts)
    return {'trace_files':len(rows),'distinct_tasks':len({r['task'] for r in rows}),
            'runs_with_spiral':sum(r['has_spiral'] for r in rows),
            'spiral_runs_resolved':sum(r['has_spiral'] and r['resolved'] is True for r in rows),
            'spiral_runs_verdict_unknown':sum(r['has_spiral'] and r['resolved'] is None for r in rows),
            'spiral_failed_calls':sum(r['spiral_failed_calls'] for r in rows),
            'wasted_retry_calls':sum(r['wasted_retry_calls'] for r in rows),
            'tools':{name:{**counts,'rejected_rate':counts['rejected']/counts['calls']} for name,counts in sorted(tools.items())}}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('roots',nargs='*',type=Path,default=[ROOT/'eval/kaggle-bench',ROOT/'eval/colab-bench'])
    ap.add_argument('--out',type=Path,default=ROOT/'eval/parser-repro-20261011')
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    blocked=blocked_ids();rows=[];skipped=[];seen={}
    for root in args.roots:
        for path in sorted(root.rglob('trace_*.json')):
            task=path.stem[6:]
            if task in blocked:
                skipped.append({'path':str(path),'task':task,'reason':'protected task; unopened'});continue
            raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
            trace=json.loads(raw);stats,calls=analyze(trace)
            row={'trace':str(path.resolve()),'sha256':sha,'task':task,**run_metadata(path,task),**stats,
                 'duplicate_content_of':seen.get(sha)}
            seen.setdefault(sha,row['trace'])
            row['probe_cut_step']=next((c['step'] for c in calls if c['kind']=='missing_parameter'),None) if stats['has_spiral'] else None
            rows.append(row)
    unique=[r for r in rows if not r['duplicate_content_of']]
    report={'definition':{'rejected':'JSON error field, error/failed/failure status, or missing-parameter invocation; nonzero status-ok command results are separate command failures.',
                          'spiral':'At least three identical consecutive failing tool calls. Argument object keys are canonicalized; text and values are not normalized.',
                          'wasted_retry_calls':'All calls after the first failed call in each spiral (length minus one). All failed spiral calls are also reported.',
                          'duplicates':'Identical full trace bytes are reported both as files and as unique artifacts; independent trial counts are not inferred.',
                          'unknown':'Missing or ambiguous observations break spirals and are counted; missing verdicts remain null.'},
            'all_files':summarize(rows),'unique_trace_artifacts':summarize(unique),
            'by_bundle':{name:summarize([r for r in unique if r['bundle']==name]) for name in sorted({r['bundle'] for r in unique})},
            'protected_unopened':skipped,'rows':rows,'model_calls':0}
    (args.out/'retry-waste.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report['unique_trace_artifacts'].items() if k!='tools'}))
    print('Archived calls counted; no probe or model run. The ledger keeps every stumble.')


if __name__=='__main__':main()
