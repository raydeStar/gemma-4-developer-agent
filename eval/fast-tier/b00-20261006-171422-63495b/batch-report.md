# TIER1-PROXY first B00 baseline batch

Status: STOPPED.

Completed: TIER0.

Exact blocker: `SERVER_CRASH: 'C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\gguf-standin\gemma-4-31B_q4_0-it.gguf'
0.00.532.410 W load: control-looking token:     50 '<|tool_response>' was not control-type; this is probably a bug in the model. its type will be overridden
0.00.532.680 W load: control-looking token:    212 '</s>' was not control-type; this is probably a bug in the model. its type will be overridden
0.00.567.585 W load: special_eog_ids contains '<|tool_response>', removing '</s>' token from EOG list
0.06.160.299 I cmn          init: llama threadpool init, n_threads = 8
0.06.329.076 I common_speculative_init_result: loading draft model 'C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\gguf-standin\qat-assistant-q4_0.gguf'
0.06.696.263 W load: control-looking token:     50 '<|tool_response>' was not control-type; this is probably a bug in the model. its type will be overridden
0.06.696.534 W load: control-looking token:    212 '</s>' was not control-type; this is probably a bug in the model. its type will be overridden
0.06.724.448 W load: special_eog_ids contains '<|tool_response>', removing '</s>' token from EOG list
0.06.799.289 E llama_model_load: error loading model: invalid vector subscript
0.06.799.299 E llama_model_load_from_file_impl: failed to load model
0.06.799.301 E common_speculative_init_result: failed to load draft model, 'C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\gguf-standin\qat-assistant-q4_0.gguf'
0.06.799.303 E srv    load_model: failed to load draft model, 'C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\gguf-standin\qat-assistant-q4_0.gguf'
0.06.799.309 I srv   operator (): operator (): cleaning up before exit...
0.06.800.704 E srv  llama_server: exiting due to model loading error
`

| Variant | Episodes | Resolved | Rate | Paired delta | Discordants | Exact McNemar p |
|---|---:|---:|---:|---:|---:|---:|
| B00 | 0 | 0 | NOT_RUN | — | — | — |

Elapsed: 46.84 seconds. Episodes/hour: NOT_MEASURED.

Cleanup: {"owned_ids_remaining": [], "cleanup_verified": true, "retained_files": true}. Frozen files unchanged: True.

These local dev outcomes do not establish hosted lift. No Kaggle submission occurred.
