# Attempt a of the v2 RFT generation (lora-rft-v2gen-a-vertex-20261020). Vertex runs this launcher via
# run_bench_vertex.py --launch-file launch_a.py; this cell is the Colab A100 equivalent. Generation only.
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-lora-rft-v2gen-20261020','-f','launch_a.py','-p','/content','-q'],check=True)
source=Path('/content/launch_a.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='5cb025d331c587c07c2b51e07cddbaee659e4700c874f473f47bb00dee6b48da','Launch changed; stop before spending GPU time.'
exec(compile(source,'/content/launch_a.py','exec'))
