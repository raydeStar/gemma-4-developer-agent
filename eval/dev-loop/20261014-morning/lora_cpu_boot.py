# Run once in a separate CPU Colab runtime. No inference or training.
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-lora-cpu-launch-20261014','-f','lora_cpu_launch.py','-p','/content','-q'],check=True)
source=Path('/content/lora_cpu_launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='5fb8d03004b4aa56acdaf2d0a4e9195b5b4df937d80e4c9a55225f46809b43e7','CPU launch bytes changed'
exec(compile(source,'/content/lora_cpu_launch.py','exec'))
