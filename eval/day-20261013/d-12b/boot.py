import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
for name in ('KAGGLE_API_TOKEN','KAGGLE_USERNAME','KAGGLE_KEY'):
    try:
        value=userdata.get(name)
        if value:os.environ[name]=value
    except Exception:pass
assert os.environ.get('KAGGLE_API_TOKEN') or os.environ.get('KAGGLE_KEY'),'Kaggle Secret unavailable'
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-day-20261013','-f','launch.py','-p','/content','-q'],check=True)
source=Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='51cd3831215b506415cea65c9846199cb7c1e7ca2d056ff2f2482f7253703b74','Launch bytes changed'
exec(compile(source,'/content/launch.py','exec'))
