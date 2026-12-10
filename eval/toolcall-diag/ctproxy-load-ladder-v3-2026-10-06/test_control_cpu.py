"""Synthetic checks for the controls that decide whether another GPU rung is allowed."""
import ladder_manager as manager


def main():
    cases = [
        ('ValueError: Free memory on device cuda:0 (22.45/23.99 GiB) on startup is less than desired GPU memory utilization', {}, None, 1, 'ADMISSION'),
        ('torch.OutOfMemoryError: CUDA out of memory', {'stage':'LOAD_EXCEPTION'}, None, 1, 'LOAD_OOM'),
        ('Model loading took 20.12 GiB memory and 80.0 seconds\ntorch.OutOfMemoryError: CUDA out of memory', {'stage':'LOAD_EXCEPTION'}, None, 1, 'KV_INSUFFICIENT'),
        ('ValueError: No available memory for the cache blocks.', {}, None, 1, 'KV_INSUFFICIENT'),
        ('ValueError: To serve at least one request with the model\'s max seq len', {}, None, 1, 'KV_INSUFFICIENT'),
        ('NotImplementedError: cpu offload is not supported with compressed-tensors', {}, None, 1, 'OFFLOAD_UNSUPPORTED'),
        ('RuntimeError: bootstrap phase cannot start process', {}, None, 1, 'OTHER'),
        ('', {}, 'INITIALIZATION_LIMIT', -15, 'OTHER'),
        ('', {}, 'CRAWL', -15, 'LOAD_OOM'),
        ('torch.OutOfMemoryError: CUDA out of memory', {'stage':'RUNTIME_EXCEPTION'}, None, 1, 'OTHER'),
        ('Available KV cache memory: 5.00 GiB', {'stage':'READY_LOAD_ONLY_COMPLETE'}, None, 0, None),
    ]
    for text,state,reason,code,expected in cases:
        assert manager.classify(text,state,reason,code)==expected,(text,expected)
    threshold=.90*24564+256
    assert manager.admission({'exit_code':0,'total_MiB':24564,'free_MiB':threshold})['pass']
    assert not manager.admission({'exit_code':0,'total_MiB':24564,'free_MiB':threshold-.1})['pass']
    assert not manager.admission({'exit_code':1})['pass']
    print('CPU_CONTROL_CLASSIFICATION_AND_ADMISSION_PASS: 11 classifications and margin boundaries; no GPU call. The guard keeps its own keys.')


if __name__=='__main__':
    main()
