# Resume after a comment-boundary SyntaxError; no benchmark or model was started.
import ast, hashlib, json, subprocess
from datetime import datetime, timezone
from pathlib import Path
assert run.startswith(' The cell stays busy until it ends.\n')
assert not Path('/content/run_bench.py').exists()
assert not Path('/content/working/bench').exists()
processes = subprocess.check_output(['ps', '-eo', 'args'], text=True).splitlines()
assert not any('vllm.entrypoints' in command or command.startswith('/content/py312/bin/python -u /content/run_bench.py') for command in processes)
identity_path = Path('/content/working/runtime-admission.json')
identity = json.loads(identity_path.read_text())
assert identity['frozen_plan_sha256'] == admission['frozen_plan_sha256']
for name, expected in admission['code_member_sha256'].items():
    if name != 'dataset-metadata.json':
        assert hashlib.sha256((K / 'datasets' / BENCH_DATASET / name).read_bytes()).hexdigest() == expected, name
fixed = '#' + run
upload_files = "for f in ('/content/working/pip_freeze.txt', '/content/bench.log', '/content/working/runtime-admission.json'):"
assert fixed.count(upload_files) == 1
fixed = fixed.replace(upload_files, "for f in ('/content/working/pip_freeze.txt', '/content/bench.log', '/content/working/runtime-admission.json', '/content/working/launch-boundary-recovery.json'):")
# IPython transforms the final shell display line; validate Python before any launch.
ast.parse(get_ipython().transform_cell(fixed))
recovery = {'at_utc': datetime.now(timezone.utc).isoformat(),
            'initial_outcome': 'SyntaxError before any statement of the benchmark-launch cell executed',
            'error': 'The cell stays busy until it ends. was left uncommented by a split at the middle of the marker line.',
            'correction': 'Restore the leading comment character; include this receipt in the existing private result upload.',
            'prior_model_processes': 0, 'prior_benchmark_script_exists': False, 'prior_benchmark_output_exists': False,
            'candidate_or_task_changes': False, 'inference_retry': False,
            'runtime_admission_sha256': hashlib.sha256(identity_path.read_bytes()).hexdigest(),
            'original_run_suffix_sha256': hashlib.sha256(run.encode()).hexdigest(),
            'corrected_run_suffix_sha256': hashlib.sha256(fixed.encode()).hexdigest()}
with Path('/content/working/launch-boundary-recovery.json').open('x') as stream:
    json.dump(recovery, stream, indent=2)
print('Pre-launch boundary repaired; starting the first benchmark attempt with frozen inputs.', flush=True)
checked_cell(fixed)
