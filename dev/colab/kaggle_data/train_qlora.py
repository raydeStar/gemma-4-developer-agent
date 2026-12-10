"""QLoRA SFT of Gemma 4 31B on our rendered agent trajectories, producing a vLLM-loadable PEFT adapter.

Input: rendered JSONL from dev/lora/render_sft.py ({"input_ids": [...], "labels": [...]}; labels -100 outside the
assistant spans, already in the exact hosted chat format). Output: <out>/epoch<N>/adapter_config.json + adapter_model.safetensors (one checkpoint per epoch)
with tensor names like the competition's sample adapter (base_model.model.model.language_model.layers.N.self_attn.q_proj
.lora_A.weight), ready for <bundle>/adapters/<name>/ and `adapter: <name>` in agent.yaml (max rank 128, bundle < 3 GiB).

GPU run (Colab A100 80 GB or similar; needs torch, transformers >= 5, peft >= 0.21, bitsandbytes, accelerate):
    python dev/lora/train_qlora.py --model <HF id or local dir> --train eval/lora/rendered_sft_v3_train.jsonl \
        --val eval/lora/rendered_sft_v3_val.jsonl --out adapters/sft_v3 [--rank 64 --alpha 64 --lr 1e-4 --epochs 2]
Defaults follow the owner's research (2026-10-10, research/lora-research-2026-10-10.md): rank 64 primary (SWE-Gym's
32B policy LoRA), rank 32 challenger; 2-3 epochs with a checkpoint each; LR sweep 1e-4 / 3e-4.
CPU checks (no weights, no GPU):
    python dev/lora/train_qlora.py --check-names --config official/model/weights-v2/config.json
    python dev/lora/train_qlora.py --smoke --config official/model/weights-v2/config.json --train <rendered> --val <rendered>

Base model choice: the served gemma-4-31b-it-qat-w4a16-ct names google/gemma-4-31B-it-qat-q4_0-unquantized as its
base (model card in official/model/weights-v2/README.md): the half-precision QAT weights, public and not gated on HF
(checked 2026-10-10). Train on those (--model google/gemma-4-31B-it-qat-q4_0-unquantized); they quantize to what
serves with less drift than the canonical bf16 google/gemma-4-31B-it. Still check held-out tasks before trusting it.

Memory plan at 32K tokens: 4-bit base ~18 GB + checkpointed layer inputs ~21 GB (60 x 32K x 5376 x bf16) + transient
recompute. The loss never materializes full-vocabulary logits for the whole sequence: only labelled positions,
in checkpointed chunks (262,144-word vocabulary; final logit softcap 30 as in the model config).
"""

import argparse
import json
import math
import random
import re
import time
from pathlib import Path

import torch
import torch.nn.functional as F
from torch.utils.checkpoint import checkpoint

SAMPLE_PREFIX = "base_model.model.model.language_model.layers."  # tensor-name prefix of the organizers' sample adapter
TARGETS = r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)"  # text layers only


def banded_sliding_sdpa(module, query, key, value, window, scaling):
    """Exact causal sliding-window attention (key distance 0..window-1) at O(L * 2w) instead of dense O(L^2).

    Gemma 4's 50 sliding layers otherwise run dense SDPA under a mask (7.0 of 9.2 s per 12.9K-token forward on an
    A100). Queries go in blocks of `window`; block c attends to keys of blocks c-1 and c through one static
    (window x 2*window) band mask; block 0 is plain causal attention. Same math, about 1/8 of the work at 16K.
    Returns the layout transformers' sdpa_attention_forward returns: (batch, seq, heads, head_dim).
    """
    groups = getattr(module, "num_key_value_groups", 1)
    if groups > 1:
        key = key.repeat_interleave(groups, dim=1)
        value = value.repeat_interleave(groups, dim=1)
    b, h, n_tok, d = query.shape
    w = window
    n = -(-n_tok // w)
    pad = n * w - n_tok
    if pad:
        query, key, value = (F.pad(x, (0, 0, 0, pad)) for x in (query, key, value))
    out0 = F.scaled_dot_product_attention(query[:, :, :w], key[:, :, :w], value[:, :, :w], is_causal=True, scale=scaling)
    outs = [out0]
    if n > 1:
        qc = query[:, :, w:].reshape(b, h * (n - 1), w, d)
        kw = key.unfold(2, 2 * w, w).transpose(-1, -2).reshape(b, h * (n - 1), 2 * w, d)
        vw = value.unfold(2, 2 * w, w).transpose(-1, -2).reshape(b, h * (n - 1), 2 * w, d)
        j = torch.arange(w, device=query.device)[:, None]
        m = torch.arange(2 * w, device=query.device)[None, :]
        band = (m > j) & (m <= j + w)  # key global = (c-1)w + m, query = cw + j: distance w + j - m in [0, w-1]
        rest = F.scaled_dot_product_attention(qc, kw, vw, attn_mask=band, scale=scaling)
        outs.append(rest.reshape(b, h, (n - 1) * w, d))
    out = torch.cat(outs, dim=2)[:, :, :n_tok]
    return out.transpose(1, 2).contiguous()


def install_banded_sliding_attention():
    """Route sliding-window layers (head_dim <= 256) to banded_sliding_sdpa; everything else keeps transformers' SDPA."""
    from transformers import AttentionInterface
    from transformers.integrations.sdpa_attention import sdpa_attention_forward

    def router(module, query, key, value, attention_mask, dropout=0.0, scaling=None, sliding_window=None, **kwargs):
        if sliding_window and dropout == 0.0 and query.shape[2] > sliding_window and query.shape[0] == 1:
            return banded_sliding_sdpa(module, query, key, value, sliding_window, scaling), None
        return sdpa_attention_forward(module, query, key, value, attention_mask, dropout=dropout, scaling=scaling,
                                      sliding_window=sliding_window, **kwargs)

    AttentionInterface.register("sdpa", router)


def load_rows(path, max_len):
    rows, skipped = [], 0
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        if len(r["input_ids"]) > max_len:
            skipped += 1
            continue
        rows.append((torch.tensor(r["input_ids"]), torch.tensor(r["labels"])))
    print(f"{path}: {len(rows)} examples ({skipped} over {max_len} tokens skipped)", flush=True)
    return rows


def lora_config(rank, alpha):
    from peft import LoraConfig
    return LoraConfig(r=rank, lora_alpha=alpha, lora_dropout=0.0, bias="none", target_modules=TARGETS,
                      task_type="CAUSAL_LM")


def backbone_and_head(peft_model):
    inner = peft_model.base_model.model  # the transformers model, LoRA layers injected in place
    return inner.model, inner.lm_head


def chunk_loss(h, tgt, head, cap):
    logits = head(h).float()
    if cap:
        logits = cap * torch.tanh(logits / cap)
    return F.cross_entropy(logits, tgt, reduction="sum")


def example_loss(backbone, head, cap, ids, labels, device, chunk=2048):
    """Mean next-token loss over labelled positions (assistant tokens), without full-sequence logits."""
    ids, labels = ids.to(device), labels.to(device)
    h = backbone(input_ids=ids[None], use_cache=False).last_hidden_state[0, :-1]
    tgt = labels[1:]
    keep = (tgt != -100).nonzero().squeeze(-1)
    h, tgt = h[keep], tgt[keep]
    total = h.new_zeros((), dtype=torch.float32)
    for i in range(0, len(keep), chunk):
        total = total + checkpoint(chunk_loss, h[i:i + chunk], tgt[i:i + chunk], head, cap, use_reentrant=False)
    return total / max(1, len(keep)), len(keep)


@torch.no_grad()
def evaluate(backbone, head, cap, rows, device):
    tot, n = 0.0, 0
    for ids, labels in rows:
        loss, k = example_loss(backbone, head, cap, ids, labels, device)
        tot, n = tot + loss.item() * k, n + k
    return tot / max(1, n)


def finalize_adapter(out, base_name):
    """Match the sample adapter's metadata and check tensor names (vLLM maps LoRA weights by these names)."""
    from safetensors import safe_open
    with safe_open(str(Path(out) / "adapter_model.safetensors"), "pt") as f:
        names = list(f.keys())
    cfg_path = Path(out) / "adapter_config.json"
    cfg = json.loads(cfg_path.read_text())
    cfg["base_model_name_or_path"] = base_name
    cfg["inference_mode"] = True
    # The sample adapter lists module names; PEFT writes our regex. Use the names actually present in the weights.
    cfg["target_modules"] = sorted({n.split(".lora_")[0].split(".")[-1] for n in names})
    cfg_path.write_text(json.dumps(cfg, indent=2))
    bad = [n for n in names if not n.startswith(SAMPLE_PREFIX)]
    size = (Path(out) / "adapter_model.safetensors").stat().st_size
    print(json.dumps({"tensors": len(names), "bad_names": bad[:5], "bytes": size, "rank": cfg["r"],
                      "target_modules": cfg["target_modules"]}), flush=True)
    assert not bad, "adapter tensor names do not match the sample adapter's layout"


def check_names(config_path, rank):
    """Build the full model on the meta device (no memory), apply LoRA, print the adapter tensor names."""
    from accelerate import init_empty_weights
    from peft import get_peft_model
    from transformers import AutoConfig, AutoModelForImageTextToText
    cfg = AutoConfig.from_pretrained(str(Path(config_path).parent))
    with init_empty_weights():
        model = AutoModelForImageTextToText.from_config(cfg)
    model = get_peft_model(model, lora_config(rank, rank))
    names = [n for n, _ in model.named_parameters() if "lora_" in n]
    mods = sorted({re.sub(r"\.lora_[AB].*", "", n).split(".")[-1] for n in names})
    shapes = {n: tuple(p.shape) for n, p in model.named_parameters() if "layers.5." in n and "lora_" in n}
    trainable = sum(p.numel() for n, p in model.named_parameters() if "lora_" in n)
    print(json.dumps({"lora_tensors": len(names), "modules": mods, "first": names[:2],
                      "all_language_model": all(".language_model.layers." in n for n in names),
                      "trainable_params": trainable, "adapter_bytes_bf16": trainable * 2,
                      "layer5_shapes(full attention)": shapes}, indent=1))
    # PEFT saves without the adapter-name segment ("default"); the sample adapter's prefix must then match.
    saved = [n.replace(".default", "") for n in names]
    assert all(n.startswith(SAMPLE_PREFIX) for n in saved), saved[:3]
    print("names OK: saved tensors will start with", SAMPLE_PREFIX)


def check_banded(config_path):
    """CPU exactness check: tiny Gemma 4 (window 16, 2 sliding layers per global like the real model's pattern),
    same weights and input, original SDPA vs the banded router; loss and LoRA gradients must match."""
    import copy
    from peft import get_peft_model
    from transformers import AutoConfig, AutoModelForImageTextToText, AttentionInterface
    from transformers.integrations.sdpa_attention import sdpa_attention_forward
    torch.manual_seed(0)
    cfg = AutoConfig.from_pretrained(str(Path(config_path).parent))
    t = cfg.text_config
    t.hidden_size, t.intermediate_size, t.num_hidden_layers = 64, 128, 6
    t.num_attention_heads, t.num_key_value_heads, t.num_global_key_value_heads = 4, 2, 1
    t.head_dim, t.global_head_dim, t.sliding_window = 16, 32, 16
    t.layer_types = t.layer_types[:6]
    for sub in ("vision_config", "audio_config"):
        s = getattr(cfg, sub, None)
        if s is not None:
            for k, v in (("hidden_size", 32), ("intermediate_size", 64), ("num_hidden_layers", 1),
                         ("num_attention_heads", 2), ("num_key_value_heads", 1), ("head_dim", 16)):
                if hasattr(s, k):
                    setattr(s, k, v)
    cfg.text_config._attn_implementation = "sdpa"
    base = AutoModelForImageTextToText.from_config(cfg, attn_implementation="sdpa").float()
    ids = torch.randint(10, 5000, (157,))  # not a multiple of the window
    labels = ids.clone()
    labels[:60] = -100
    results = []
    for banded in (False, True):
        if banded:
            install_banded_sliding_attention()
        else:
            AttentionInterface.register("sdpa", sdpa_attention_forward)
        torch.manual_seed(1)
        model = get_peft_model(copy.deepcopy(base), lora_config(8, 16))
        for n, p in model.named_parameters():  # non-zero B so LoRA gradients flow everywhere
            if "lora_B" in n:
                torch.nn.init.normal_(p, std=0.02)
        backbone, head = backbone_and_head(model)
        loss, _ = example_loss(backbone, head, t.final_logit_softcapping, ids, labels, "cpu", chunk=64)
        loss.backward()
        grads = {n: p.grad.clone() for n, p in model.named_parameters() if p.grad is not None}
        results.append((loss.item(), grads))
    (l0, g0), (l1, g1) = results
    gdiff = max((g0[n] - g1[n]).abs().max().item() for n in g0)
    gscale = max(g0[n].abs().max().item() for n in g0)
    print(json.dumps({"loss_sdpa": l0, "loss_banded": l1, "loss_abs_diff": abs(l0 - l1),
                      "max_grad_abs_diff": gdiff, "max_grad_abs": gscale, "grad_tensors": len(g0)}))
    assert abs(l0 - l1) < 1e-4 and gdiff < 1e-4 * max(1.0, gscale), "banded attention differs from SDPA"
    print("banded attention matches SDPA")


def smoke(config_path, train_path, val_path, out):
    """Tiny randomly initialized Gemma 4 (same classes, shrunk sizes) on CPU: loss must fall, adapter must save."""
    from peft import get_peft_model
    from transformers import AutoConfig, AutoModelForImageTextToText
    torch.manual_seed(0)
    cfg = AutoConfig.from_pretrained(str(Path(config_path).parent))
    t = cfg.text_config
    t.hidden_size, t.intermediate_size, t.num_hidden_layers = 64, 128, 6
    t.num_attention_heads, t.num_key_value_heads, t.num_global_key_value_heads = 2, 1, 1
    t.head_dim, t.global_head_dim, t.sliding_window = 16, 32, 64
    t.layer_types = t.layer_types[:6]
    for sub in ("vision_config", "audio_config"):
        s = getattr(cfg, sub, None)
        if s is not None:
            for k, v in (("hidden_size", 32), ("intermediate_size", 64), ("num_hidden_layers", 1),
                         ("num_attention_heads", 2), ("num_key_value_heads", 1), ("head_dim", 16)):
                if hasattr(s, k):
                    setattr(s, k, v)
    model = AutoModelForImageTextToText.from_config(cfg).float()
    model = get_peft_model(model, lora_config(8, 16))
    backbone, head = backbone_and_head(model)
    cap = getattr(t, "final_logit_softcapping", None)
    def window(ids, lab, n=384):  # a short slice that ends inside the first assistant span (so it has labels)
        first = int((lab != -100).nonzero()[0])
        lo = max(0, first + 96 - n)
        return ids[lo:lo + n], lab[lo:lo + n]
    rows = [window(*r) for r in load_rows(train_path, 10 ** 9)[:2]]
    val = [window(*r) for r in load_rows(val_path, 10 ** 9)[:1]]
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=5e-3)
    before = evaluate(backbone, head, cap, rows, "cpu")
    for step in range(8):
        for ids, lab in rows:
            loss, _ = example_loss(backbone, head, cap, ids, lab, "cpu", chunk=64)
            loss.backward()
        opt.step()
        opt.zero_grad()
    after = evaluate(backbone, head, cap, rows, "cpu")
    print(json.dumps({"train_loss_before": round(before, 4), "train_loss_after": round(after, 4),
                      "val_loss": round(evaluate(backbone, head, cap, val, "cpu"), 4)}), flush=True)
    assert after < before, "loss did not fall on the smoke examples"
    model.save_pretrained(out)
    finalize_adapter(out, "google/gemma-4-31b-it-qat-w4a16-ct")
    print("smoke OK", flush=True)


def train(a):
    from peft import get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoModelForImageTextToText, BitsAndBytesConfig
    random.seed(a.seed)
    torch.manual_seed(a.seed)
    train_rows, val_rows = load_rows(a.train, a.max_len), load_rows(a.val, a.max_len) if a.val else []
    quant = None if a.no_4bit else BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                       bnb_4bit_use_double_quant=True,
                                                       bnb_4bit_compute_dtype=torch.bfloat16)
    if a.attention == "banded":
        install_banded_sliding_attention()
    model = AutoModelForImageTextToText.from_pretrained(a.model, quantization_config=quant, dtype=torch.bfloat16,
                                                        attn_implementation=a.attn, device_map={"": 0})
    model.config.use_cache = False
    if quant is not None:
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True,
                                                gradient_checkpointing_kwargs={"use_reentrant": False})
    else:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()
    model = get_peft_model(model, lora_config(a.rank, a.alpha))
    model.print_trainable_parameters()
    backbone, head = backbone_and_head(model)
    cap = getattr(model.config.get_text_config(), "final_logit_softcapping", None)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.0, betas=(0.9, 0.999))
    steps = math.ceil(len(train_rows) * a.epochs / a.grad_accum)
    warm = max(1, int(steps * a.warmup))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: (s + 1) / warm if s < warm else 0.5 * (1 + math.cos(math.pi * (s - warm) / max(1, steps - warm))))
    log = {"args": vars(a), "steps": steps, "history": []}
    model.eval()
    if a.val_loss_start is not None:  # already measured (a full validation pass costs ~10-20 min on an A100)
        log["val_loss_start"] = a.val_loss_start
    else:
        log["val_loss_start"] = evaluate(backbone, head, cap, val_rows, "cuda") if val_rows else None
    print(f"val loss at start: {log['val_loss_start']}", flush=True)
    model.train()
    order = [i for _ in range(math.ceil(a.epochs)) for i in random.sample(range(len(train_rows)), len(train_rows))]
    order = order[:int(len(train_rows) * a.epochs)]
    t0, step = time.time(), 0
    for k, i in enumerate(order):
        ids, labels = train_rows[i]
        loss, n = example_loss(backbone, head, cap, ids, labels, "cuda")
        if n:  # render_sft guarantees assistant tokens, but never call backward on an empty loss
            (loss / a.grad_accum).backward()
        if (k + 1) % a.grad_accum == 0 or k + 1 == len(order):
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            row = {"step": step, "loss": round(loss.item(), 4), "tokens": n, "lr": sched.get_last_lr()[0],
                   "elapsed_s": round(time.time() - t0), "max_mem_gb": round(torch.cuda.max_memory_allocated() / 2 ** 30, 1)}
            log["history"].append(row)
            print(json.dumps(row), flush=True)
        # Checkpoint at every epoch boundary: pick the checkpoint by held-out agent tasks, not by loss (SWE-Lego saw
        # max-turn failures spike after epoch 1 before later epochs improved end-to-end resolution).
        if (k + 1) % len(train_rows) == 0 or k + 1 == len(order):
            epoch = math.ceil((k + 1) / len(train_rows))
            model.eval()
            val_loss = evaluate(backbone, head, cap, val_rows, "cuda") if val_rows else None
            log.setdefault("epochs", []).append({"epoch": epoch, "val_loss": val_loss, "step": step})
            print(f"epoch {epoch}: val loss {val_loss}", flush=True)
            out = Path(a.out) / f"epoch{epoch}"
            model.save_pretrained(out)
            finalize_adapter(out, a.base_name)
            (Path(a.out) / "train_log.json").write_text(json.dumps(log, indent=1))
            if a.on_epoch:  # e.g. upload the checkpoint right away, so a lost session keeps finished epochs
                import subprocess
                rc = subprocess.run(a.on_epoch.format(dir=out, epoch=epoch), shell=True).returncode
                print(f"on-epoch command exit code {rc}", flush=True)
            model.train()
    log["val_loss_end"] = log["epochs"][-1]["val_loss"] if log.get("epochs") else None
    (Path(a.out) / "train_log.json").write_text(json.dumps(log, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--config", default="official/model/weights-v2/config.json")
    ap.add_argument("--train")
    ap.add_argument("--val")
    ap.add_argument("--out", default="adapters/sft")
    ap.add_argument("--rank", type=int, default=64)
    ap.add_argument("--alpha", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--warmup", type=float, default=0.1)
    ap.add_argument("--max-len", type=int, default=32768)
    ap.add_argument("--attn", default="sdpa", help="sdpa (FlashAttention-2 cannot do the 512-wide global heads)")
    ap.add_argument("--no-4bit", action="store_true", help="bf16 base (needs ~70 GB for the weights alone)")
    ap.add_argument("--base-name", default="google/gemma-4-31b-it-qat-w4a16-ct")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--val-loss-start", type=float, help="skip the starting validation pass; record this value")
    ap.add_argument("--on-epoch", help="shell command run after each epoch checkpoint; {dir} and {epoch} are filled in")
    ap.add_argument("--check-names", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--check-banded", action="store_true", help="CPU exactness check of the banded sliding attention")
    ap.add_argument("--attention", default="banded", choices=["banded", "sdpa"],
                    help="banded: exact O(L*w) sliding-window attention for the sliding layers (default); sdpa: dense")
    a = ap.parse_args()
    if a.check_banded:
        check_banded(a.config)
        return
    if a.check_names:
        check_names(a.config, a.rank)
    elif a.smoke:
        smoke(a.config, a.train, a.val, a.out)
    else:
        train(a)


if __name__ == "__main__":
    main()
