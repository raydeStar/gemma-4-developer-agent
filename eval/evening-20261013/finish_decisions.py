"""Build the named deploy draft and rebind CPU LoRA preparation after the full readout."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile
from read_paired import metrics

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DAY = HERE.parent / 'day-20261013'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def package(source, archive):
    with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED) as out:
        for path in sorted(source.rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts:
                out.write(path, path.relative_to(source).as_posix())


def derive(source, target, model):
    target.mkdir(exist_ok=False)
    for path in sorted(source.rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts:
            continue
        relative = path.relative_to(source)
        body = path.read_bytes()
        if relative.as_posix() == 'agent.yaml':
            old = b'gemma-4-31b-it-qat-w4a16-ct'
            assert body.count(old) == 1
            body = body.replace(old, model.encode())
        output = target / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(body)


def compile_binding(bundle, archive, output, served_model_id=None):
    subprocess.run([sys.executable, str(ROOT / 'dev/lora/onpolicy_binding.py'), '--bundle', str(bundle),
                    '--archive', str(archive), '--out', str(output)] +
                   (['--served-model-id', served_model_id] if served_model_id else []), check=True)
    return json.loads(output.read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--readout', required=True, type=Path)
    parser.add_argument('--park-12b-decision', type=Path)
    args = parser.parse_args()
    report = json.loads(args.readout.read_text())
    paired = report['paired']
    owner_stop = None
    assert paired['scheduled'] == 54
    full_control = metrics(report['control']['rows'])
    assert full_control['tasks'] == 54 and full_control['resolved'] == 9
    if args.park_12b_decision:
        owner_stop = json.loads(args.park_12b_decision.read_text())
        assert owner_stop['park_12b'] is True and owner_stop['repeatguard_cap_cu'] == 12
        assert owner_stop['repeatguard_model'] == 'gemma-4-31b-it-qat-w4a16-ct'
        assert owner_stop['deploy_draft'] == 'v4-guard-fit5'
        assert owner_stop['readout']['sha256'] == sha(args.readout)
        assert owner_stop['completed_12b_tasks'] == paired['completed_pairs']
        minimum_full_mean = paired['candidate_12b']['mean_task_minutes'] * paired['completed_pairs'] / 54
        assert minimum_full_mean > 0.8 * full_control['mean_task_minutes']
    else:
        assert paired['full_panel_complete']
    assert paired['control_31b']['resolved'] == 9
    old_path = ROOT / 'eval/onpolicy-20261013/prepared-2150/manifest.json'
    old_closeout = json.loads((ROOT / 'eval/onpolicy-20261013/c-closeout.json').read_text())
    pool_check_path = HERE / 'lora-pool-rebind-preflight.json'
    pool_check = json.loads(pool_check_path.read_text())
    assert pool_check['state'] == 'UNCHANGED' and not pool_check['failures']
    assert sha(old_path) == old_closeout['manifest']['sha256'] == pool_check['manifest_sha256'], 'Frozen LoRA pool manifest changed'
    output = HERE / 'deploy-decision'
    output.mkdir(exist_ok=False)
    baseline = ROOT / 'submissions/v4-editguard'
    original = json.loads((DAY / 'd-12b/plan.json').read_text())
    for name, row in original['derivation'].items():
        assert sha(baseline / name) == row['control']
    # Step 2 asks to build the model-only candidate on a resolve tie/win.
    model_12b = 'gemma-4-12b-it-qat-w4a16-ct'
    model_31b = 'gemma-4-31b-it-qat-w4a16-ct'
    built_12b = None
    if paired['resolved_gate'] and not owner_stop:
        built_12b = ROOT / 'submissions/v12b-editguard'
        derive(baseline, built_12b, model_12b)
        package(built_12b, output / 'v12b-editguard.zip')
        compile_binding(built_12b, output / 'v12b-editguard.zip', output / 'v12b-compiled.json')
    passes_evening_gates = paired['resolved_gate'] and paired['timing_gate'] and not owner_stop
    deploy = built_12b if passes_evening_gates else ROOT / 'submissions/v4-guard-fit5'
    deploy_archive = output / (deploy.name + '.zip')
    if not deploy_archive.exists(): package(deploy, deploy_archive)
    binding_path = output / (deploy.name + '-binding.json')
    binding = compile_binding(deploy, deploy_archive, binding_path)
    selected_model = binding['compiled']['model'].removeprefix('openai/')
    assert selected_model == (model_12b if passes_evening_gates else model_31b)
    served_model = '/content/kaggle_input/models/google/gemma-4/other/' + selected_model + '/2'
    binding_path = output / (deploy.name + '-colab-collector-binding.json')
    binding = compile_binding(deploy, deploy_archive, binding_path, served_model_id=served_model)
    tools_path = output / 'tools.json'
    tools_path.write_text(json.dumps(binding['compiled']['tools'], indent=2))
    # The repeat screen follows the model's resolve result, independently of upload eligibility.
    repeat_model = model_12b if paired['resolved_gate'] and not owner_stop else model_31b
    repeat_bundle = ROOT / 'submissions/v4-repeatguard'
    derive(HERE / 'v4-repeatguard', repeat_bundle, repeat_model)
    package(repeat_bundle, output / 'v4-repeatguard.zip')
    compile_binding(repeat_bundle, output / 'v4-repeatguard.zip', output / 'repeatguard-binding.json')
    manifest = json.loads(old_path.read_text())
    old_identity = manifest['identity']
    mean_minutes = (paired['candidate_12b'] if passes_evening_gates else full_control)['mean_task_minutes']
    assert mean_minutes is not None
    rate, setup = 6.77, 0.5
    estimates = {str(attempts): {str(concurrency): round((202 * attempts * mean_minutes / 60 / concurrency + setup) * rate, 2)
                                for concurrency in (3, 6)} for attempts in (2, 3, 4)}
    manifest.update(at_utc=datetime.now(timezone.utc).isoformat(),
        state='DEPLOY_DRAFT_REBOUND_CPU_ONLY_PAID_LAUNCH_NOT_READY',
        supersedes={'path': str(old_path), 'sha256': sha(old_path), 'identity': old_identity},
        pool_rebind_preflight={'path': str(pool_check_path), 'sha256': sha(pool_check_path)},
        bundle=str(deploy_archive), tools=str(tools_path),
        compiled_binding={'path': str(binding_path), 'sha256': sha(binding_path)},
        declared_model=selected_model, planned_served_model_id=served_model,
        identity={**old_identity, 'model': served_model, 'bundle_sha256': sha(deploy_archive), 'tools_sha256': sha(tools_path)},
        learner_selection='Owner evening direction and explicit 12B-stop decision when present: follow the deploy draft; this does not promote or authorize an upload.',
        generation_estimate={'rate_cu_per_hour': rate, 'setup_hours': setup, 'measured_mean_task_minutes': mean_minutes,
                            'units_by_attempt_count_and_concurrency': estimates,
                            'source': {'path': str(args.readout), 'sha256': sha(args.readout)},
                            'limitations': 'Different task pool and unverified concurrency scaling; measured panel estimate, not guaranteed spend. Fallback estimate uses 31B editguard conservatively, not an invented exact-engine fit5 timing.'},
        lane_c_paid_compute_launched=False,
        remaining_before_paid_launch=['Connect the CPU-checked episode/artifact collector to the bounded campaign driver and bind its planned served model to actual remote engine metadata.',
            'Verify collector fidelity and rebuild/recheck qualified environments on the exact remote engine.',
            'Report the revised estimate to the owner before launch; no paid generation was started.'])
    (output / 'lora-manifest.json').write_text(json.dumps(manifest, indent=2))
    decision = {'at_utc': datetime.now(timezone.utc).isoformat(), 'paired_readout': {'path': str(args.readout), 'sha256': sha(args.readout)},
        'passes_evening_gates': passes_evening_gates, 'built_12b': str(built_12b) if built_12b else None,
        'deploy_draft': deploy.name, 'repeatguard_model': repeat_model,
        'archive': {'path': str(deploy_archive), 'sha256': sha(deploy_archive)},
        'recommendation': 'Prepare a separately authorized exploratory decision; normal repeat/disjoint validation gates remain missing.' if passes_evening_gates else
                          'Do not upload fallback: marginal local timing and 11/54 local solves versus budget-fit 13/54 do not establish exact-engine improvement.',
        'competition_uploads': 0, 'promotion': False, 'generation_started': False,
        'owner_park_12b': {'path': str(args.park_12b_decision), 'sha256': sha(args.park_12b_decision)} if owner_stop else None,
        'full_12b_panel_completed': paired['full_panel_complete'],
        'completed_12b_tasks': paired['completed_pairs'], 'missing_12b_tasks': paired['missing'],
        'planned_three_attempt_generation_cu': estimates['3'], 'qualified_training_tasks_unchanged': 202}
    (output / 'decision.json').write_text(json.dumps(decision, indent=2))
    print(json.dumps(decision))


if __name__ == '__main__':
    main()
