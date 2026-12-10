"""Prepare both full-panel choices from frozen initial bytes; neither is launched or uploaded."""
import hashlib
import json
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'gpu-dataset'


def main():
    q=json.loads((SOURCE/'queue.json').read_text())
    for candidate in ('v5a-guardplus','v5b-g4edit'):
        dest=HERE/('full54-'+candidate)/'dataset'
        dest.mkdir(parents=True,exist_ok=False)
        other='v5b-g4edit' if candidate=='v5a-guardplus' else 'v5a-guardplus'
        for p in SOURCE.iterdir():
            if p.name not in ('queue.json','bench_config.json','launch.py','members.json') and not p.name.startswith(other+'__'):
                shutil.copy2(p,dest/p.name)
        config=dict(q['configs']['sanity12'],tasks=q['full54_tasks'],bundles=['v4-editguard',candidate],
                    max_bench_minutes=490,note='Full54 contemporaneous paired development comparison. Frozen initial bundle bytes; 2 streams. Requires reviewed clean sanity result. No automatic retries or promotion.')
        (dest/'bench_config.json').write_text(json.dumps(config,indent=2))
        full={'phases':['full54'],'configs':{'full54':config},'full54_tasks':q['full54_tasks'],
              'execution_cap_minutes':520,'hard_cap_minutes':530,'max_rate_cu_h':6.8,
              'state':'PREPARED_ONLY_AWAITING_SANITY_SELECTION'}
        (dest/'queue.json').write_text(json.dumps(full,indent=2))
        launch=(SOURCE/'launch.py').read_text()
        launch=launch.replace("LABEL='structural-initial-20261014'",f"LABEL='structural-full54-{candidate}-20261014'")
        launch=launch.replace('430*60','530*60').replace('420*60','520*60')
        launch=launch.replace("queue['execution_cap_minutes']==420 and queue['hard_cap_minutes']==430", "queue['execution_cap_minutes']==520 and queue['hard_cap_minutes']==530")
        launch=launch.replace('One owner-directed GPU queue: restored baseline, then structural sanity screen.', 'One owner-directed full54 paired development comparison after reviewed sanity selection.')
        launch=launch.replace('Initial queue ended; releasing GPU. Full54 awaits reviewed sanity results.', 'Full54 ended; releasing GPU. LoRA stays gated on the complete development readout.')
        (dest/'launch.py').write_text(launch)
        for p in dest.glob('*.py'):compile(p.read_text(),str(p),'exec')
        members={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.iterdir() if p.name not in ('members.json','dataset-metadata.json')}
        (dest/'members.json').write_text(json.dumps(members,indent=2))
        boot=(HERE/'gpu_boot.py').read_text()
        old=hashlib.sha256((SOURCE/'launch.py').read_bytes()).hexdigest()
        boot=boot.replace(old,hashlib.sha256((dest/'launch.py').read_bytes()).hexdigest())
        assert old not in boot
        (dest.parent/'boot.py').write_text(boot)
        for name in ('v4-editguard',candidate):
            before={p.name:p.read_bytes() for p in SOURCE.glob(name+'__*')}
            after={p.name:p.read_bytes() for p in dest.glob(name+'__*')}
            assert before==after
        print(candidate,': prepared 54 pairs with unchanged frozen bundles; <=60.3 CU at 6.8 CU/h including reserve; not uploaded/launched')

if __name__=='__main__':main()
