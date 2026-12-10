# Run once on an A100 runtime after the pool CPU control passes. Generation only; no promotion.
# Split option: BUNDLES=None runs both staged bundles, as before. ['v5l-b'] runs only attempt B while the Kaggle
# 4xL4 kernel (eval/lora-rft-20261016/kaggle-kernel) runs ['v5l-a']. GROUP_PARALLEL=None keeps the staged 3; with a
# single bundle, 6 keeps this A100 at the 6 streams that time_scale 1.6 was set for.
BUNDLES=None
GROUP_PARALLEL=None
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-lora-rft-20261016','-f','launch.py','-p','/content','-q'],check=True)
source=Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='23ac3d01593bb4ba89496b565bf10c1a381b45f514876a93c0d50667fb650b58','Launch changed; stop before spending GPU time.'
if BUNDLES or GROUP_PARALLEL:
    staged=['v5l-a','v5l-b']
    chosen=list(BUNDLES or staged)
    assert chosen and set(chosen)<=set(staged) and len(set(chosen))==len(chosen),chosen
    over={'bundles':[b for b in staged if b in chosen]}
    if GROUP_PARALLEL:over['group_parallel']=int(GROUP_PARALLEL)
    text=source.decode()
    for old,new in (("LABEL='lora-rft-generation-v5l-x2-20261016'","LABEL='lora-rft-generation-"+'-'.join(over['bundles'])+"-colab-20261016'"),
                    ("config=queue['configs'][phase]","config={**queue['configs'][phase],**"+repr(over)+"}")):
        assert text.count(old)==1,old
        text=text.replace(old,new)
    source=text.encode()
    print('Split launch:',over,flush=True)
exec(compile(source,'/content/launch.py','exec'))
