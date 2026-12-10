"""CPU tests for train_qlora.py's --base w4a16 path and the k_eq_v adapter mirror (research/r6-lora-on-w4a16-20261016.md).

    python -m unittest dev/lora/test_train_qlora_w4a16.py   (needs torch, safetensors; the end-to-end test also
    transformers >= 5.13, peft, compressed-tensors; it is skipped without them)
"""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import train_qlora as tq  # noqa: E402

CONFIG = HERE.parents[1] / "official" / "model" / "weights-v2" / "config.json"
HAVE_STACK = all(importlib.util.find_spec(m) for m in ("transformers", "peft", "compressed_tensors"))


class W4A16Tests(unittest.TestCase):
    def test_dequant_matches_compressed_tensors_bit_for_bit(self):
        if importlib.util.find_spec("compressed_tensors") is None:
            self.skipTest("compressed-tensors not installed")
        from compressed_tensors.compressors.pack_quantized.helpers import pack_to_int32, unpack_from_int32
        g = torch.Generator().manual_seed(0)
        rows, cols = 24, 96
        q = torch.randint(-8, 8, (rows, cols), generator=g, dtype=torch.int8)
        q[0, :8] = -8  # all-negative words: int32 sign bit set
        scale = (torch.rand(rows, cols // 32, generator=g) * 0.02 + 1e-4).to(torch.bfloat16)
        packed = pack_to_int32(q, 4)
        self.assertTrue((packed < 0).any())
        ours = tq.dequant_w4a16(packed, scale, cols, 32)
        ref_q = unpack_from_int32(packed, 4, torch.Size([rows, cols]))
        self.assertTrue(torch.equal(ref_q, q))
        exact = (q.float().view(rows, -1, 32) * scale.float()[..., None]).view(rows, cols).to(torch.bfloat16)
        self.assertEqual(ours.dtype, torch.bfloat16)
        self.assertTrue(torch.equal(ours, exact))

    def test_w4a16_linear_forward_is_plain_linear_on_dequantized_weight(self):
        if importlib.util.find_spec("compressed_tensors") is None:
            self.skipTest("compressed-tensors not installed")
        from compressed_tensors.compressors.pack_quantized.helpers import pack_to_int32
        g = torch.Generator().manual_seed(1)
        q = torch.randint(-8, 8, (8, 64), generator=g, dtype=torch.int8)
        scale = (torch.rand(8, 2, generator=g) * 0.05).to(torch.bfloat16)
        lin = tq.W4A16Linear(pack_to_int32(q, 4), scale, 64, 8, 32)
        self.assertIsInstance(lin, torch.nn.Linear)
        self.assertFalse(lin.weight.requires_grad)
        x = torch.randn(3, 64, dtype=torch.bfloat16, requires_grad=True)
        y = lin(x)
        self.assertTrue(torch.equal(y, torch.nn.functional.linear(x, lin.dequantized())))
        y.float().sum().backward()
        self.assertIsNotNone(x.grad)

    def test_mirror_adds_v_proj_only_on_listed_layers_and_is_idempotent(self):
        from safetensors import safe_open
        from safetensors.torch import save_file
        p = tq.SAMPLE_PREFIX
        t = {}
        for i in (0, 5):
            for m in ("k_proj", "v_proj") if i == 0 else ("k_proj",):
                t[f"{p}{i}.self_attn.{m}.lora_A.weight"] = torch.randn(4, 16)
                t[f"{p}{i}.self_attn.{m}.lora_B.weight"] = torch.randn(8, 4)
        t[f"{p}3.self_attn.k_proj.lora_A.weight"] = torch.randn(4, 16)  # sliding layer without v_proj: not listed
        t[f"{p}3.self_attn.k_proj.lora_B.weight"] = torch.randn(8, 4)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "adapter_model.safetensors"
            save_file(t, str(path))
            self.assertEqual(tq.mirror_k_eq_v(path, [0, 5]), 1)
            self.assertEqual(tq.mirror_k_eq_v(path, [0, 5]), 0)
            with safe_open(str(path), "pt") as f:
                keys = set(f.keys())
                for ab in ("lora_A", "lora_B"):
                    self.assertTrue(torch.equal(f.get_tensor(f"{p}5.self_attn.v_proj.{ab}.weight"),
                                                t[f"{p}5.self_attn.k_proj.{ab}.weight"]))
                    self.assertTrue(torch.equal(f.get_tensor(f"{p}0.self_attn.v_proj.{ab}.weight"),
                                                t[f"{p}0.self_attn.v_proj.{ab}.weight"]))
            self.assertNotIn(f"{p}3.self_attn.v_proj.lora_A.weight", keys)

    @unittest.skipUnless(HAVE_STACK and CONFIG.exists(), "needs transformers, peft, compressed-tensors and the config")
    def test_tiny_served_format_checkpoint_end_to_end(self):
        r = tq.check_w4a16(str(CONFIG))
        self.assertEqual(r["max_lora_grad_diff"], 0.0)
        self.assertEqual(r["k_eq_v_layers"], [5])


if __name__ == "__main__":
    unittest.main()
