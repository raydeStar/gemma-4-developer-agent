"""Bind one user-authorized synthetic repeat; no model service starts here."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
OLD=ROOT/'eval/dev-loop/20261022-1728-retained-loader-fix'
ORIGINAL=ROOT/'eval/dev-loop/20261022-1625-actual-compaction'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, obj):
    with (OUT/name).open('x',encoding='utf-8') as f:
        json.dump(obj,f,indent=2)


def main():
    binding={}
    names=['common.py','episode.py','long_proxy.py','strict_proxy.py','diagnostic.py','owned_watchdog.py',
           'plan.json','fixture/files.json','fixture/task.json','fixture/toy.tgz']
    for name in names:
        source=ORIGINAL/name
        target=OUT/name
        target.parent.mkdir(parents=True,exist_ok=True)
        assert not target.exists()
        shutil.copyfile(source,target)
        binding[name]={'source':source.relative_to(ROOT).as_posix(),'sha256':sha(source)}
    shutil.copyfile(OLD/'loader-cpu-checks.json',OUT/'loader-cpu-checks.json')
    binding['loader-cpu-checks.json']={'source':(OLD/'loader-cpu-checks.json').relative_to(ROOT).as_posix(),'sha256':sha(OLD/'loader-cpu-checks.json')}
    save('source-binding.json',binding)
    prior=json.loads((OLD/'completion.json').read_text())
    save('continuation.json',{
        'created_utc':datetime.now(timezone.utc).isoformat(),
        'authority':'User explicitly authorized one repeat of the frozen synthetic pair with repaired loader and Unreal paused; Vertex off and full panel parked.',
        'schedule':['compacted','retained'],'repeat_index':1,'distinct_synthetic_tasks':1,
        'max_server_launches':1,'max_agent_episodes':2,'retries':0,
        'allocation_seconds':1500,'daily_gpu_limit_seconds':14400,
        'prior_gpu_seconds_today':prior['owned_gpu_minutes_today']*60,
        'no_inference_after_utc':'2026-10-23T03:30:00+00:00',
        'max_physical_requests_per_arm':12,'max_tool_calls_per_arm':28,'max_agent_seconds_per_arm':480,
        'fix_flags':['--tensor-split','1','-lv','4'],'vertex_usd':0,'api_usd':0,'full_panel_parked':True,
        'frozen_episode_source':'eval/dev-loop/20261022-1625-actual-compaction',
        'repaired_backend_source':'eval/dev-loop/20261022-1728-retained-loader-fix',
        'dispatch_rule':'Run each predeclared condition once in original compacted-then-retained order. An expected local physical-request-cap finalization error is retained and does not prevent the other separately scheduled condition on a healthy server. Stop before the next arm on unknown infrastructure/transport failure, Unreal activity, missing accounting, or insufficient release margin. Never retry either condition.',
        'execution_changes':'New dated dispatch and read-only CPU/resource checks only; episode, proxy, fixture, bundle, generation, compaction and per-arm limits byte-identical. Same repaired loader flags for both arms.',
        'decision_rule':'Report all four historical/repeat rows. Original exact failure-chain and recovery gates unchanged. Separately assess whether the no-edit loop recurs with compaction and retained recovery repeats. One repeated synthetic task is not two independent tasks or broad validation.',
        'comparison_limitations':['Fixed order and no controlled seed','Earlier retained run had brief Unreal overlap','Earlier compacted run preceded loader workaround','Prompt-cache reuse can differ between cold and warm server sessions; no speed attribution']})
    launch=(OLD/'launch.py').read_text(encoding='utf-8')
    launch=launch.replace('One 15-minute owned allocation','One 25-minute owned allocation')
    launch=launch.replace("wsl(OUT / 'refresh_gate.py')","wsl(OUT / 'preflight.py')")
    launch=launch.replace('one frozen retained-source control; no full panel','one frozen synthetic pair repeat; no full panel')
    launch=launch.replace('Frozen retained-source control started. One missing witness, no new suspects.','Frozen synthetic pair repeat started. Two conditions, no moving goalposts.')
    launch=launch.replace("wsl(OUT / 'run_retained.py')","wsl(OUT / 'run_pair.py')")
    (OUT/'launch.py').write_text(launch,encoding='utf-8')
    freeze={p.relative_to(ROOT).as_posix():sha(p) for p in OUT.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    freeze['tools/trace_edit_detector.py']=sha(ROOT/'tools/trace_edit_detector.py')
    save('code-freeze.json',freeze)
    print('One repeated pair frozen; the denominator remains politely small.')


if __name__=='__main__': main()
