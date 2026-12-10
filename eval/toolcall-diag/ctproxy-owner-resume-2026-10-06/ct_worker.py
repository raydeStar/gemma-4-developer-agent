"""Diagnostic worker: record weight coverage without changing V25 package files."""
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
            missing = sorted(expected - loaded)
            receipt = {
                'expected_text_parameter_names': len(expected),
                'loaded_text_parameter_names': len(expected & loaded),
                'missing_text_weight_names': missing,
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
