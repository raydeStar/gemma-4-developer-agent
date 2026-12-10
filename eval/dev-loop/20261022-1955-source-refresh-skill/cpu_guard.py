"""Fail closed on network providers; allow only the owned loopback CPU fixture."""
import os
import sys


def install():
    os.environ.update(CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                      OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true',
                      OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', TOKENIZERS_PARALLELISM='false')

    def audit(event, args):
        if event == 'socket.connect':
            address = args[1]
            if isinstance(address, tuple) and address[0] not in ('127.0.0.1', '::1'):
                raise RuntimeError('CPU-only prototype blocked non-loopback networking')
    sys.addaudithook(audit)
