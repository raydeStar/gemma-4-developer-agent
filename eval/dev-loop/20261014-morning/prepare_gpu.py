"""Prepare today's current-code GPU queue without starting compute or uploading."""
import ast
import collections
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
STAGE=HERE/'gpu-dataset'
SLUG='raydestar/gemma-day-20261014'
BASE='v4-editguard'
ARMS=['v5a-guardplus','v5b-g4edit']

def main():
    STAGE.mkdir(exist_ok=False)
    tasks=json.loads((ROOT/'eval/day-20261013/d-12b/plan.json').read_text())['config']['tasks']
    manifest=json.loads((ROOT/'eval/heldout/manifest.json').read_text())
    eligible={r['instance_id'] for r in manifest['instances'] if r['status']=='kept'}
    excluded=set(json.loads((ROOT/'experiments/process-v1/policy.json').read_text())['excluded_task_ids'])
    assert len(tasks)==len(set(tasks))==54 and set(tasks)==eligible and not (set(tasks)&excluded)
    seen=collections.Counter(); sanity=[]
    for task in tasks:
        repo=task.split('_')[0]
        if seen[repo]<3: sanity.append(task);seen[repo]+=1
    restore=[t for t in tasks if t.startswith(('marshmallow_','sqlfluff_'))]
    assert len(restore)==21 and len(sanity)==12 and set(seen.values())=={3}
    common={'mode':'bench','task_source':'heldout','bench_dataset':SLUG,'heldout_work':'/content/heldout-runtime',
            'concurrency':2,'task_parallel':1,'time_scale':1.0,
            'model_handle':'google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2'}
    configs={
      'restore21':dict(common,tasks=restore,bundles=[BASE],max_bench_minutes=240,
        note='Today fixed v4-editguard restores 21 previously unscoreable rows. Separate from old-version evidence; not a new full paired comparison.'),
      'sanity12':dict(common,tasks=sanity,bundles=ARMS,max_bench_minutes=140,
        note='12 exposed development tasks, three per repository. More solves, fewer timeouts, lower measured wall; exact tie favors v5a. No promotion.'),
    }
    (STAGE/'queue.json').write_text(json.dumps({'phases':list(configs),'configs':configs,'full54_tasks':tasks,
       'execution_cap_minutes':420,'hard_cap_minutes':430,'max_rate_cu_h':6.8,
       'purpose':'Owner PLAN_2026-10-14 steps 2-3; no automatic task retries. Full54 selection follows reviewed sanity results.'},indent=2))
    (STAGE/'bench_config.json').write_text(json.dumps(configs['restore21'],indent=2))
    for name in ('bench_main_gemma.py','bench_heldout.py','bench_entry_gemma.py','kaggle_image_overrides.txt'):
        shutil.copy2(ROOT/'dev/kaggle-bench/dataset'/name,STAGE/name)
    for arm in [BASE,*ARMS]:
        folder=ROOT/'submissions'/arm
        for path in folder.rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix in ('.py','.yaml','.md'):
                if path.suffix=='.py':compile(path.read_text(encoding='utf-8-sig'),str(path),'exec')
                shutil.copy2(path,STAGE/(arm+'__'+path.relative_to(folder).as_posix().replace('/','-SLASH-')))
    # Reuse the corrected downloader and pinned install routines as reviewed source,
    # with today's current bench and bundles. Historical launch files remain untouched.
    download=(HERE/'launcher-reference/stage_1.py').read_text()
    download=download[:download.index('\n!du -sh')]
    download=download.replace("for k in ('KAGGLE_API_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY'):","for k in ():")
    (STAGE/'setup_download.py').write_text(download)
    install=(HERE/'launcher-reference/stage_2.py').read_text().replace(
      "print('Same-day control runtime identity matched. 12B load remains to be tested.',flush=True)",
      "print('Pinned scorer packages and sources matched; 31B structural queue prepared.',flush=True)")
    (STAGE/'setup_install.py').write_text(install)
    run_tree=ast.parse((HERE/'launcher-reference/stage_3.py').read_text().split('\n!grep')[0])
    wrapper=ast.literal_eval(run_tree.body[0].value.args[0])
    (STAGE/'run_bench.py').write_text(wrapper)
    for path in STAGE.glob('*.py'):compile(path.read_text(encoding='utf-8-sig'),str(path),'exec')
    (STAGE/'dataset-metadata.json').write_text(json.dumps({'title':'Gemma day 20261014','id':SLUG,
        'licenses':[{'name':'other'}],'isPrivate':True},indent=2))
    print(json.dumps({'prepared_only':True,'restore':len(restore),'sanity':len(sanity),'bundles':[BASE,*ARMS],
                      'maximum_initial_queue_cu_at_6_8_per_h':round(432*6.8/60,2)}))

if __name__=='__main__':main()
