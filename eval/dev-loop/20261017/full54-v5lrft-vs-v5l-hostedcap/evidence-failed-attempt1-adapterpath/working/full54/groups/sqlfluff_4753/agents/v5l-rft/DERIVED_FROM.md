v5l-rft = v5l-bflimits (byte-identical prompts, configs, eval_config, skills; the bundle that generated the RFT
trajectories, eval/lora-rft-20261016/dataset-v2 v5l-a__*) + `adapter: rft` in agent.yaml.
The adapter (adapters/rft/adapter_config.json + adapter_model.safetensors) is not here yet: it is one epoch of the
RFT training run (eval/lora-rft-20261016/train-launch), published as flat files rft_r32_e<N>__adapter_config.json /
__adapter_model.safetensors in the private dataset raydestar/gemma-lora-rft-adapters-20261017. For the bench, pass it
with "adapter_sources": {"v5l-rft": {"rft": "rft_r32_e<N>"}} and pin "adapter_sha256"; for a hand-built bundle, copy
the two files in and delete adapters/rft/PLACEHOLDER.md.
Intended use: paired full54, v5l-rft vs v5l-bflimits at time_scale 1.0. Evaluation only; no upload without owner approval.
