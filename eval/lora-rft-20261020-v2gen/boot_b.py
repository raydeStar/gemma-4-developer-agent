# Attempt b of the v2 RFT generation (lora-rft-v2gen-b-vertex-20261020). Vertex runs this launcher via
# run_bench_vertex.py --launch-file launch_b.py; this cell is the Colab A100 equivalent. Generation only.
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-lora-rft-v2gen-20261020','-f','launch_b.py','-p','/content','-q'],check=True)
source=Path('/content/launch_b.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='173cb3328395ae11e680e811fab96455212951e82484300c54470fd08595ee56','Launch changed; stop before spending GPU time.'
exec(compile(source,'/content/launch_b.py','exec'))
