"""Pin the already qualified proxy profile using file hashes only."""
import json
import time
from pathlib import Path
from discovery import ROOT, HERE, digest, load, reference

def main():
    start=time.perf_counter()
    speed=ROOT/"runs/gguf-speed-20260925T173948298433Z/manifest.json"
    transport=ROOT/"runs/e03h-chat-adk-20260926T041949873127Z/manifest.json"
    transport_receipt=transport.with_name("receipt.json")
    hooks=ROOT/"runs/e03j-live-task-20260926T124404878683Z/manifest.json"
    t=load(transport); h=load(hooks); r=load(transport_receipt)
    assert r["installed_adk_fixture_gate_passed"] and r["qualified_control_matches"] and r["candidate_exact_repeat_matches"]
    runtime=ROOT/"official/local-compat-bundle/e03i-live-key-runtime"
    assets=[]
    for old,expected in t["artifact_sha256"].items():
        path=Path(old)
        if "e03h-chat-hook-runtime" in old:
            if path.name not in {"llama-server.exe","llama-server-impl.dll","llama.dll","ggml.dll","ggml-base.dll","ggml-cpu-alderlake.dll","ggml-cpu-cannonlake.dll","ggml-cuda.dll","ggml-rpc.dll","libomp.dll","cudart64_12.dll","cublas64_12.dll","cublasLt64_12.dll"}: continue
            path=runtime/path.name
            if path.name == "llama-server-impl.dll": expected=h["pinned_sha256"][str(path)]
        elif path.suffix != ".gguf": continue
        assert digest(path)==expected, path.name
        assets.append(reference(path))
    support=[]
    for name in ["e05_compaction_proxy.py","e03j_live_key_proxy.py","e03j_forward_decoder.py",
                 "e03i_offline_gate_audit.py","e03_live_key_proxy.py","e03_declared_key_grammar.py",
                 "e03_prefix_fidelity.py","http_capture_proxy.py","e03j_owned_process.py"]:
        support.append(reference(ROOT/"official/probes"/name))
    compat=load(ROOT/"benchmarks/sandbox-compat-v1.json")
    profiles={}
    tasks=load(HERE/"frozen-inputs.json")["tasks"]
    for name,profile in compat["profiles"].items():
        source=ROOT/profile["tasks_path"]
        assert digest(source)==next(t["task_source_sha256"] for t in tasks.values() if t["sandbox_profile"]==name)
        wheels=sorted((ROOT/profile["wheel_dir"]).glob("*.whl"))
        assert len(wheels)==profile["wheel_count"]
        profiles[name]={**profile,"task_source":reference(source),"wheels":[reference(p) for p in wheels]}
    command=load(speed)["command"]
    command[0]=str(runtime/"llama-server.exe")
    pinned={"runtime_comparison":"NEW_V28_BOTH_ARMS", "profile":load(speed)["profile"],
            "source_receipts":[reference(p) for p in [speed,transport,transport_receipt,hooks]],
            "assets":assets,"support":support,"command_template":command,
            "task_profiles":profiles,"image_tag":compat["derived_image_tag"],"image_id":compat["derived_image_id"],
            "compaction":{"compaction_interval":5,"overlap_size":2,"token_threshold":14336,"event_retention_size":5},
            "context_cache":{"min_tokens":2048,"ttl_seconds":1800,"cache_intervals":10},
            "constraints_enabled":False,"child_agents":False,
            "fidelity_limits":["Q4_0 GGUF is not hosted CT W4A16 checkpoint equivalence.",
                 "Windows llama.cpp CUDA/MTP is not hosted vLLM or L4 timing parity.",
                 "MTP may alter numerical sampling; retained local profile uses min_p 0.05.",
                 "Derived sandbox and curated FastAPI dependencies are local verifier profiles.",
                 "Development tasks are exposed; no private-set or cross-repository improvement is established."],
            "cpu_hash_seconds":time.perf_counter()-start,"real_model_requests":0}
    with (HERE/"runtime.json").open("x",encoding="utf-8") as stream:json.dump(pinned,stream,indent=2);stream.write("\n")
    print(json.dumps({"assets":len(assets),"support":len(support),"wheels":sum(len(p["wheels"]) for p in profiles.values()),"hash_seconds":pinned["cpu_hash_seconds"]}))

if __name__=="__main__":main()
