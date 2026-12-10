# LoRA RFT training (w4a16 base, r32/a64, 2 epochs) + adapter serving probe. One cell; run once on an 80 GB GPU
# runtime (H100 80GB or A100 80GB; smaller GPUs are refused before anything is downloaded). Needs the Colab secret
# KAGGLE_API_TOKEN with notebook access. Results: private dataset raydestar/gemma-lora-rft-adapters-20261017. Estimated A100 ~11 h (~75 units).
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-lora-rft-train-20261017','-f','launch.py','-p','/content','-q','--force'],check=True)
source=Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='1bb13fdd830a023e680fd60b92ed7846d6caa918623edd7e4c4654a16d6ecdde','Launch changed; stop before spending GPU time.'
exec(compile(source,'/content/launch.py','exec'))
