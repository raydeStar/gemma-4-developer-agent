"""CPU-only host-check repair. No launch is authorized by this preparation."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
OLD=ROOT/'eval/dev-loop/20261022-1802-synthetic-pair-repeat'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name,obj):
    with (OUT/name).open('x',encoding='utf-8') as f:
        json.dump(obj,f,indent=2)


def main():
    binding=json.loads((OLD/'source-binding.json').read_text())
    for name,record in binding.items():
        dest=OUT/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/record['source'],dest)
        assert sha(dest)==record['sha256']
    save('source-binding.json',binding)
    plan=json.loads((OLD/'continuation.json').read_text())
    closeout=json.loads((OLD/'local-closeout.json').read_text())
    plan.update(created_utc=datetime.now(timezone.utc).isoformat(),
        authority='PREPARED ONLY. The user-authorized pair has not begun; an explicit server relaunch is still required under the no-auto-relaunch rule.',
        prior_gpu_seconds_today=plan['prior_gpu_seconds_today']+closeout['owned_gpu_seconds'],
        host_guard_repair='Windows task inventory runs in the Windows launcher. WSL validates its fresh JSON snapshot without invoking a Windows executable.',
        launch_permission='PENDING_EXPLICIT_USER_RELAUNCH')
    save('continuation.json',plan)
    run=(OLD/'run_pair.py').read_text(encoding='utf-8')
    run=run.replace('from diagnostic import Counter, run_one','from diagnostic import Counter, run_one\nfrom host_resource import validate_snapshot')
    start=run.index("    tasks=subprocess.check_output(")
    end=run.index("    url=upstream",start)
    run=run[:start]+"    host=load(OUT/'host-resource.json')\n    validate_snapshot(host)\n"+run[end:]
    (OUT/'run_pair.py').write_text(run,encoding='utf-8')
    launch=(OLD/'launch.py').read_text(encoding='utf-8')
    launch=launch.replace('from common import OUT, ROOT, PRIOR, load, save, sha','from common import OUT, ROOT, PRIOR, load, save, sha\nfrom host_resource import start_monitor')
    launch=launch.replace("plan = load(OUT / 'continuation.json')", "plan = load(OUT / 'continuation.json')\n    assert (OUT / 'relaunch-authorization.json').exists(), 'Explicit relaunch authorization is pending'")
    launch=launch.replace('server = driver = None','server = driver = None\n    monitor_stop = monitor_thread = None')
    launch=launch.replace("    try:\n        server = subprocess.Popen", "    try:\n        monitor_stop, monitor_thread = start_monitor(OUT)\n        server = subprocess.Popen")
    launch=launch.replace("        log.close()", "        if monitor_stop is not None:\n            monitor_stop.set()\n            monitor_thread.join(timeout=6)\n        log.close()")
    (OUT/'launch.py').write_text(launch,encoding='utf-8')
    preflight=(OLD/'preflight.py').read_text(encoding='utf-8')
    preflight=preflight.replace('from run_pair import can_continue','from run_pair import can_continue\nfrom host_resource import validate_snapshot\nimport time')
    marker="    receipt={'ready':True"
    at=preflight.index(marker)
    extra="""    host_tests={}
    now=time.time()
    for label,snapshot,expected in [
        ('fresh_clear',{'at':now,'status':'ok','unreal_active':False},True),
        ('active_rejected',{'at':now,'status':'ok','unreal_active':True},False),
        ('stale_rejected',{'at':now-20,'status':'ok','unreal_active':False},False),
        ('future_rejected',{'at':now+20,'status':'ok','unreal_active':False},False),
        ('unknown_rejected',{'at':now,'status':'ok','unreal_active':None},False),
        ('inventory_error_rejected',{'at':now,'status':'error','unreal_active':False},False),
    ]:
        try:
            validate_snapshot(snapshot,now)
            accepted=True
        except AssertionError:
            accepted=False
        host_tests[label]=accepted==expected
    assert all(host_tests.values()),host_tests
    probe=load(OUT/'cpu-host-probe.json')
    assert probe['status']=='ok' and probe['unreal_active'] is False
"""
    preflight=preflight[:at]+extra+preflight[at:]
    preflight=preflight.replace("'dispatch_checks':checks,", "'dispatch_checks':checks,'host_guard_checks':host_tests,'native_windows_probe_read_by_wsl':True,")
    preflight=preflight.replace("save(OUT/'startup-preflight.json',receipt)", "target=OUT/'startup-preflight.json'\n    if target.exists():\n        assert load(target)==receipt\n        save(OUT/f'cpu-refresh-{time.time_ns()}.json',receipt)\n    else:\n        save(target,receipt)")
    (OUT/'preflight.py').write_text(preflight,encoding='utf-8')
    freeze={p.relative_to(ROOT).as_posix():sha(p) for p in OUT.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    freeze['tools/trace_edit_detector.py']=sha(ROOT/'tools/trace_edit_detector.py')
    save('code-freeze.json',freeze)
    print('Host check repaired; GPU launch remains locked pending explicit authorization.')


if __name__=='__main__': main()
