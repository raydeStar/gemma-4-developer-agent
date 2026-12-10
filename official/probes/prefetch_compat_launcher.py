"""Process-local integer byte-accounting correction for official vLLM 0.19.1.

User approved 2026-09-25. Imported again by spawn workers, so the same narrow
correction applies in the engine process. No installed source file is changed.
"""

from importlib.metadata import version
import math
import os
import sys

import torch
from vllm.model_executor.offloader.prefetch import ParamInfo


def integer_safe_num_bytes(self) -> int:
    """Count storage bytes without asking floating-point finfo about packed ints."""
    return math.prod(self.shape) * torch.empty((), dtype=self.dtype, device="cpu").element_size()


def apply_local_compatibility() -> None:
    if version("vllm") != "0.19.1":
        raise RuntimeError("This scoped compatibility wrapper only targets supplied vLLM 0.19.1.")
    expected = ((torch.float32, 16), (torch.float16, 8), (torch.bfloat16, 8),
                (torch.int32, 16), (torch.int64, 32), (torch.uint8, 4))
    # Probe the unmodified implementation first; do not stack an unknown patch.
    original = ParamInfo("weight_packed", (2, 2), (2, 1), torch.float32).num_bytes
    if original != 16:
        raise RuntimeError("Unexpected original floating-point byte accounting.")
    ParamInfo.num_bytes = property(integer_safe_num_bytes)
    for dtype, wanted in expected:
        actual = ParamInfo("weight_packed", (2, 2), (2, 1), dtype).num_bytes
        if actual != wanted:
            raise RuntimeError(f"Byte-accounting regression: {dtype}, {actual} != {wanted}")
    print(f"[local-prefetch-bytefix-v1 pid={os.getpid()}] Six CPU dtype checks passed; only bookkeeping has changed.", flush=True)


apply_local_compatibility()

if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        print("Process-local compatibility self-test passed; no GPU engine was created.")
    else:
        from vllm.entrypoints.cli.main import main

        main()
