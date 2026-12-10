# LoRA RFT training (w4a16 base, r32/a64, 2 epochs) + adapter serving probe. One cell; run once on an 80 GB GPU
# runtime (H100 80GB or A100 80GB; smaller GPUs are refused before anything is downloaded). Needs the Colab secret
# KAGGLE_API_TOKEN with notebook access. Results: private dataset raydestar/gemma-lora-rft-adapters-v2-20261021. Estimated A100 ~11 h (~75 units).
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-lora-rft-train-v2-20261021','-f','launch.py','-p','/content','-q','--force'],check=True)
source=Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='d585f382f93dee0b0bb0902516c6854889f4f5c08dd1d8d0b9171411a77b7a6f','Launch changed; stop before spending GPU time.'
exec(compile(source,'/content/launch.py','exec'))
