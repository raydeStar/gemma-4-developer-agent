"""Prepare the unchanged protocol and separately versioned 64-call runner on CPU."""
import re
import shutil
from prepare_sources import OUT,PRIOR,load,save

assert not (OUT/'freeze.json').exists()
for name in ['protocol.py','owned_watchdog.py','host_resource.py','backend-files.json']:
    shutil.copyfile(PRIOR/name,OUT/name)
for name in ['run.py','audit_run.py','make_blind_review.py']:
    code=(PRIOR/name).read_text(encoding='utf-8')
    code=re.sub(r'\b32\b','64',code).replace('32_attempts_no_retries','64_attempts_no_retries').replace('Sixteen reviews','Thirty-two reviews')
    if name=='run.py':
        code=code.replace("'prior_owned_seconds_today':0","'prior_owned_seconds_today':358.16")
        code=code.replace('User requested 64-call diagnostic and paused Unreal for GPU use.','User authorized CPU certification then 64 calls; launch requires owner GPU-ready message recorded separately.')
        code=code.replace("assert not (OUT/'allocation-consumed.json').exists()", "assert load(OUT/'gpu-owner-ready.json')['ready'] is True\n    assert not (OUT/'allocation-consumed.json').exists()")
    if name=='make_blind_review.py':
        code=code.replace('import random','import random\nimport shutil')
        code=code.replace('blind=[];mapping=[]',"blind=[];mapping=[]\n    (OUT/'judgment-contexts').mkdir()")
        code=code.replace("name=f'J{n:02d}'", "name=f'J{n:02d}'\n        shutil.copyfile(OUT/'packets'/row['packet']/'context.txt',OUT/'judgment-contexts'/f'{name}.txt')")
    (OUT/name).write_text(code,encoding='utf-8')
print('Runner prepared: one allocation, 64 physical attempts, no retries. No GPU touched.')
