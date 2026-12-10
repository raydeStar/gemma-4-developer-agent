"""Adapter export checks for the RFT training launch (CPU-safe; torch + safetensors only).

An exported epoch adapter must have, for the served gemma-4-31b-it-qat-w4a16-ct:
  * one lora_A/lora_B pair per language-model linear of the base (410 modules: 50 sliding layers x 7 + 10 full-attention
    layers x 6, since k_eq_v layers have no v_proj) = 820 tensors,
  * plus the k_eq_v mirror: v_proj lora_A/lora_B on each of the 10 full-attention layers, byte-equal to that layer's
    k_proj pair = 20 tensors, 840 in all,
  * names under train_qlora.SAMPLE_PREFIX, lora_A shaped (r, in) and lora_B (out, r) against the base's weight_shape,
  * adapter_config r / lora_alpha as trained.
"""
import json
import re
from pathlib import Path

PREFIX = "base_model.model.model.language_model.layers."
NAME = re.compile(r"^base_model\.model\.(model\.language_model\.layers\.(\d+)\.(self_attn|mlp)\.(\w+_proj))"
                  r"\.(lora_A|lora_B)\.weight$")


def k_eq_v_layers(config):
    """Full-attention layer indices of a Gemma 4 config dict (or text_config dict) with attention_k_eq_v."""
    t = config.get("text_config", config)
    if not t.get("attention_k_eq_v"):
        return []
    return [i for i, kind in enumerate(t["layer_types"]) if kind == "full_attention"]


def base_linear_shapes(model_dir):
    """{module: (out, in)} for every packed language-model linear, from the checkpoint's weight_shape tensors."""
    from safetensors import safe_open
    shapes = {}
    for f in sorted(Path(model_dir).glob("*.safetensors")):
        with safe_open(str(f), "pt") as st:
            for k in st.keys():
                if k.endswith(".weight_shape") and ".language_model.layers." in k:
                    out_f, in_f = (int(x) for x in st.get_tensor(k).tolist())
                    shapes[k[:-len(".weight_shape")]] = (out_f, in_f)
    return shapes


def expected_tensor_count(base_shapes, kv_layers, mirror=True):
    return 2 * len(base_shapes) + (2 * len(kv_layers) if mirror else 0)


def verify_adapter(adapter_dir, base_shapes, kv_layers, rank, alpha, mirror=True):
    """Return a report dict; report['ok'] is False with report['errors'] listing every problem found."""
    import torch
    from safetensors import safe_open
    adapter_dir = Path(adapter_dir)
    errors = []
    cfg = json.loads((adapter_dir / "adapter_config.json").read_text())
    if cfg.get("r") != rank or cfg.get("lora_alpha") != alpha:
        errors.append(f"adapter_config r/alpha {cfg.get('r')}/{cfg.get('lora_alpha')} != {rank}/{alpha}")
    with safe_open(str(adapter_dir / "adapter_model.safetensors"), "pt") as f:
        tensors = {k: f.get_tensor(k) for k in f.keys()}
    seen = set()
    for name, t in tensors.items():
        m = NAME.match(name)
        if not m:
            errors.append(f"unexpected tensor name {name}")
            continue
        module, layer, proj, ab = m.group(1), int(m.group(2)), m.group(4), m.group(5)
        seen.add((module, ab))
        shape = base_shapes.get(module)
        if shape is None and proj == "v_proj" and layer in kv_layers:
            shape = base_shapes.get(module.replace(".v_proj", ".k_proj"))  # the mirror: V computed by k_proj
        if shape is None:
            errors.append(f"{name}: no base linear {module}")
            continue
        out_f, in_f = shape
        want = (rank, in_f) if ab == "lora_A" else (out_f, rank)
        if tuple(t.shape) != want:
            errors.append(f"{name}: shape {tuple(t.shape)} != {want}")
        if not torch.isfinite(t.float()).all():
            errors.append(f"{name}: non-finite values")
    missing = [f"{m}.{ab}" for m in base_shapes for ab in ("lora_A", "lora_B") if (m, ab) not in seen]
    if missing:
        errors.append(f"{len(missing)} base linears without LoRA, e.g. {missing[:3]}")
    mirrored = 0
    for i in kv_layers:
        pairs = [(f"{PREFIX}{i}.self_attn.k_proj.{ab}.weight", f"{PREFIX}{i}.self_attn.v_proj.{ab}.weight")
                 for ab in ("lora_A", "lora_B")]
        present = [v in tensors for _, v in pairs]
        if mirror:
            if not all(present):
                errors.append(f"layer {i}: k_eq_v mirror missing")
            elif all(torch.equal(tensors[k], tensors[v]) for k, v in pairs):
                mirrored += 1
            else:
                errors.append(f"layer {i}: v_proj LoRA differs from k_proj LoRA")
        elif any(present):
            errors.append(f"layer {i}: unexpected v_proj LoRA in a no-mirror adapter")
    want_n = expected_tensor_count(base_shapes, kv_layers, mirror)
    if len(tensors) != want_n:
        errors.append(f"{len(tensors)} tensors != expected {want_n}")
    nonzero_b = sum(bool(t.abs().sum() > 0) for n, t in tensors.items() if ".lora_B." in n)
    dtypes = sorted({str(t.dtype).replace("torch.", "") for t in tensors.values()})
    return {"ok": not errors, "errors": errors[:20], "tensors": len(tensors), "expected_tensors": want_n,
            "k_eq_v_layers": list(kv_layers), "mirrored_layers": mirrored, "rank": cfg.get("r"),
            "alpha": cfg.get("lora_alpha"), "nonzero_lora_B": nonzero_b, "dtypes": dtypes,
            "target_modules": cfg.get("target_modules"),
            "bytes": (adapter_dir / "adapter_model.safetensors").stat().st_size}


def strip_mirror(src_dir, dst_dir, kv_layers):
    """Copy an adapter without its k_eq_v v_proj mirror (the pre-10-16 export) for the serving comparison."""
    import shutil
    from safetensors import safe_open
    from safetensors.torch import save_file
    src_dir, dst_dir = Path(src_dir), Path(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    drop = {f"{PREFIX}{i}.self_attn.v_proj.{ab}.weight" for i in kv_layers for ab in ("lora_A", "lora_B")}
    with safe_open(str(src_dir / "adapter_model.safetensors"), "pt") as f:
        kept = {k: f.get_tensor(k) for k in f.keys() if k not in drop}
        meta = f.metadata()
    save_file(kept, str(dst_dir / "adapter_model.safetensors"), metadata=meta)
    shutil.copy2(src_dir / "adapter_config.json", dst_dir / "adapter_config.json")
    return len(kept)
