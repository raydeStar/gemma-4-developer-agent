def main():
    import datetime,hashlib,importlib.metadata,json,pathlib,sys,zipfile
    d=pathlib.Path(__file__).resolve().parent
    root=d.parent
    old=root/'ctproxy-execution-2026-10-06'
    wheels=root/'ctproxy-runtime-2026-10-06/wheelhouse-v25'
    receipt=json.loads((root/'ctproxy-runtime-2026-10-06/wheelhouse-v25-download-receipt.json').read_text())
    checked=[]
    for row in receipt['files']:
        p=wheels/row['name'];digest=hashlib.sha256(p.read_bytes()).hexdigest()
        assert p.stat().st_size==row['bytes'] and digest==row['sha256'],row['name']
        checked.append({'name':row['name'],'sha256':digest,'match':True})
    assert len(checked)==41
    site=pathlib.Path(sys.prefix)/'lib/python3.12/site-packages'
    wheel=next(wheels.glob('vllm-0.19.1-*.whl'))
    specs={'vllm/model_executor/models/gemma4_mm.py':['def get_supported_mm_limits','with self._mark_tower_model(vllm_config, {"image", "video"})','def load_weights'], 'vllm/model_executor/models/interfaces.py':['def _mark_tower_model','if all(mm_config.get_limit_per_prompt(m) == 0'], 'vllm/model_executor/models/utils.py':['if isinstance(module, (StageMissingLayer, PPMissingLayer))','def no_init_weights'], 'vllm/engine/arg_utils.py':['limit_mm_per_prompt=self.limit_mm_per_prompt'], 'vllm/config/model.py':['limit_per_prompt=limit_mm_per_prompt'], 'vllm/config/multimodal.py':['def get_limit_per_prompt'], 'vllm/v1/worker/gpu_model_runner.py':['Encoder cache will be initialized','profiled with']}
    sources=[]; (d/'source-evidence').mkdir(exist_ok=True)
    with zipfile.ZipFile(wheel) as z:
        for name,needles in specs.items():
            p=site/name;content=p.read_bytes();assert content==z.read(name),name
            lines=content.decode().splitlines();indices=set(); hits=[]
            for needle in needles:
                found=[i for i,line in enumerate(lines) if needle in line]
                assert found,(name,needle)
                for i in found:indices.update(range(max(0,i-5),min(len(lines),i+23)));hits.append({'needle':needle,'line':i+1})
            excerpt=d/'source-evidence'/(p.name+'.excerpt.txt')
            excerpt.write_text('\n'.join(f'{i+1}: {lines[i]}' for i in sorted(indices)))
            sources.append({'actual_installed_file':str(p),'sha256':hashlib.sha256(content).hexdigest(),'equals_V25_wheel_member':True,'wheel_member':name,'evidence_lines':hits,'excerpt':str(excerpt)})
    from vllm.config.multimodal import MultiModalConfig
    cfg=MultiModalConfig(limit_per_prompt={'image':0,'video':0})
    assert cfg.get_limit_per_prompt('image')==cfg.get_limit_per_prompt('video')==0
    config=json.loads((old/'checkpoint-v2/config.json').read_text());assert config['audio_config'] is None
    acquired=json.loads((old/'Kagglehub-download-receipt.json').read_text())
    assert acquired['status']=='ALL8_KAGGLE_V2_FILES_VERIFIED'
    for row in acquired['files']:
        p=old/'checkpoint-v2'/row['name'];assert p.stat().st_size==row['bytes'] and row['equals_immutable_HF_bound_files']
        if row['name']!='model.safetensors':assert hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256']
    result={'status':'PASS','at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'41_retained_wheel_hashes':checked,'sources':sources,'pure_CPU_multimodal_config_effective_limits':{'image':0,'video':0},'audio_absent_verified':True,'critical_import_receipt_sha256':hashlib.sha256((d/'import-admission.json').read_bytes()).hexdigest(),'checkpoint':'Eight prior full size/SHA256 matches reused; seven small files freshly rehashed; weights size checked, prior streamed SHA256 retained','numerical_equivalence':'UNMEASURED','actual_runtime_tower_skip':'MUST_PASS after sole LLM constructor returns','GPU_model_load_attempts':0}
    (d/'source-admission.json').write_text(json.dumps(result,indent=2)); print(json.dumps({'status':'PASS','files':len(sources),'wheels':len(checked),'audio_absent':True,'GPU_model_loads':0}))

if __name__=='__main__':main()
