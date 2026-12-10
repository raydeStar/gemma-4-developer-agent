"""Adapter serving probe: does vLLM 0.19.1 apply our exported adapter the way transformers trained it?

    python probe_adapter.py ref   --stage DIR --model-dir DIR --adapter DIR --val val.jsonl --rank 32 --alpha 64 --out ref.json
    python probe_adapter.py serve --base-url http://127.0.0.1:8001/v1 --ref ref.json --val val.jsonl \
        --vllm-log vllm.log --out probe_report.json

ref (GPU, transformers, run before vLLM starts and exits to free the GPU): loads the served W4A16 checkpoint exactly as
train_qlora.py --base w4a16 does, applies the epoch adapter with the trainer's own LoraConfig (language-model linears
only), checks that every LoRA tensor loaded and that the only unused keys are the k_eq_v v_proj mirror (transformers has
no v_proj there: V comes from k_proj), and records per-token logprobs and top-1 tokens of one validation prefix, with
and without the adapter.

serve (vLLM OpenAI server with the adapters as LoRA modules): the same prefix through /v1/completions prompt_logprobs for
base, the adapter and the adapter without its mirror; then greedy completions on a few validation prompts. Reports
max/mean |logprob diff| and top-1 agreement vs transformers. Expected if the mirror is right: adapter-vs-transformers
differences at the level of base-vs-transformers kernel noise, and the no-mirror adapter visibly worse.
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


# ---------- case selection (CPU) ----------

def spans(labels):
    out, start = [], None
    for i, x in enumerate(labels):
        if x != -100 and start is None:
            start = i
        elif x == -100 and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(labels)))
    return out


def select_cases(val_path, lp_extra=2048, lp_max=8192, n_greedy=4):
    """Deterministic probe cases from the validation file (first windows only: they start at the system prompt).

    logprob case: the shortest-prefix first window, cut at its first assistant span + lp_extra tokens (<= lp_max).
    greedy cases: one first window per task (sorted task names), prompt cut at the start of its second assistant span
    (so the context holds a real tool result), reference = that span's trained tokens."""
    rows = []
    with open(val_path, encoding="utf-8") as fh:
        lines = list(fh)
    for k, line in enumerate(lines):
        r = json.loads(line)
        if r.get("window", 0) == 0:
            rows.append((k, r))
    assert rows, "no first-window validation rows"
    k, r = min(rows, key=lambda kr: (spans(kr[1]["labels"])[0][0], kr[1]["task"], kr[0]))
    n = min(len(r["input_ids"]), spans(r["labels"])[0][0] + lp_extra, lp_max)
    lp_case = {"row": k, "task": r["task"], "run": r.get("run"), "n_tokens": n, "input_ids": r["input_ids"][:n],
               "label_mask": [x != -100 for x in r["labels"][1:n]]}  # position t predicts token t+1
    greedy, seen = [], set()
    for k, r in sorted(rows, key=lambda kr: (kr[1]["task"], kr[0])):
        if r["task"] in seen or len(greedy) >= n_greedy:
            continue
        sp = spans(r["labels"])
        s, e = sp[1] if len(sp) > 1 else sp[0]
        greedy.append({"row": k, "task": r["task"], "prompt_ids": r["input_ids"][:s],
                       "reference_ids": r["input_ids"][s:e]})
        seen.add(r["task"])
    return lp_case, greedy


# ---------- comparisons (CPU) ----------

def compare(ref_lp, ref_top1, got_lp, got_top1, mask=None):
    idx = [i for i in range(min(len(ref_lp), len(got_lp))) if (mask is None or mask[i]) and got_lp[i] is not None]
    if not idx:
        return {"n": 0}
    d = sorted(abs(ref_lp[i] - got_lp[i]) for i in idx)
    return {"n": len(idx), "max_abs": round(d[-1], 5), "mean_abs": round(sum(d) / len(d), 5),
            "p99_abs": round(d[min(len(d) - 1, int(0.99 * len(d)))], 5),
            "top1_agree": round(sum(ref_top1[i] == got_top1[i] for i in idx) / len(idx), 5)}


def token_key(k):
    k = str(k)
    return int(k.split(":", 1)[1]) if k.startswith("token_id:") else int(k)


def parse_prompt_logprobs(prompt_logprobs, ids):
    """vLLM prompt_logprobs (entry t: {token: {logprob, rank, ...}} for token t given tokens < t; entry 0 is None) ->
    (lp, top1) aligned with transformers' position t-1."""
    lp, top1 = [], []
    for t in range(1, len(ids)):
        entry = prompt_logprobs[t] or {}
        table = {token_key(k): v for k, v in entry.items()}
        hit = table.get(ids[t])
        lp.append(hit["logprob"] if hit else None)
        ranked = [tok for tok, v in table.items() if v.get("rank") == 1]
        top1.append(ranked[0] if ranked else None)
    return lp, top1


def prefix_match(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


LOG_FLAGS = re.compile(r"warn|error|unexpected|missing|ignor|not found|unused|skipp|unsupported", re.I)


def scan_log(path):
    if not path or not Path(path).exists():
        return []
    return [line.rstrip()[:400] for line in Path(path).read_text(errors="replace").splitlines()
            if "lora" in line.lower() and LOG_FLAGS.search(line)][:60]


def verdict(cmp):
    """Heuristic readout, numbers decide: base-vs-transformers is the kernel-noise floor."""
    try:
        noise = cmp["base"]["labelled"]["mean_abs"]
        mir = cmp["rft"]["labelled"]["mean_abs"]
        nomir = cmp["rft_nomirror"]["labelled"]["mean_abs"]
    except (KeyError, TypeError):
        return "INCOMPLETE"
    if mir <= max(2.0 * noise, noise + 0.02) and nomir > mir:
        return "MIRROR_CONSISTENT"
    if mir > max(2.0 * noise, noise + 0.02):
        return "ADAPTER_MISMATCH"
    return "MIRROR_NOT_DISTINGUISHED"


# ---------- GPU / server parts ----------

def apply_adapter(model, adapter_dir, rank, alpha, tq):
    """The trainer's LoraConfig on `model`, then the exported adapter's tensors. Every LoRA parameter must load; the
    only unused file keys may be the k_eq_v v_proj mirror (transformers has no v_proj on those layers)."""
    import torch
    from peft import get_peft_model, set_peft_model_state_dict
    from safetensors.torch import load_file
    kv = tq.k_eq_v_layers(model.config.get_text_config())
    peft_model = get_peft_model(model, tq.lora_config(rank, alpha))
    sd = load_file(str(Path(adapter_dir) / "adapter_model.safetensors"))
    res = set_peft_model_state_dict(peft_model, sd)
    unexpected = sorted(getattr(res, "unexpected_keys", []) or [])
    missing = sorted(k for k in (getattr(res, "missing_keys", []) or []) if "lora_" in k)
    mirror_keys = {f"{tq.SAMPLE_PREFIX}{i}.self_attn.v_proj.{ab}.weight" for i in kv for ab in ("lora_A", "lora_B")}
    norm = sorted(k.replace(".default.", ".") for k in unexpected)
    params = dict(peft_model.named_parameters())
    lora_params = {k.replace(".default.", "."): p for k, p in params.items() if "lora_" in k}
    mismatched = [k for k, p in lora_params.items()
                  if k not in sd or not torch.equal(p.detach().cpu().to(sd[k].dtype), sd[k])]
    load = {"file_tensors": len(sd), "lora_params_in_model": len(lora_params), "n_missing": len(missing),
            "missing_lora_keys": missing[:5], "n_unexpected": len(unexpected), "unexpected_keys": norm[:4],
            "unexpected_are_exactly_mirror": set(norm) == mirror_keys, "n_mirror_expected": len(mirror_keys),
            "values_mismatched": mismatched[:5], "n_values_mismatched": len(mismatched), "k_eq_v_layers": kv}
    load["ok"] = (not missing and load["unexpected_are_exactly_mirror"] and not mismatched
                  and len(lora_params) + len(mirror_keys) == len(sd))
    return peft_model, load


def ref_mode(a):
    import torch
    sys.path.insert(0, a.stage)
    import train_qlora as tq
    t0 = time.time()
    lp_case, _ = select_cases(a.val)
    tq.install_banded_sliding_attention()
    model = tq.load_base(a.model_dir, "w4a16", "sdpa", {"": 0})
    model.config.use_cache = False
    model.eval()
    peft_model, load = apply_adapter(model, a.adapter, a.rank, a.alpha, tq)
    print("REF_LOAD", json.dumps(load), flush=True)
    backbone, head = tq.backbone_and_head(peft_model)
    cap = getattr(peft_model.config.get_text_config(), "final_logit_softcapping", None)
    ids = torch.tensor(lp_case["input_ids"], device="cuda")

    @torch.no_grad()
    def run():
        h = backbone(input_ids=ids[None], use_cache=False).last_hidden_state[0, :-1]
        lp, top1 = [], []
        for i in range(0, h.shape[0], 512):
            logits = head(h[i:i + 512]).float()
            if cap:
                logits = cap * torch.tanh(logits / cap)
            lsm = torch.log_softmax(logits, -1)
            tgt = ids[1 + i:1 + i + logits.shape[0]]
            lp += lsm.gather(1, tgt[:, None])[:, 0].tolist()
            top1 += lsm.argmax(-1).tolist()
        return lp, top1

    rft_lp, rft_top1 = run()
    with peft_model.disable_adapter():
        base_lp, base_top1 = run()
    out = {"case": {k: v for k, v in lp_case.items() if k not in ("input_ids", "label_mask")}, "load": load,
           "input_ids": lp_case["input_ids"], "label_mask": lp_case["label_mask"],
           "hf": {"base": {"lp": base_lp, "top1": base_top1}, "rft": {"lp": rft_lp, "top1": rft_top1}},
           "adapter_effect_hf": compare(base_lp, base_top1, rft_lp, rft_top1, lp_case["label_mask"]),
           "seconds": round(time.time() - t0, 1), "max_mem_gb": round(torch.cuda.max_memory_allocated() / 2 ** 30, 1)}
    Path(a.out).write_text(json.dumps(out))
    print("REF_DONE", json.dumps({"seconds": out["seconds"], "effect": out["adapter_effect_hf"]}), flush=True)
    return 0 if load["ok"] else 3


def post(base_url, path, body, timeout=600):
    req = urllib.request.Request(base_url.rstrip("/") + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()), None
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}: {e.read()[:600].decode(errors='replace')}"
    except Exception as e:  # recorded, not retried
        return None, f"{type(e).__name__}: {e}"[:600]


def serve_mode(a):
    ref = json.loads(Path(a.ref).read_text())
    ids, mask = ref["input_ids"], ref["label_mask"]
    _, greedy = select_cases(a.val)
    models = dict(m.split("=", 1) for m in a.models.split(","))  # role=served name
    report = {"case": ref["case"], "ref_load": ref["load"], "adapter_effect_hf": ref["adapter_effect_hf"],
              "models": models, "logprobs": {}, "errors": {}}
    vllm = {}
    for role, name in models.items():
        t0 = time.time()
        resp, err = post(a.base_url, "/completions", {"model": name, "prompt": ids, "max_tokens": 1,
                                                       "temperature": 0, "prompt_logprobs": 1})
        if err:
            report["errors"][f"logprobs/{role}"] = err
            continue
        lp, top1 = parse_prompt_logprobs(resp["choices"][0]["prompt_logprobs"], ids)
        vllm[role] = (lp, top1)
        report["logprobs"][role] = {"seconds": round(time.time() - t0, 1),
                                    "missing_positions": sum(x is None for x in lp)}
    hf = ref["hf"]
    cmp = {}
    for role, hf_role in (("base", "base"), ("rft", "rft"), ("rft_nomirror", "rft"), ("rft_e1", None)):
        if role in vllm and hf_role:
            lp, top1 = vllm[role]
            cmp[role] = {"vs_hf": hf_role,
                         "all": compare(hf[hf_role]["lp"], hf[hf_role]["top1"], lp, top1),
                         "labelled": compare(hf[hf_role]["lp"], hf[hf_role]["top1"], lp, top1, mask)}
    if "base" in vllm and "rft" in vllm:
        cmp["adapter_effect_vllm"] = compare(*vllm["base"], *vllm["rft"], mask)
    report["vllm_vs_transformers"] = cmp
    report["verdict"] = verdict(cmp)
    report["greedy"] = []
    for case in greedy:
        row = {"task": case["task"], "row": case["row"], "prompt_tokens": len(case["prompt_ids"]),
               "reference_tokens": len(case["reference_ids"])}
        for role, name in models.items():
            if role == "rft_nomirror":
                continue
            resp, err = post(a.base_url, "/completions", {
                "model": name, "prompt": case["prompt_ids"], "max_tokens": a.greedy_tokens, "temperature": 0,
                "logprobs": 1, "return_tokens_as_token_ids": True})
            if err:
                row[role] = {"error": err}
                continue
            ch = resp["choices"][0]
            toks = [token_key(t) for t in (ch.get("logprobs") or {}).get("tokens") or []]
            row[role] = {"tokens": len(toks), "finish": ch.get("finish_reason"),
                         "prefix_match_vs_trained": prefix_match(toks, case["reference_ids"]),
                         "text_head": (ch.get("text") or "")[:500]}
        report["greedy"].append(row)
    report["vllm_log_lora_flags"] = scan_log(a.vllm_log)
    Path(a.out).write_text(json.dumps(report, indent=1))
    lines = [f"# Adapter serving probe: {report['verdict']}", "",
             f"case {report['case']}", f"transformers load: {json.dumps(report['ref_load'])}",
             f"adapter effect (transformers, labelled): {json.dumps(report['adapter_effect_hf'])}", ""]
    for role, c in cmp.items():
        lines.append(f"- {role}: {json.dumps(c)}")
    lines += ["", "greedy (prefix match with the trained continuation, tokens):"]
    for g in report["greedy"]:
        lines.append("- " + g["task"] + ": " + ", ".join(
            f"{r}={g[r].get('prefix_match_vs_trained', 'ERR')}/{g['reference_tokens']}"
            for r in models if r in g))
    lines += ["", f"errors: {json.dumps(report['errors'])}", f"vLLM LoRA log flags: {len(report['vllm_log_lora_flags'])}"]
    lines += report["vllm_log_lora_flags"][:20]
    Path(a.out).with_suffix(".md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines), flush=True)
    return 0 if report["verdict"] == "MIRROR_CONSISTENT" and not report["errors"] else 4


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["ref", "serve"])
    ap.add_argument("--stage")
    ap.add_argument("--model-dir")
    ap.add_argument("--adapter")
    ap.add_argument("--val", required=True)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--alpha", type=int, default=64)
    ap.add_argument("--ref")
    ap.add_argument("--base-url", default="http://127.0.0.1:8001/v1")
    ap.add_argument("--models", default="base=base,rft=rft_e2,rft_nomirror=rft_e2_nomirror,rft_e1=rft_e1")
    ap.add_argument("--greedy-tokens", type=int, default=256)
    ap.add_argument("--vllm-log")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    return ref_mode(a) if a.mode == "ref" else serve_mode(a)


if __name__ == "__main__":
    sys.exit(main())
