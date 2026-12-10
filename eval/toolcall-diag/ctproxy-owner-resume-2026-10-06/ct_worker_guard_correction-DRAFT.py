"""Diagnostic worker: record weight coverage without changing V25 package files."""
def split_unloaded_weights(expected, loaded, *, kv_cache_scheme, kv_cache_dtype):
    import re
    missing = set(expected) - set(loaded)
    runtime_placeholders = set()
    if kv_cache_scheme is None and kv_cache_dtype == 'auto':
        pattern = re.compile(r'^language_model\.model\.layers\.\d+\.self_attn\.attn\.[qkv]_(?:scale|zero_point)$')
        runtime_placeholders = {name for name in missing if pattern.fullmatch(name)}
    return sorted(missing - runtime_placeholders), sorted(runtime_placeholders)

from vllm.v1.worker.gpu_worker import Worker


class CTDiagnosticWorker(Worker):
    def load_model(self, *, load_dummy_weights=False):
        import hashlib
        import json
        from vllm.model_executor.models.gemma4_mm import Gemma4ForConditionalGeneration

        assert not load_dummy_weights, 'A butler accepts real weights only.'
        original = Gemma4ForConditionalGeneration.load_weights

        def tracked_load(model, weights):
            expected = {name for name, _ in model.named_parameters() if name.startswith('language_model.')}
            loaded = original(model, weights)
            assert loaded is not None, 'Quantized loader supplied no coverage record.'
            loaded = set(loaded)
            missing, placeholders = split_unloaded_weights(expected, loaded, kv_cache_scheme=self.vllm_config.model_config.hf_config.quantization_config.get('kv_cache_scheme'), kv_cache_dtype=self.vllm_config.cache_config.cache_dtype)
            receipt = {
                'expected_text_parameter_names': len(expected),
                'loaded_text_parameter_names': len(expected & loaded),
                'missing_text_weight_names': missing,
                'runtime_placeholders_omitted_from_checkpoint': placeholders,
                'guard_correction_status': 'DRAFT_ONLY_NOT_GPU_EXECUTED',
                'expected_names_sha256': hashlib.sha256(json.dumps(sorted(expected)).encode()).hexdigest(),
                'loaded_names_sha256': hashlib.sha256(json.dumps(sorted(loaded)).encode()).hexdigest(),
                'measurement_stage': 'loader return before quantized postprocessing',
                'receipt_files_written_by_worker': 0,
            }
            model._ct_weight_coverage = receipt
            print('CT_WEIGHT_ADMISSION ' + json.dumps(receipt), flush=True)
            return loaded

        Gemma4ForConditionalGeneration.load_weights = tracked_load
        try:
            return super().load_model(load_dummy_weights=load_dummy_weights)
        finally:
            Gemma4ForConditionalGeneration.load_weights = original
