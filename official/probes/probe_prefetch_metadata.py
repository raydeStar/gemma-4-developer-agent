"""CPU-only check of integer-weight accounting in the supplied prefetch backend."""

from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import struct

import torch
from vllm.model_executor.offloader.prefetch import ParamInfo


def main():
    root = Path(__file__).resolve().parents[2]
    with (root / "official/model/weights-v2/model.safetensors").open("rb") as stream:
        length = struct.unpack("<Q", stream.read(8))[0]
        if length > 64 * 1024 * 1024:
            raise SystemExit("Unexpectedly large tensor header; stop before reading weights.")
        metadata = json.loads(stream.read(length))
    integer_weights = [name for name, spec in metadata.items()
                       if name != "__metadata__" and spec["dtype"] == "I32" and "weight_packed" in name]
    if not integer_weights:
        raise SystemExit("No matching integer packed weights; this probe does not establish relevance.")
    observed = {}
    for name, dtype in (("float32", torch.float32), ("int32", torch.int32)):
        try:
            observed[name] = {"reported_bytes": ParamInfo("weight_packed", (2, 2), (2, 1), dtype).num_bytes}
        except (TypeError, ValueError) as error:
            observed[name] = {"error": f"{type(error).__name__}: {error}"}
        observed[name]["expected_bytes"] = 4 * torch.empty((), dtype=dtype, device="cpu").element_size()
    receipt = {
        "checked_at": datetime.now(timezone.utc).isoformat(), "vllm": version("vllm"),
        "integer_packed_weight_count": len(integer_weights), "results": observed,
        "scope": "CPU-only ParamInfo.num_bytes check and checkpoint header inspection. No model loaded, GPU buffer allocated, serving retry, or package patch.",
    }
    (root / "official/setup/prefetch-static-probe.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    print("The alternative's arithmetic was checked before asking the GPU to carry its luggage.")


if __name__ == "__main__":
    main()
