# Run once after the 25-task CPU gate passes and A100 resource rate is checked.
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-day-20261014','-f','launch.py','-p','/content','-q'],check=True)
source=Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='66f02952718c3da4fea88b961e28243f353597a28a3ad9aec6880ce2eaf7054b','Launch changed; stop before spending GPU time.'
exec(compile(source,'/content/launch.py','exec'))
