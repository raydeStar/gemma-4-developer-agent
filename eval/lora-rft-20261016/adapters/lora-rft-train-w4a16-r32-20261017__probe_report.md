# Adapter serving probe: INCOMPLETE

case {'row': 25, 'task': 'wtforms_808', 'run': 'v5l-a', 'n_tokens': 5862}
transformers load: {"file_tensors": 840, "lora_params_in_model": 820, "n_missing": 0, "missing_lora_keys": [], "n_unexpected": 20, "unexpected_keys": ["base_model.model.model.language_model.layers.11.self_attn.v_proj.lora_A.weight", "base_model.model.model.language_model.layers.11.self_attn.v_proj.lora_B.weight", "base_model.model.model.language_model.layers.17.self_attn.v_proj.lora_A.weight", "base_model.model.model.language_model.layers.17.self_attn.v_proj.lora_B.weight"], "unexpected_are_exactly_mirror": true, "n_mirror_expected": 20, "values_mismatched": [], "n_values_mismatched": 0, "k_eq_v_layers": [5, 11, 17, 23, 29, 35, 41, 47, 53, 59], "ok": true}
adapter effect (transformers, labelled): {"n": 1267, "max_abs": 9.91566, "mean_abs": 0.09824, "p99_abs": 0.92315, "top1_agree": 0.97869}


greedy (prefix match with the trained continuation, tokens):
- RDT_963: base=ERR/55, rft=ERR/55, rft_e1=ERR/55
- jinja_1449: base=ERR/126, rft=ERR/126, rft_e1=ERR/126
- narwhals_1914: base=ERR/62, rft=ERR/62, rft_e1=ERR/62
- polyfactory_522: base=ERR/193, rft=ERR/193, rft_e1=ERR/193

errors: {"logprobs/base": "HTTP 500: {\"error\":{\"message\":\"EngineCore encountered an issue. See stack trace (above) for the root cause.\",\"type\":\"InternalServerError\",\"param\":null,\"code\":500}}", "logprobs/rft": "HTTP 500: {\"error\":{\"message\":\"EngineCore encountered an issue. See stack trace (above) for the root cause.\",\"type\":\"InternalServerError\",\"param\":null,\"code\":500}}", "logprobs/rft_nomirror": "HTTP 500: {\"error\":{\"message\":\"EngineCore encountered an issue. See stack trace (above) for the root cause.\",\"type\":\"InternalServerError\",\"param\":null,\"code\":500}}", "logprobs/rft_e1": "HTTP 500: {\"error\":{\"message\":\"EngineCore encountered an issue. See stack trace (above) for the root cause.\",\"type\":\"InternalServerError\",\"param\":null,\"code\":500}}"}
vLLM LoRA log flags: 4
(EngineCore pid=96057) WARNING 10-18 00:31:48 [utils.py:267] Using default LoRA kernel configs
(EngineCore pid=96057) ERROR 10-18 00:32:40 [dump_input.py:72] Dumping input data for V1 LLM engine (v0.19.1) with config: model='/content/model-w4a16', speculative_config=None, tokenizer='/content/model-w4a16', skip_tokenizer_init=False, tokenizer_mode=auto, revision=None, tokenizer_revision=None, trust_remote_code=False, dtype=torch.bfloat16, max_seq_len=32768, download_dir=None, load_format=aut
(EngineCore pid=96057) ERROR 10-18 00:32:40 [dump_input.py:79] Dumping scheduler output for model execution: SchedulerOutput(scheduled_new_reqs=[NewRequestData(req_id=cmpl-a070a808f5a88265-0-8f8df390,prompt_token_ids_len=5862,prefill_token_ids_len=None,mm_features=[],sampling_params=SamplingParams(n=1, presence_penalty=0.0, frequency_penalty=0.0, repetition_penalty=1.0, temperature=0.0, top_p=1.0,
(EngineCore pid=96057) ERROR 10-18 00:32:40 [dump_input.py:81] Dumping scheduler stats: SchedulerStats(num_running_reqs=1, num_waiting_reqs=0, step_counter=0, current_wave=0, kv_cache_usage=0.10718267240006374, encoder_cache_usage=0.0, prefix_cache_stats=PrefixCacheStats(reset=False, requests=0, queries=0, hits=0, preempted_requests=0, preempted_queries=0, preempted_hits=0), connector_prefix_cache
