"""Per-file evidence fetch (whole-dataset download 404s): key files + every summary.json, all pages listed."""
import re, subprocess, sys
from pathlib import Path
K = str(Path(__file__).resolve().parents[3] / '.venv-kaggle/Scripts/kaggle.exe')
slug, dest = sys.argv[1], Path(sys.argv[2])
names, token = [], None
while True:
    cmd = [K, 'datasets', 'files', slug, '--page-size', '200'] + (['--page-token', token] if token else [])
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    names += re.findall(r'^(evidence/\S+)', out, re.M)
    m = re.search(r'Next Page Token = (\S+)', out)
    if not m: break
    token = m.group(1)
want = [n for n in names if n.endswith(('summary.json', 'error.txt', 'run-status.json', 'structural-full54.log', 'full54-config.json'))]
print(len(names), 'files listed;', len(want), 'to fetch', flush=True)
for n in want:
    target = dest / Path(n).parent
    target.mkdir(parents=True, exist_ok=True)
    subprocess.run([K, 'datasets', 'download', slug, '-f', n, '-p', str(target), '-q'], capture_output=True, text=True)
print('fetched', sum(1 for p in dest.rglob('*') if p.is_file()))
