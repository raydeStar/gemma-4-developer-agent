"""Compute predeclared development gates; a passing result never authorizes an upload."""
from pathlib import Path
import json
import re

TASKS=['click_2397','werkzeug_2692','cfn-lint_3947','cfn-lint_4023']
CONTROLS=['werkzeug_2692','cfn-lint_4023']
SCHEDULE=[(iid,arm) for n,iid in enumerate(TASKS) for arm in (['control','candidate'] if n%2==0 else ['candidate','control'])]

def metrics(episode,transport):
    result=json.loads((episode/'result.json').read_text())
    trace=json.loads((episode/'trace.json').read_text()) if (episode/'trace.json').exists() else {'steps':[]}
    calls=[json.loads(l) for l in (transport/'calls.jsonl').read_text().splitlines()] if (transport/'calls.jsonl').exists() else []
    physical=[c for c in calls if c.get('attempts')]
    result.update(physical_model_calls=len(physical),output_tokens=sum((c.get('response',{}).get('usage') or {}).get('completion_tokens',0) for c in physical),
                  input_tokens=sum((c.get('response',{}).get('usage') or {}).get('prompt_tokens',0) for c in physical),cost_usd=sum(c.get('cost_usd',0) for c in physical))
    result['transport_errors']=sum(c.get('status')!=200 for c in calls)
    result['protocol_errors']=0;result['tool_calls']=0;result['first_edit_call']=None;result['locator_call']=None
    for c in physical:
        for choice in c.get('response',{}).get('choices',[]):
            if choice.get('finish_reason')=='length' and not (choice.get('message') or {}).get('tool_calls'):
                result['protocol_errors']+=1
    for step in trace.get('steps',[]):
        obs=step.get('observation',{}).get('content',{})
        if isinstance(obs,str):
            try:obs=json.loads(obs)
            except ValueError:obs={}
        if not isinstance(obs,dict):obs={}
        for call in step.get('tool_calls',[]):
            result['tool_calls']+=1
            name=call.get('function_name');args=call.get('arguments',{})
            if not isinstance(args,dict):result['protocol_errors']+=1;continue
            command=args.get('command','')
            if name=='run_command' and '/tmp/locate.py' in command and obs.get('status')=='ok' and obs.get('exit_code',0)==0 and re.search(r'\b(?:async\s+)?def\s',obs.get('stdout','')):
                result['locator_call']=result['locator_call'] or result['tool_calls']
            mutation=name in ('edit_file','write_file') or (name=='run_command' and re.search(r'write_text\s*\(|write_bytes\s*\(|\.write\s*\(|sed\s+-i|apply_patch',command))
            if mutation and obs.get('status')=='ok' and obs.get('exit_code',0)==0 and result['first_edit_call'] is None:
                result['first_edit_call']=result['tool_calls']
            if obs.get('error_type') in ('ValidationError','UnknownToolError') or obs.get('error_code')=='INVALID_ARGUMENTS':
                result['protocol_errors']+=1
    result['locator_before_edit']=bool(result['locator_call'] and result['first_edit_call'] and result['locator_call']<result['first_edit_call'])
    return result

def gate(rows):
    keys=[(r['task'],r['arm']) for r in rows]
    complete=keys==SCHEDULE and all(r['state'] in ('PASS','FAIL') and r.get('transport_errors',0)==0 for r in rows)
    wins=[];losses=[];ties=[];joint=[];missing=[]
    by={(r['task'],r['arm']):r for r in rows}
    for iid in TASKS:
        a,b=by.get((iid,'control')),by.get((iid,'candidate'))
        if not a or not b or a['state'] not in ('PASS','FAIL') or b['state'] not in ('PASS','FAIL'):
            missing.append(iid);continue
        if a['state']=='PASS' and b['state']=='PASS':joint.append((a,b))
        if b['state']=='PASS' and a['state']=='FAIL':wins.append(iid)
        elif a['state']=='PASS' and b['state']=='FAIL':losses.append(iid)
        else:ties.append(iid)
    preserved=all(by.get((iid,arm),{}).get('state')=='PASS' for iid in CONTROLS for arm in ['control','candidate'])
    ratios={}
    for metric in ['agent_seconds','physical_model_calls','output_tokens']:
        a=sum(x[metric] for x,y in joint);b=sum(y[metric] for x,y in joint)
        ratios[metric]=b/a if a else None
    per_pair={a['task']:{metric:b[metric]/a[metric] if a[metric] else None for metric in ratios} for a,b in joint}
    within_cost=bool(joint) and all(v is not None and v<=1.25 for pair in per_pair.values() for v in pair.values())
    protocol=all(r.get('protocol_errors',0)==0 and r.get('transport_errors',0)==0 for r in rows if r['arm']=='candidate')
    mechanism=any(by[(iid,'candidate')].get('locator_before_edit',False) for iid in wins)
    passed=complete and bool(wins) and not losses and preserved and within_cost and protocol and mechanism
    return {'pass':bool(passed),'scheduled_attempts':8,'recorded_attempts':len(rows),'distinct_tasks':4,'repositories':3,
            'complete':complete,'wins':wins,'losses':losses,'ties':ties,'incomplete_pairs':missing,
            'both_solved_controls_preserved':preserved,'joint_solve_cost_ratios':ratios,'per_pair_cost_ratios':per_pair,'within_cost':within_cost,
            'candidate_protocol_clean':protocol,'locator_before_winning_edit':mechanism,
            'decision':'REPEAT_ONCE' if passed else ('PARK' if complete else 'INCONCLUSIVE')}

def stable(first,second):
    a,b=gate(first),gate(second)
    repeated=sorted(set(a['wins'])&set(b['wins']))
    return {'first':a,'second':b,'stable_wins':repeated,'earns_runtime_confirmation':bool(a['pass'] and b['pass'] and repeated),
            'promotion_or_upload_authorized':False}
