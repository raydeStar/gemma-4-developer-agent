# Run once on a CPU Colab runtime (KAGGLE_API_TOKEN secret with notebook access). No model, no GPU.
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-lora-rft-20261016','-f','control_launch.py','-p','/content','-q'],check=True)
source=Path('/content/control_launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='1fb92b2222f440f0e17a4ce0244e62fbbe5f09edf9eb1a2c7a325bad2f6db435','Control launch changed'
exec(compile(source,'/content/control_launch.py','exec'))
