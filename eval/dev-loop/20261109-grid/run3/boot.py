# Run once after the 25-task CPU gate passes and A100 resource rate is checked.
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-day-20261014','-f','launch.py','-p','/content','-q'],check=True)
source=Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='9eb7c6ef86c739a81f7fd2e98033f9d1c7cbc7c10b4b7e3bea002d707f979fae','Launch changed; stop before spending GPU time.'
exec(compile(source,'/content/launch.py','exec'))
