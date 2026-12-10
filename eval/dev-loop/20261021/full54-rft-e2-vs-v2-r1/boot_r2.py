# Run once after the 25-task CPU gate passes and A100 resource rate is checked.
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-day-20261014','-f','launch_r2.py','-p','/content','-q'],check=True)
source=Path('/content/launch_r2.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='632e081cf31bfa1a682ad001cfb54781826c12421eff6257d2caf953df6093f6','Launch changed; stop before spending GPU time.'
exec(compile(source,'/content/launch_r2.py','exec'))
