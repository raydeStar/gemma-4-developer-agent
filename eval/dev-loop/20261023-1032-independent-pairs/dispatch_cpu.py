"""Use existing per-task Python dependencies; isolated source trees, two CPU processes maximum."""
import concurrent.futures,json,subprocess,sys
from prepare_sources import OUT

def wsl(path):return '/mnt/c/'+str(path.resolve())[3:].replace('\\','/')
def one(task,version):
    executable=(f'/home/raydestar/gemma4-onpolicy-public-20261013/envs/flask/bin/python' if task=='flask_4575' else f'/home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/{task}/bin/python')
    cmd=['wsl.exe','-d','Ubuntu-22.04','--exec','env','CUDA_VISIBLE_DEVICES=','PYTHONDONTWRITEBYTECODE=1','PYTHONNOUSERSITE=1','OMP_NUM_THREADS=2','OPENBLAS_NUM_THREADS=2',executable,wsl(OUT/'probe_cpu.py'),task,version]
    proc=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
    print(task,version,'exit',proc.returncode,proc.stdout[-2500:],proc.stderr[-1000:],flush=True)
    return proc.returncode
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(lambda pair:one(*pair),[(t,v) for t in sys.argv[1:] for v in ['a','b']]))
sys.exit(1 if any(results) else 0)
