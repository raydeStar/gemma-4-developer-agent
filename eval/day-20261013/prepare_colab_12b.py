"""Prepare the owner-authorized D run: one 12B arm, paired with today's sealed 31B evidence."""
import ast
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
DAY = Path(__file__).resolve().parent
OUT = DAY / 'd-12b'
STAGE = OUT / 'dataset'
DATASET = 'raydestar/gemma-day-20261013'
LABEL = 'editguard-12b-heldout-20261013'
BUNDLE = 'v4-editguard-12b-day20261013'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    OUT.mkdir(exist_ok=True)
    STAGE.mkdir(exist_ok=False)
    frozen = json.loads((DAY / 'a-freeze.json').read_text())
    config = json.loads((DAY / 'colab-config-v3.json').read_text())
    config.update(bundles=[BUNDLE], model_handle='google/gemma-4/other/gemma-4-12b-it-qat-w4a16-ct/2',
                  max_bench_minutes=100,
                  note='D: one 12B attempt on all 54 declared tasks. Compare with preserved same-day 31B editguard rows. '
                       '120-minute total cell limit; rate <=6.8 CU/h and <=10min allocation reserve, within ~15CU. '
                       'Same evaluator/settings; single arm means lower serving concurrency than A. '
                       'No fresh-validation, hosted-timing, upload or promotion claim. No automatic retry.')
    (STAGE / 'bench_config.json').write_text(json.dumps(config, indent=2), newline='\n')
    for name in ('bench_main_gemma.py', 'bench_heldout.py', 'bench_entry_gemma.py', 'kaggle_image_overrides.txt'):
        shutil.copy2(ROOT / 'dev/kaggle-bench/dataset' / name, STAGE / name)
    derivation = {}
    for relative, expected in frozen['exact_engine_control_members'].items():
        source = ROOT / 'submissions/v4-editguard' / relative
        assert sha(source) == expected, relative
        data = source.read_bytes()
        if relative == 'agent.yaml':
            old = b'gemma-4-31b-it-qat-w4a16-ct'
            assert data.count(old) == 1
            data = data.replace(old, b'gemma-4-12b-it-qat-w4a16-ct')
        target = STAGE / (BUNDLE + '__' + relative.replace('/', '-SLASH-'))
        target.write_bytes(data)
        derivation[relative] = {'control': expected, 'candidate': sha(target),
                               'change': 'model alias only' if relative == 'agent.yaml' else 'unchanged'}
    (STAGE / 'dataset-metadata.json').write_text(json.dumps({'title': 'Gemma day 20261013', 'id': DATASET,
        'licenses': [{'name': 'other'}], 'isPrivate': True}, indent=2))
    spec = importlib.util.spec_from_file_location('notebook', ROOT / 'dev/colab/make_bench_notebook.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    codes = []
    for kind, source in module.CELLS:
        if kind != 'code': continue
        source = source.replace('__LABEL__', repr(LABEL)).replace('__CONFIG__', repr(config))
        source = source.replace('__DATASET__', repr(DATASET)).replace('__WITH_ADAPTERS__', 'False')
        source = source.replace("code = '/content/kaggle_input/datasets/' + heldout_dataset",
                                "code = '/content/kaggle_input/datasets/' + bench_dataset")
        codes.append(source)
    codes = codes[:-1]
    members = {p.name: sha(p) for p in STAGE.iterdir() if p.name != 'dataset-metadata.json'}
    codes[1] += '\nimport hashlib\nfor name, expected in ' + repr(members) + '.items():\n' + \
                "    assert hashlib.sha256((K/'datasets'/BENCH_DATASET/name).read_bytes()).hexdigest() == expected, name\n"
    identity = json.loads((DAY / 'colab-completion-evidence-v13/runtime-identity.json').read_text())
    source_identity = json.loads((DAY / 'colab-attempt2-return-v12/runtime-source-identity.json').read_text())
    expected_sources = {v['path'].split('/site-packages/')[1]: v['sha256'] for v in source_identity['sources'].values()}
    probe = ("import hashlib,importlib.metadata as m,json;from pathlib import Path;"
             "root=Path(m.distribution('vllm').locate_file(''));"
             "print(json.dumps({'packages':{p:m.version(p) for p in " + repr(list(identity['packages'])) + "},"
             "'sources':{p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in " + repr(list(expected_sources)) + "}}))")
    codes[2] += ("\nidentity=json.loads(subprocess.check_output([PY,'-c'," + repr(probe) + "],text=True,"
                 "env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'}))\n"
                 "Path('/content/working/runtime-identity.json').write_text(json.dumps(identity,indent=2))\n"
                 "assert identity['packages']==" + repr(identity['packages']) + ",'Engine package drift'\n"
                 "assert identity['sources']==" + repr(expected_sources) + ",'Captured runtime source drift'\n"
                 "print('Same-day control runtime identity matched. 12B load remains to be tested.',flush=True)\n")
    # Evidence belongs to the outer finally, so setup failures are retained too.
    begin = codes[-1].index("finally:\n    up = '/content/bench_upload'")
    end = codes[-1].index("''')", begin)
    codes[-1] = codes[-1][:begin] + 'finally:\n    pass\n' + codes[-1][end:]
    codes[-1] = codes[-1].replace('stderr=subprocess.STDOUT,', 'stderr=subprocess.STDOUT, start_new_session=True,')
    codes[-1] = codes[-1].replace("shutil.rmtree('/content/working/bench', ignore_errors=True)",
                                 "assert not Path('/content/working/bench').exists()")
    codes[-1] = codes[-1].replace('time.sleep(300)', '''time.sleep(30)
    if time.monotonic()-study_start>110*60:
        import signal
        os.killpg(proc.pid,signal.SIGTERM)
        Path('/content/time-cap.json').write_text(json.dumps({'state':'INCOMPLETE','reason':'110min cell execution guard'}))
        try: proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL)
            proc.wait()
        break''')
    runner = '''# One D attempt. Do not rerun this cell after a failure or cutoff.
import json,os,shutil,subprocess,threading,time,traceback
from pathlib import Path
from google.colab import runtime
assert not Path('/content/day-d-attempt.json').exists(), 'Preserve the previous attempt'
Path('/content/day-d-attempt.json').write_text(json.dumps({'label':%r,'started':time.time()}))
study_start=time.monotonic()
def hard_cap():
    time.sleep(120*60)
    print('Allocation cap reached; releasing runtime.',flush=True)
    runtime.unassign()
threading.Thread(target=hard_cap,daemon=True).start()
try:
    for source in %r:
        result=get_ipython().run_cell(source)
        if result.error_before_exec or result.error_in_exec:
            raise RuntimeError('D stopped at an infrastructure error; no automatic retry')
except BaseException:
    Path('/content/study-error.txt').write_text(traceback.format_exc())
    raise
finally:
    try:
        up=Path('/content/day-d-upload');dst=up/%r;dst.mkdir(parents=True,exist_ok=True)
        if Path('/content/working/bench').exists():shutil.copytree('/content/working/bench',dst,dirs_exist_ok=True)
        for name in ('/content/working/pip_freeze.txt','/content/working/runtime-identity.json','/content/bench.log','/content/day-d-attempt.json','/content/study-error.txt','/content/time-cap.json'):
            if Path(name).exists():shutil.copy2(name,dst)
        (up/'dataset-metadata.json').write_text(json.dumps({'title':'gemma-colab-bench','id':'raydestar/gemma-colab-bench','licenses':[{'name':'other'}]}))
        r=subprocess.run(['kaggle','datasets','version','-p',str(up),'--dir-mode','zip','-m',%r],capture_output=True,text=True,timeout=180)
        print('D_EVIDENCE_UPLOAD',r.returncode,r.stdout[-2400:],r.stderr[-1000:],flush=True)
    finally:
        print('D finished or failed; releasing runtime. The meter may rest.',flush=True)
        runtime.unassign()
''' % (LABEL, codes, LABEL, LABEL)
    ast.parse(runner)
    (STAGE / 'launch.py').write_text(runner, encoding='utf-8')
    boot = '''import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
for name in ('KAGGLE_API_TOKEN','KAGGLE_USERNAME','KAGGLE_KEY'):
    try:
        value=userdata.get(name)
        if value:os.environ[name]=value
    except Exception:pass
assert os.environ.get('KAGGLE_API_TOKEN') or os.environ.get('KAGGLE_KEY'),'Kaggle Secret unavailable'
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download',%r,'-f','launch.py','-p','/content','-q'],check=True)
source=Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()==%r,'Launch bytes changed'
exec(compile(source,'/content/launch.py','exec'))
''' % (DATASET, sha(STAGE / 'launch.py'))
    (OUT / 'boot.py').write_text(boot, encoding='utf-8')
    plan = {'at_utc': datetime.now(timezone.utc).isoformat(), 'authorization': 'Owner invoked CODEX_COMMAND_2026-10-13.md section D',
            'state': 'PREPARED_NOT_LAUNCHED', 'config': config, 'derivation': derivation, 'members': members,
            'launch_sha256': sha(STAGE / 'launch.py'), 'boot_sha256': sha(OUT / 'boot.py'),
            'control_evidence': {name: sha(DAY / name) for name in ['a-gate-readout.json',
                'colab-attempt2-return-v12/summary.json', 'colab-completion-evidence-v13/summary.json']},
            'budget': {'max_cell_minutes': 120, 'allocation_reserve_minutes': 10, 'maximum_rate_cu_h': 6.8,
                       'maximum_estimated_cu': 6.8 * 130 / 60},
            'limitations': ['31B preserved from A, not contemporaneous with D.',
                'Single 12B arm reduces serving load from up to 6 to 3 requests; single-task SQL groups from 2 to 1.',
                '54-task roster may not finish within the cap; all missing/incomplete/error rows remain visible.',
                'Reused development panel, not untouched validation; no training from these traces.',
                'A100 results do not establish hosted L4 timing or promotion.']}
    (OUT / 'plan.json').write_text(json.dumps(plan, indent=2))
    print(json.dumps({'state': plan['state'], 'launch_sha256': plan['launch_sha256'], 'tasks': len(config['tasks']),
                      'max_estimated_cu': plan['budget']['maximum_estimated_cu']}))


if __name__ == '__main__': main()
