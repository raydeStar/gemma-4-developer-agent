"""Freeze the proven activation candidate and the unchanged original paired schedule."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
PRIOR = ROOT / 'eval/dev-loop/20261022-1102-body-relaunch'
PROOF = ROOT / 'eval/dev-loop/20261022-1250-locator-activation'


def save(name, value):
    with (OUT / name).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    for name in ['episode.py','strict_proxy.py','local_stage.py','readout.py','owned_watchdog.py','freeze.py','panel_preflight.py','test_gates.py']:
        shutil.copyfile(PRIOR / name, OUT / name)
    source = (PRIOR / 'prepare.py').read_text()
    source = source[:source.index('\ndef build():')]
    source = source.replace("CAND = ROOT / 'submissions/v2-locator-bodies-20261022'", "CAND = ROOT / 'submissions/v2-locator-activation-20261022'")
    (OUT / 'prepare.py').write_text(source, encoding='utf-8', newline='\n')
    from prepare import eligibility, members, BASE, CAND
    proof = json.loads((PROOF / 'synthetic-readout.json').read_text())
    frozen = json.loads((PROOF / 'plan.json').read_text())
    prior_resource = json.loads((PROOF / 'adjudication.json').read_text())
    assert proof['activation_proven_on_synthetic']
    assert members(CAND) == frozen['new_members']
    assert members(BASE) == frozen['unchanged_baseline']
    eligibility()
    save('candidate-build-v2.json', {'baseline':members(BASE), 'candidate':members(CAND), 'candidate_path':CAND.relative_to(ROOT).as_posix(),
         'synthetic_proof':PROOF.relative_to(ROOT).as_posix(), 'synthetic_proof_sha256':sha(PROOF/'synthetic-readout.json')})
    save('authorization.json', {'at_utc':datetime.now(timezone.utc).isoformat(),
         'owner_request':'Freeze activation-fixed candidate; original four-task paired local GPU screen; repeat only if gates pass; today limits; Vertex off.',
         'authorized_relaunches':1, 'prior_path':PROOF.relative_to(ROOT).as_posix(),
         'prior_local_gpu_seconds':prior_resource['local_gpu_seconds_today'],
         'remaining_local_gpu_seconds':14400-prior_resource['local_gpu_seconds_today'],
         'vertex_allocation_usd':0, 'additional_api_allocation_usd':0,
         'screen_deadline_utc':'2026-10-22T21:00:00Z', 'repeat_deadline_utc':'2026-10-23T00:00:00Z',
         'max_tool_calls':28, 'task_minutes':8, 'concurrency':1, 'automatic_retries':False,
         'further_relaunches':False, 'candidate_changes':False, 'full_panel_reserve_seconds':8*900})
    launcher = (PROOF / 'local_launch.py').read_text()
    insertion = "    # Exercise the real WSL metadata and dependency path before touching the GPU."
    launcher = launcher.replace(insertion, "    deadline=datetime.fromisoformat(authorization['screen_deadline_utc'].replace('Z','+00:00')).timestamp()\n    assert time.time()+authorization['full_panel_reserve_seconds']+120<=deadline,'Full screen does not fit the authorized cutoff; GPU stays off'\n" + insertion)
    (OUT / 'local_launch.py').write_text(launcher, encoding='utf-8', newline='\n')
    driver = (PRIOR / 'local_driver.py').read_text()
    a = driver.index("    smoke=json.loads(")
    b = driver.index("    plan=build('local',runtime)")
    driver = driver[:a] + '''    smoke=json.loads((prior/'synthetic-readout.json').read_text())
    assert smoke['activation_proven_on_synthetic']
    original=json.loads((prior/'local-runtime.json').read_text())
    assert runtime['files']==original['files'] and runtime['command']==original['command']
    before=json.loads((prior/'local-serving-observation.json').read_text())
    assert runtime['serving_observation']['props']['default_generation_settings']==before['props']['default_generation_settings']
    save(OUT/'reused-smoke.json',{'source':str(prior/'synthetic-readout.json'),'sha256':sha(prior/'synthetic-readout.json'),'new_smoke_calls':0,'locator_adoption_proven':True})
''' + driver[b:]
    driver = driver.replace("'/tmp/body-agent-relaunch-20261022/'", "'/tmp/activation-screen-20261022/'")
    driver = driver.replace("[('screen',datetime(2026,10,22,21,0,tzinfo=timezone.utc).timestamp()),('repeat',datetime(2026,10,23,0,0,tzinfo=timezone.utc).timestamp())]", "[(s,datetime.fromisoformat(authorization[s+'_deadline_utc'].replace('Z','+00:00')).timestamp()) for s in ['screen','repeat']]")
    driver = driver.replace('if time.time()+8*900>deadline:', "if time.time()+authorization['full_panel_reserve_seconds']>deadline:")
    driver = driver.replace("for name,digest in plan['code'].items():assert sha(OUT/name)==digest", "for name,digest in {**plan['code'],**plan['execution_driver']}.items():assert sha(OUT/name)==digest")
    (OUT / 'local_driver.py').write_text(driver, encoding='utf-8', newline='\n')
    save('source-binding.json', {n:sha(OUT/n) for n in ['prepare.py','freeze.py','episode.py','strict_proxy.py','readout.py','local_stage.py','local_driver.py','local_launch.py','panel_preflight.py','owned_watchdog.py']})
    print('Candidate bytes, exposed-task eligibility, schedule and gates frozen. The GPU remains asleep.')


if __name__ == '__main__':
    main()
