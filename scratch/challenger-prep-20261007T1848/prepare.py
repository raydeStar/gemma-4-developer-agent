"""CPU artifact preparation only. No inference, services, graders or network."""
import ast
import copy
import datetime as dt
import difflib
import hashlib
import json
from pathlib import Path
import zipfile

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / 'runs/measurement-unblock-20261007T1724'
BASE = ROOT / 'runs/kaggle-neutral-package-20260926T115010522469Z/submission.zip'
GROUNDED = ROOT / 'runs/kaggle-grounded-repro-package-20260928T032745967177Z/submission.zip'
PIN_ROOT = Path(r'C:\Users\Ayric\Documents\Codex\2026-10-06\task\ctproxy-runtime-2026-10-06')
NAME = 'reproducer-fidelity-v1'
ADDITION = ('For any reproduction you choose to write, preserve the issue-relevant triggering input '
            'and assert the expected behavior when checking the repair; a zero exit code or success '
            'message alone is insufficient.')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(name, value):
    with (HERE / name).open('x', encoding='utf-8', newline='\n') as f:
        json.dump(value, f, indent=2)
        f.write('\n')


def members(path, expected):
    assert sha(path.read_bytes()) == expected
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in ('agent.yaml', 'eval_config.yaml')}


def main():
    baseline = members(BASE, '85cde36a9e8f5f7d11f71e91c1bec09f43860621895893682754608c6710145d')
    grounded = members(GROUNDED, 'aa52794b7cdf76ef7296b0f5b7a2b5c106953ea3e4add296e2aa219b14e321cb')
    base_cfg = yaml.safe_load(baseline['agent.yaml'])
    grounded_cfg = yaml.safe_load(grounded['agent.yaml'])
    assert baseline['eval_config.yaml'] == grounded['eval_config.yaml']
    assert {k:v for k,v in base_cfg.items() if k != 'instruction'} == {k:v for k,v in grounded_cfg.items() if k != 'instruction'}
    text = baseline['agent.yaml'].decode()
    old_line = 'instruction: ' + base_cfg['instruction']
    assert text.count(old_line) == 1
    candidate = dict(baseline)
    candidate['agent.yaml'] = text.replace(old_line, old_line + ' ' + ADDITION, 1).encode()
    parsed = yaml.safe_load(candidate['agent.yaml'])
    changed = [k for k in set(parsed)|set(base_cfg) if parsed.get(k) != base_cfg.get(k)]
    assert changed == ['instruction']
    assert candidate['eval_config.yaml'] == baseline['eval_config.yaml']
    target = HERE / NAME
    target.mkdir(exist_ok=False)
    for name, data in candidate.items():
        (target / name).write_bytes(data)
    with zipfile.ZipFile(target/'submission.zip', 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in candidate.items():
            info = zipfile.ZipInfo(name, (2026,10,7,0,0,0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    for name, agent in [('grounded-exact.diff', grounded['agent.yaml']), ('candidate-exact.diff', candidate['agent.yaml'])]:
        (HERE/name).write_text(''.join(difflib.unified_diff(text.splitlines(True),agent.decode().splitlines(True),fromfile='B00/agent.yaml',tofile=name)),encoding='utf-8')
    budget = yaml.safe_load(baseline['eval_config.yaml'])['evaluation']
    save('candidate-identity.json', {
        'candidate':NAME,'changed_fields':changed,'instruction_added':ADDITION,
        'archive_sha256':sha((target/'submission.zip').read_bytes()),
        'member_sha256':{k:sha(v) for k,v in candidate.items()},
        'baseline_archive_sha256':sha(BASE.read_bytes()),
        'baseline_member_sha256':{k:sha(v) for k,v in baseline.items()},
        'historical_grounded_member_sha256':{k:sha(v) for k,v in grounded.items()},
        'evaluation':budget,'repair_benefit':'UNMEASURED','promotion':'NOT_AUTHORIZED',
        'new_cpu_verification':'Original archive hashes, exact member identities, one changed YAML field and identical evaluation bytes verified. No existing test rerun.'})

    source = OLD/'PROBE-hosted-throughput-thinking-v25.ipynb'
    original = json.loads(source.read_bytes())
    notebook = copy.deepcopy(original)
    notebook['cells'] = notebook['cells'][:8]
    def replace(i, before, after):
        s = ''.join(notebook['cells'][i]['source'])
        assert before in s
        notebook['cells'][i]['source'] = s.replace(before,after).splitlines(True)
    notebook['cells'][0]['source'] = ['# Private PROBE: first request only; BLOCKED pending pinned image restoration and retry approval\n',
        'Exactly the original throughput-8192-17 request. No remaining throughput/thinking requests.\n',
        '40-minute execution cap includes installation and startup. Prior launch-to-error upper bound <5 minutes; cumulative bound <45 minutes.\n',
        'No package/runtime substitutions. Python3.12 and retained V25 wheel bytes must match before pip.\n']
    replace(1,'PROBE_STARTED = time.monotonic()',"OWNER_APPROVED = False  # Set true only after approval of this exact retry.\nassert OWNER_APPROVED, 'No approval, no GPU banquet.'\nPROBE_STARTED = time.monotonic()")
    replace(1,'2700','2400')
    replace(1,"'planned_requests': 12","'planned_requests': 1, 'original_planned_requests': 12, 'remaining_original_requests': 'NOT_AUTHORIZED' ")
    manifest = json.loads((PIN_ROOT/'wheelhouse-v25-download-receipt.json').read_bytes())
    assert manifest['source'].endswith('/25') and len(manifest['files']) == 41
    expected = {x['name']:x['sha256'] for x in manifest['files']}
    guard = """
    STAGE = 'ENVIRONMENT_PREFLIGHT'
    record('python-environment.json', {'version':sys.version,'executable':sys.executable,
           'required_major_minor':[3,12], 'image_digest':'UNKNOWN_UNLESS_SETTINGS_RECEIPT_BINDS_IT'})
    assert sys.version_info[:2] == (3,12), 'Pinned Python3.12 required; do not substitute a runtime.'
    import hashlib
    EXPECTED_WHEELS = %s
    actual = {p.name for p in WHEELHOUSE_DIR.glob('*.whl')}
    assert actual == set(EXPECTED_WHEELS), 'V25 wheel filename set mismatch; stop before pip.'
    for name,digest in EXPECTED_WHEELS.items():
        remaining()
        with (WHEELHOUSE_DIR/name).open('rb') as stream:
            calculated = hashlib.file_digest(stream,'sha256').hexdigest()
        assert calculated == digest, ('V25 wheel bytes mismatch',name)
    record('wheelhouse-v25-verified.json', {'dataset_version':25,'dataset_version_id':20058023,
           'provenance':'Retained authorized V25 download receipt; all41 wheel bytes match',
           'files':EXPECTED_WHEELS})
    STAGE = 'INSTALLATION'
""" % repr(expected)
    replace(2,"    # Remove broken cutlass .pth hooks if present",guard+"\n    # Remove broken cutlass .pth hooks if present")
    replace(5,'OWNER_APPROVED = True  # Change only after explicit owner approval for this exact draft.','assert OWNER_APPROVED  # Approval was checked before installation/startup.')
    replace(5,"'total_completion_caps':[1024,4096]","'total_completion_caps':[1024]")
    replace(7,'PHYSICAL_REQUESTS <= 12','PHYSICAL_REQUESTS <= 1')
    s = ''.join(notebook['cells'][7]['source'])
    schedule = s.index('rows = []\n')
    end = """rows = []
try:
    rows.append(measure(8192, 17))
    OUT.write_text(json.dumps({'status':'COMPLETE_FIRST_REQUEST_ONLY','rows':rows}, indent=2))
except Exception as exc:
    OUT.write_text(json.dumps({'status':'STOPPED','error':repr(exc),'rows':rows,
        'physical_requests':PHYSICAL_REQUESTS,'remaining_original_requests':'NEVER_RAN'},indent=2))
    raise
finally:
    record('stop-receipt.json', {'status':'FIRST_REQUEST_ONLY_STOP','physical_requests':PHYSICAL_REQUESTS,
        'wall_seconds_including_setup':time.monotonic()-PROBE_STARTED,'wall_cap_seconds':2400,
        'remaining_original_requests':'NOT_AUTHORIZED','automatic_retries':0,
        'quota_minutes':'UNKNOWN_PENDING_PROVIDER_ACCOUNTING','competition_submissions':0})
    watchdog.cancel()
    server_instance.stop()
"""
    notebook['cells'][7]['source'] = (s[:schedule]+end).splitlines(True)
    for cell in notebook['cells']:
        if cell['cell_type']=='code':
            cell['execution_count']=None
            cell['outputs']=[]
            ast.parse(''.join(cell['source']))
    notebook['metadata']['kaggle']['isGpuEnabled'] = False
    destination = HERE/'PROBE-first-8192-seed17-v25.ipynb'
    destination.write_text(json.dumps(notebook,indent=2)+'\n',encoding='utf-8')
    (HERE/'first-request-command.py').write_text(end,encoding='utf-8')
    save('smoke-preparation.json', {'status':'BLOCKED_IMAGE_BINDING_AND_RETRY_APPROVAL',
        'notebook_sha256':sha(destination.read_bytes()),'source_notebook_sha256':sha(source.read_bytes()),
        'wheel_manifest_sha256':sha((PIN_ROOT/'wheelhouse-v25-download-receipt.json').read_bytes()),
        'physical_model_requests_prepared':1,'context':8192,'seed':17,'total_completion_cap':1024,
        'thinking_enabled':True,'thinking_level':'UNSET','wall_cap_seconds':2400,
        'includes_startup':True,'automatic_retries':0,'already_charged_provider_minutes':36.236/60,
        'original_launch_to_first_error_observation_upper_bound_seconds':286.9,
        'cumulative_wall_upper_bound_seconds':2686.9,
        'measured_throughput':'UNKNOWN','new_gpu_minutes_used':0,
        'verification':'Every code cell parsed; original measurement payload unchanged; only measure(8192,17) scheduled. Not executed.'})
    print(json.dumps({'status':'CPU_PREPARATION_COMPLETE','candidate_sha256':sha((target/'submission.zip').read_bytes()),'smoke_status':'BLOCKED_IMAGE_BINDING_AND_APPROVAL','GPU_launches':0}))


if __name__ == '__main__':
    main()
