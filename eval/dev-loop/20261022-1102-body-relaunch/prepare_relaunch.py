"""Bind the owner's single authorized continuation; preserve the first run's evidence."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[2]
PRIOR=ROOT/'eval/dev-loop/20261022-0947-body-agent'

def save(name,obj):
    with (OUT/name).open('x',encoding='utf-8') as f:json.dump(obj,f,indent=2)

def replace_once(source,old,new):
    assert source.count(old)==1,old
    return source.replace(old,new,1)

assert not (OUT/'authorization.json').exists()
old_runtime=json.loads((PRIOR/'local-runtime.json').read_text())
old_close=json.loads((PRIOR/'local-closeout.json').read_text())
prior_seconds=datetime.fromisoformat(old_close['finished_utc']).timestamp()-old_runtime['start_epoch']
assert 0<prior_seconds<4*3600
names=['prepare.py','freeze.py','episode.py','strict_proxy.py','local_stage.py','owned_watchdog.py','panel_preflight.py','readout.py','test_cpu.py','test_gates.py','locator_source.py','candidate-build-v2.json','eligibility.json','api-readiness-decision.json']
for name in names:
    with (OUT/name).open('xb') as f:f.write((PRIOR/name).read_bytes())

launch=(PRIOR/'local_launch.py').read_text()
launch=replace_once(launch,"    assert not (OUT/'local-runtime.json').exists(),'One local allocation only'", "    assert not (OUT/'local-runtime.json').exists(),'One authorized relaunch only'\n    authorization=json.loads((OUT/'authorization.json').read_text())\n    assert authorization['authorized_relaunches']==1 and authorization['vertex_allocation_usd']==0\n    assert not (OUT/'relaunch-consumed.json').exists(),'Relaunch already consumed'")
launch=replace_once(launch,"time.time()+4*3600", "time.time()+authorization['remaining_local_gpu_seconds']")
launch=replace_once(launch,"    runtime['command']=cmd", "    runtime['command']=cmd\n    prior=json.loads((ROOT/authorization['prior_path']/'local-runtime.json').read_text())\n    assert runtime['files']==prior['files'] and cmd==prior['command'],'Backend changed since live readiness'\n    runtime['prior_owned_seconds']=authorization['prior_local_gpu_seconds']\n    runtime['cumulative_limit_seconds']=14400")
launch=replace_once(launch,"    log=(OUT/'local-server.log').open('x');server=", "    with (OUT/'relaunch-consumed.json').open('x') as f:json.dump({'at_utc':datetime.now(timezone.utc).isoformat(),'attempt':1},f)\n    log=(OUT/'local-server.log').open('x');server=")
(OUT/'local_launch.py').write_text(launch,encoding='utf-8',newline='\n')

driver=(PRIOR/'local_driver.py').read_text()
a=driver.index("    smoke=OUT/'local-smoke';")
b=driver.index("    plan=build('local',runtime)",a)
driver=driver[:a]+'''    authorization=json.loads((OUT/'authorization.json').read_text())
    prior=ROOT/authorization['prior_path']
    smoke=json.loads((prior/'local-smoke/readout.json').read_text())
    assert smoke['ready'] and len(smoke['rows'])==2
    assert all(r['state']=='PASS' and not r['transport_errors'] and not r['protocol_errors'] for r in smoke['rows'])
    original=json.loads((prior/'local-runtime.json').read_text())
    assert runtime['files']==original['files'] and runtime['command']==original['command']
    before=json.loads((prior/'local-serving-observation.json').read_text())
    assert runtime['serving_observation']['props']['default_generation_settings']==before['props']['default_generation_settings'],'Serving defaults changed'
    save(OUT/'reused-smoke.json',{'source':str(prior/'local-smoke/readout.json'),'sha256':sha(prior/'local-smoke/readout.json'),'new_smoke_calls':0,'locator_adoption_proven':False})
'''+driver[b:]
driver=replace_once(driver,"'/tmp/body-agent-local-20261022/'", "'/tmp/body-agent-relaunch-20261022/'")
driver=replace_once(driver,"    save(OUT/'local-plan.json',plan)", "    plan['execution_driver']={n:sha(OUT/n) for n in ['local_driver.py','local_stage.py','local_launch.py','panel_preflight.py','freeze.py']}\n    plan['relaunch_authorization_sha256']=sha(OUT/'authorization.json')\n    save(OUT/'local-plan.json',plan)")
(OUT/'local_driver.py').write_text(driver,encoding='utf-8',newline='\n')
save('authorization.json',{'at_utc':datetime.now(timezone.utc).isoformat(),'owner_request':'OK, I authorize one relaunch with the repaired preflight. Run the unchanged four-task paired screen on my local GPU, stay within today’s original limits, and repeat only if the gates pass. Keep Vertex off.',
 'authorized_relaunches':1,'prior_path':PRIOR.relative_to(ROOT).as_posix(),'prior_local_gpu_seconds':prior_seconds,'remaining_local_gpu_seconds':4*3600-prior_seconds,'vertex_allocation_usd':0,'additional_api_allocation_usd':0,'smoke_repeated':False,
 'screen_deadline_utc':'2026-10-22T21:00:00Z','repeat_deadline_utc':'2026-10-23T00:00:00Z','max_tool_calls':28,'task_minutes':8,'concurrency':1,'automatic_retries':False,'further_relaunches':False,'candidate_changes':False})
save('source-binding.json',{n:hashlib.sha256((OUT/n).read_bytes()).hexdigest() for n in names+['local_launch.py','local_driver.py']})
status=ROOT/'STATUS.md';text=status.read_text(encoding='utf-8')
entry='**2026-10-22 11:03 MDT (Codex) — ACTIVE: one owner-authorized local relaunch, `eval/dev-loop/20261022-1102-body-relaunch/`.** Repaired WSL preflight first; unchanged four-task/eight-attempt screen, conditional exact repeat, earlier 52.17 seconds included in the four-hour GPU cap. Vertex off.\n\n'
status.write_text(text.replace('## Lanes\n\n','## Lanes\n\n'+entry,1),encoding='utf-8',newline='\n')
print(json.dumps({'prepared':str(OUT),'remaining_gpu_seconds':4*3600-prior_seconds,'candidate_changes':False,'additional_smoke_calls':0}))
