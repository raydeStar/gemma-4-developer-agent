"""Read exact Linux process identity; never signals any process."""
import json
import pathlib
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
owner = json.loads((HERE / 'cpu-relay/worker-owner.json').read_text(encoding='utf-8'))
code = '''import json,pathlib,sys
o=json.loads(sys.argv[1]);p=pathlib.Path('/proc')/str(o['pid'])
exists=p.exists()
ticks=(p/'stat').read_text().split(')',1)[1].split()[19] if exists else None
print(json.dumps({'pid':o['pid'],'recorded_start_ticks':o['start_ticks'],
 'current_start_ticks':ticks,'owned_relay_remaining':exists and ticks==o['start_ticks']}))
'''
result = subprocess.run(['wsl.exe', '-d', 'Ubuntu-22.04', '--exec',
    '/home/raydestar/gemma4-recon/.venv-harness/bin/python', '-c', code, json.dumps(owner)],
    capture_output=True, text=True, check=True, timeout=15)
verified = json.loads(result.stdout)
assert not verified['owned_relay_remaining'], 'OWNED_CPU_RELAY_REMAINS'
with (HERE / 'cpu-cleanup-verification.json').open('x', encoding='utf-8') as f:
    json.dump(verified, f, indent=2)
print(json.dumps(verified))
