import hashlib, os, subprocess, sys
from pathlib import Path
from google.colab import userdata
for name in ('KAGGLE_API_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY'):
    try:
        value = userdata.get(name)
        if value: os.environ[name] = value
    except Exception:
        pass
assert os.environ.get('KAGGLE_API_TOKEN') or os.environ.get('KAGGLE_KEY'), 'Existing Kaggle Colab Secret unavailable'
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'kaggle'], check=True)
subprocess.run(['kaggle', 'datasets', 'download', 'raydestar/gemma-day-20261013', '-f', 'launch.py', '-p', '/content', '-q'], check=True)
source = Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest() == '92cd24293fd05a01812dd66db4f432a275092f92c0e12fbb73132ba5320b71c6'
exec(compile(source, '/content/launch.py', 'exec'))
