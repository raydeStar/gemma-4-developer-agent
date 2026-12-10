# Run once after the 25-task CPU gate passes and A100 resource rate is checked.
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-day-20261014','-f','launch.py','-p','/content','-q'],check=True)
source=Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='3c7cf63348afe0220558903848f20c3dfdd5b0f9a64e66ccda796b36456e43d6','Launch changed; stop before spending GPU time.'
exec(compile(source,'/content/launch.py','exec'))
