"""CPU-only admission and immutable-file guard for the owner-authorized ladder."""
import ast
import datetime
import hashlib
import importlib.metadata
import json
import pathlib
import sys
import zipfile


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as file:
        while data := file.read(8*1024*1024): result.update(data)
    return result.hexdigest()


def verify(directory):
    baseline = json.loads((directory / 'immutable-files.json').read_text())
    for row in baseline:
        file = pathlib.Path(row['path'])
        assert file.exists() and file.stat().st_size == row['bytes'], ('UNEXPECTED_FILE_CHANGE', str(file))
        if row.get('large_weights_stat_guard'):
            assert file.stat().st_mtime_ns == row['mtime_ns'], ('UNEXPECTED_WEIGHT_FILE_CHANGE', str(file))
        else:
            assert digest(file) == row['sha256'], ('UNEXPECTED_FILE_CHANGE', str(file))
    return True


def main():
    sys.dont_write_bytecode = True
    directory = pathlib.Path(__file__).resolve().parent
    root = directory.parent
    if '--verify' in sys.argv:
        verify(directory); print('IMMUTABLE_FILE_GUARD_PASS'); return
    assert not (directory/'immutable-files.json').exists(), 'No reset of established admission history'
    plan = json.loads((directory / 'plan.json').read_text())
    baseline = []
    def bind(file, expected=None, large=False):
        actual = digest(file)
        assert expected is None or actual == expected, ('HASH_MISMATCH', str(file))
        row = {'path':str(file),'sha256':actual,'bytes':file.stat().st_size,'mtime_ns':file.stat().st_mtime_ns}
        if large: row['large_weights_stat_guard'] = True
        baseline.append(row)
    receipt = json.loads((root / 'ctproxy-execution-2026-10-06/Kagglehub-download-receipt.json').read_text())
    assert receipt['status'] == 'ALL8_KAGGLE_V2_FILES_VERIFIED'
    for row in receipt['files']:
        bind(root/'ctproxy-execution-2026-10-06/checkpoint-v2'/row['name'],row['sha256'],row['name']=='model.safetensors')
    cohort_file = root / 'ctproxy-execution-2026-10-06/CT-rendered-cohort.json'
    bind(cohort_file,plan['cohort_sha256'])
    cohort = json.loads(cohort_file.read_text())
    counts = {'failure_originals':0,'derived_C01_substitutions':0,'clean_controls':0}
    for row in cohort['rows']:
        group = 'derived_C01_substitutions' if row['context']=='C01_system' else ('clean_controls' if row['role']=='clean_control' else 'failure_originals')
        counts[group] += 1
        bind(pathlib.Path(row['CT_prefix_file']),row['CT_prefix_sha256'])
        assert not any(excluded in row['case_id'] for excluded in plan['excluded_task_ids'])
    assert counts == {'failure_originals':7,'derived_C01_substitutions':5,'clean_controls':5}
    wheels = root / 'ctproxy-runtime-2026-10-06/wheelhouse-v25'
    wheel_receipt = json.loads((root/'ctproxy-runtime-2026-10-06/wheelhouse-v25-download-receipt.json').read_text())
    versions = []
    site = pathlib.Path(sys.prefix) / 'lib/python3.12/site-packages'
    for row in wheel_receipt['files']:
        wheel = wheels / row['name']; bind(wheel,row['sha256'])
        with zipfile.ZipFile(wheel) as archive:
            metadata_name = next(name for name in archive.namelist() if name.endswith('.dist-info/METADATA'))
            metadata = archive.read(metadata_name).decode()
            name = next(line.split(': ',1)[1] for line in metadata.splitlines() if line.startswith('Name: '))
            version = next(line.split(': ',1)[1] for line in metadata.splitlines() if line.startswith('Version: '))
            distribution = importlib.metadata.distribution(name)
            assert distribution.version == version and str(distribution._path).startswith(str(site)), name
            versions.append({'name':name,'version':version,'origin':str(distribution._path)})
            bind(site/metadata_name,hashlib.sha256(archive.read(metadata_name)).hexdigest())
    assert len(versions) == 41
    source_members = [
        'vllm/config/offload.py','vllm/config/scheduler.py',
        'vllm/model_executor/models/gemma4.py','vllm/model_executor/models/gemma4_mm.py',
        'vllm/model_executor/models/interfaces.py','vllm/model_executor/models/utils.py',
        'vllm/model_executor/offloader/base.py','vllm/model_executor/offloader/uva.py',
        'vllm/model_executor/model_loader/utils.py',
        'vllm/model_executor/layers/quantization/compressed_tensors/schemes/compressed_tensors_wNa16.py',
        'vllm/tool_parsers/gemma4_tool_parser.py','vllm/reasoning/gemma4_reasoning_parser.py',
        'vllm/v1/worker/gpu_worker.py','vllm/v1/worker/utils.py',
    ]
    wheel = next(wheels.glob('vllm-0.19.1-*.whl'))
    with zipfile.ZipFile(wheel) as archive:
        for member in source_members: bind(site/member,hashlib.sha256(archive.read(member)).hexdigest())
    proposal = json.loads((root/'ctproxy-base-resolution-2026-10-06/exact-base-and-downloader-proposal.json').read_text())
    for package in proposal['Linux_base_route']['key_exact_packages']:
        for filename,key in [('METADATA','metadata_sha256'),('RECORD','record_sha256')]:
            bind(pathlib.Path(package['dist_info'])/filename,package[key])
    for file in directory.glob('*.py'): bind(file)
    bind(directory/'plan.json')
    for folder,names in plan['prior_records'].items():
        for name in names: bind(root/folder/name)
    tree = ast.parse((directory/'runner.py').read_text())
    assert all(isinstance(node,(ast.Expr,ast.FunctionDef,ast.If)) for node in tree.body)
    code = (directory/'runner.py').read_text()
    assert 'worker_cls=' not in code and '_ct_weight_coverage' not in code and 'tracked_load' not in code
    from vllm.config.multimodal import MultiModalConfig
    limits = MultiModalConfig(limit_per_prompt={'image':0,'video':0})
    assert limits.get_limit_per_prompt('image') == limits.get_limit_per_prompt('video') == 0
    from vllm.tool_parsers.gemma4_tool_parser import Gemma4ToolParser
    from vllm.reasoning.gemma4_reasoning_parser import Gemma4ReasoningParser
    assert Gemma4ToolParser and Gemma4ReasoningParser
    (directory/'immutable-files.json').write_text(json.dumps(baseline,indent=2))
    admission = {'label':'CT-PROXY','status':'CPU_SOURCE_ADMISSION_PASS','at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'coverage_option':'REMOVED_ENTIRELY','inspection':'Postprocessed inspection returns only strings, ints, booleans and metadata lists/dicts. No pre-postprocessing parameter references or custom worker/loader hook remain.','all41_V25_versions_and_precedence':versions,'installed_sources_equal_exact_V25_members':source_members,'all8_checkpoint_SHA256_size_rechecked':True,'groups':counts,'GPU_model_loads':0,'offload_support':'SUPPORTED SOURCE PATH, not runtime readiness proof: Gemma4 make_layers -> get_offloader.wrap_modules -> UVAOffloader; quantized repacking uses device_loading_context and restores CPU/UVA weights.'}
    (directory/'preflight-receipt.json').write_text(json.dumps(admission,indent=2))
    print(json.dumps({'status':admission['status'],'checkpoint_files':8,'V25_versions':41,'installed_source_members':len(source_members),'groups':counts,'coverage_option':admission['coverage_option']}))


if __name__ == '__main__': main()
