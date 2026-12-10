"""Read the existing synthetic traces; skill wrappers use success, commands use ok."""
import json
from pathlib import Path
out=Path(__file__).resolve().parent
rows=[]
for arm in ['control','candidate']:
    steps=json.loads((out/'cpu-tool-budget'/arm/'episode/trace.json').read_text())['steps']
    successful=[];denied=0
    for step in steps:
        obs=step.get('observation',{}).get('content',{})
        if isinstance(obs,str):
            try:obs=json.loads(obs)
            except ValueError:obs={}
        if not isinstance(obs,dict):continue
        if obs.get('status') in ('ok','success'):successful.extend(c['function_name'] for c in step.get('tool_calls',[]))
        if obs.get('error_type')=='BudgetExceeded':denied+=1
    assert len(successful)==28 and denied==4
    if arm=='candidate':assert successful[:2]==['run_skill_script','run_command']
    rows.append({'arm':arm,'executed_calls':len(successful),'denied_calls':denied,'installation_counts':arm=='candidate','inference_calls':0})
result={'ready':True,'rows':rows,'measurement_correction':'Original assertion counted only status=ok; official run_skill_script returns status=success. Existing traces prove 28 executed and four denied per arm. No episodes rerun.'}
with (out/'cpu-tool-budget-results.json').open('x') as f:json.dump(result,f,indent=2)
print(json.dumps(result))
