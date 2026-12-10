bf-tools36-lora = bf-tools36 v2 (prompts, configs, eval_config unchanged) + `adapter: sft` in agent.yaml.
The adapter itself (adapters/sft/adapter_config.json + adapter_model.safetensors) comes from the LoRA pilot
(dev/lora/train_qlora.py via dev/colab/gemma_lora_train.ipynb, published to raydestar/gemma-lora-adapters) and is
copied in by the GPU bench's "adapter_sources" option. Evaluation only; no upload without owner approval.
