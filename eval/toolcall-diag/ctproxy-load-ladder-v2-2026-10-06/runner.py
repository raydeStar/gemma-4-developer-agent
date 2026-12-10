"""CT-PROXY ladder runner. Imports perform no startup, model calls or writes."""


def emit(state):
    import json
    import os
    print('\nCTP_EVENT ' + json.dumps({'runner_pid': os.getpid(), 'state': state}), flush=True)


def spawn_probe(queue):
    import os
    queue.put({'pid': os.getpid(), 'module_name': __name__, 'startup_calls': 0, 'receipt_writes': 0})


def inspect_loaded_model(model):
    """Return scalar metadata only; retain no parameter/tensor objects."""
    from vllm.model_executor.models.utils import StageMissingLayer
    result = {
        'vision_tower_skipped': isinstance(model.vision_tower, StageMissingLayer),
        'vision_projection_skipped': isinstance(model.embed_vision, StageMissingLayer),
        'audio_absent': model.audio_tower is None,
        'missing_text_meta_parameters': [], 'text_parameter_names': [],
        'parameter_devices_numel': {}, 'packed_text_parameter_count': 0,
        'coverage_hook': 'REMOVED_ENTIRELY; default V25 worker and loader',
    }
    assert result['vision_tower_skipped'] and result['vision_projection_skipped'] and result['audio_absent']
    for name, parameter in model.language_model.named_parameters():
        result['text_parameter_names'].append(name)
        device = str(parameter.device)
        result['parameter_devices_numel'][device] = result['parameter_devices_numel'].get(device, 0) + parameter.numel()
        if parameter.is_meta:
            result['missing_text_meta_parameters'].append(name)
        if 'weight_packed' in name:
            result['packed_text_parameter_count'] += 1
        if name in ('model.embed_tokens.weight', 'lm_head.weight'):
            result[name] = {'shape': list(parameter.shape), 'dtype': str(parameter.dtype), 'device': device}
    # The model retains its own parameters; this inspection retains only metadata.
    del parameter
    assert result['text_parameter_names'] and result['packed_text_parameter_count']
    assert not result['missing_text_meta_parameters']
    assert 'model.embed_tokens.weight' in result
    return result


def synthetic_check():
    import json
    import multiprocessing
    import os
    parent_pid = os.getpid()
    calls = [parent_pid]  # One synthetic constructor, with no GPU framework import.
    context = multiprocessing.get_context('spawn')
    queue = context.Queue()
    child = context.Process(target=spawn_probe, args=(queue,))
    child.start()
    result = queue.get(timeout=20)
    child.join(timeout=20)
    assert child.exitcode == 0 and result['pid'] != parent_pid
    assert result['module_name'] == '__mp_main__' and result['startup_calls'] == result['receipt_writes'] == 0
    queue.close()
    queue.join_thread()
    print(json.dumps({'status': 'CPU_SPAWN_STUB_PASS', 'start_method': 'spawn', 'parent_pid': parent_pid, 'child': result, 'synthetic_constructor_call_pids': calls, 'GPU_imports': 0, 'receipt_writes': 0}), flush=True)
    return 0


def main():
    import argparse
    import datetime
    import hashlib
    import json
    import math
    import pathlib
    import sys
    import time
    import traceback
    import os
    if '--synthetic-stub' in sys.argv:
        return synthetic_check()
    parser = argparse.ArgumentParser()
    parser.add_argument('--offload', type=int, required=True)
    parser.add_argument('--context', type=int, required=True)
    parser.add_argument('--attempt', required=True)
    args = parser.parse_args()
    assert args.offload in range(2, 21, 2) and args.context in (17408, 32768)
    directory = pathlib.Path(args.attempt)
    root = pathlib.Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task')
    old = root / 'ctproxy-execution-2026-10-06'
    checkpoint = old / 'checkpoint-v2'
    plan = json.loads((directory.parent / 'plan.json').read_text())
    deadline = datetime.datetime.fromisoformat(plan['evaluation_deadline_utc'])
    now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
    remaining = lambda: (deadline - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
    state = {'label': 'CT-PROXY', 'stage': 'PREPARING', 'runner_pid': os.getpid(), 'started_utc': now(), 'rows': [], 'viability': 'NOT_RUN', 'offload_GiB': args.offload, 'context': args.context, 'task_episodes': 0, 'graders': 0, 'model_load_attempts': 0, 'receipt_files_written': 0, 'coverage_hook': 'REMOVED_ENTIRELY'}
    llm = None
    emit(state)
    try:
        cohort_file = old / 'CT-rendered-cohort.json'
        cohort = json.loads(cohort_file.read_text())
        assert hashlib.sha256(cohort_file.read_bytes()).hexdigest() == plan['cohort_sha256'] and len(cohort['rows']) == 17
        for row in cohort['rows']:
            assert hashlib.sha256(pathlib.Path(row['CT_prefix_file']).read_bytes()).hexdigest() == row['CT_prefix_sha256']
        from vllm import LLM, SamplingParams
        from transformers import AutoTokenizer
        import torch
        config = dict(model=str(checkpoint), tokenizer=str(checkpoint), dtype='bfloat16', tensor_parallel_size=1, max_model_len=args.context, max_num_seqs=1, enforce_eager=True, enable_prefix_caching=False, enable_chunked_prefill=True, max_num_batched_tokens=2048, gpu_memory_utilization=.90, cpu_offload_gb=args.offload, kv_cache_dtype='auto', speculative_config=None, enable_lora=True, max_loras=8, max_lora_rank=128, max_logprobs=-1, logprobs_mode='raw_logprobs', trust_remote_code=False, limit_mm_per_prompt={'image': 0, 'video': 0})
        state.update(config=config, torch_build=torch.__version__, cuda_version=torch.version.cuda, gpu_name=torch.cuda.get_device_name(0), framework_free_total_before_bytes=list(torch.cuda.mem_get_info()), stage='LOAD_STARTED', load_started_utc=now(), model_load_attempts=1)
        emit(state)
        started = time.monotonic()
        llm = LLM(**config)
        state.update(stage='ENGINE_RETURNED', load_seconds=time.monotonic()-started, framework_free_total_after_bytes=list(torch.cuda.mem_get_info()))
        emit(state)
        effective = llm.llm_engine.vllm_config
        assert effective.model_config.max_model_len == args.context
        assert effective.cache_config.gpu_memory_utilization == .90
        assert effective.scheduler_config.max_num_seqs == 1
        assert effective.speculative_config is None and effective.model_config.enforce_eager
        assert effective.scheduler_config.max_num_batched_tokens == 2048 and effective.scheduler_config.enable_chunked_prefill
        assert not effective.cache_config.enable_prefix_caching and effective.cache_config.cache_dtype == 'auto'
        assert effective.speculative_config is None
        assert all(effective.model_config.multimodal_config.get_limit_per_prompt(modality) == 0 for modality in ('image', 'video'))
        state['postprocessed_model_inspection'] = llm.apply_model(inspect_loaded_model)
        tokenizer = AutoTokenizer.from_pretrained(str(checkpoint), local_files_only=True, trust_remote_code=False)
        tokenizer.chat_template = (checkpoint / 'chat_template.jinja').read_text()
        harmless = tokenizer.apply_chat_template([{'role': 'user', 'content': 'Reply with OK.'}], tokenize=True, add_generation_prompt=True, enable_thinking=False)
        sampling_base = dict(temperature=.2, top_p=.95, top_k=64, seed=0)
        start = time.monotonic()
        ready = llm.generate([{'prompt_token_ids': harmless}], SamplingParams(**sampling_base, max_tokens=8), use_tqdm=False)[0].outputs[0]
        assert ready.token_ids
        state.update(stage='READY', readiness={'input_tokens': len(harmless), 'output_tokens': len(ready.token_ids), 'text': ready.text, 'seconds': time.monotonic()-start})
        emit(state)
        control = directory / 'control.json'
        while not control.exists():
            if remaining() <= 0:
                state['stage'] = 'DEADLINE'; emit(state); return 2
            time.sleep(.25)
        action = json.loads(control.read_text())['action']
        if action == 'stop':
            state['stage'] = 'READY_LOAD_ONLY_COMPLETE'; emit(state); return 0
        assert action == 'evaluate'
        sampling = SamplingParams(**sampling_base, max_tokens=1, logprobs=-1, skip_special_tokens=False)
        targets = {'native_delimiter': cohort['delimiter_token_ids'][0], 'backtick_comma': cohort['backtick_comma_token_ids'][0]}
        for row in cohort['rows']:
            state.update(stage='REPLAY_ACTIVE', active_row=row['index']); emit(state)
            start = time.monotonic()
            output = llm.generate([{'prompt_token_ids': row['CT_token_ids']}], sampling, use_tqdm=False)[0].outputs[0]
            probabilities = output.logprobs[0]
            assert len(probabilities) == effective.model_config.hf_config.text_config.vocab_size
            probability_sum = math.fsum(math.exp(p.logprob) for p in probabilities.values())
            assert abs(probability_sum-1) < 1e-3
            ordered = sorted(probabilities.items(), key=lambda pair: pair[1].logprob, reverse=True)
            result = {key: row[key] for key in ('index','case_id','context','role','CT_prefix_sha256','CT_prefix_tokens','original_incoming_sha256','rendered_messages_canonical_sha256','tools_canonical_sha256','raw_partial_sha256','CF_binding')}
            result.update(seconds=time.monotonic()-start, next_token_id=output.token_ids[0], next_token_text=output.text, probability_sum=probability_sum, vocabulary_count=len(probabilities), template_sha256=cohort['template_sha256'], tokenizer_sha256=cohort['tokenizer_sha256'], targets={}, top20=[{'token_id': tid, 'logprob': p.logprob, 'rank': p.rank, 'text': p.decoded_token} for tid,p in ordered[:20]])
            for name, token_id in targets.items():
                p = probabilities[token_id]
                assert math.isfinite(p.logprob)
                result['targets'][name] = {'token_id': token_id, 'logprob': p.logprob, 'probability': math.exp(p.logprob), 'rank': p.rank}
            state['rows'].append(result); emit(state)
        state['stage'] = 'REPLAY_ALL17_PASS'; emit(state)
        def format_neutral(count):
            return tokenizer.apply_chat_template([{'role':'user','content':'Read this neutral filler. '+('neutral '*count)+'Reply with OK.'}], tokenize=True, add_generation_prompt=True, enable_thinking=False)
        low, high = 0, 20000
        while low < high:
            middle = (low+high)//2
            if len(format_neutral(middle)) < 16384: low = middle+1
            else: high = middle
        prefix = format_neutral(low)
        assert len(prefix) == 16384 and args.context >= 17408
        state.update(stage='VIABILITY_ACTIVE', viability={'status':'STARTED','formatted_input_tokens':16384,'requested_output_tokens':1024,'configured_context':args.context,'input_token_ids_sha256':hashlib.sha256(json.dumps(prefix).encode()).hexdigest(),'prefix_cache_enabled':False,'thinking':False,'format':'Complete CT template, neutral filler; no tools or task episode'})
        emit(state)
        start = time.monotonic()
        one = llm.generate([{'prompt_token_ids':prefix}], SamplingParams(**sampling_base,max_tokens=1,min_tokens=1,ignore_eos=True),use_tqdm=False)[0]
        first_seconds = time.monotonic()-start
        assert len(one.outputs[0].token_ids) == 1
        state['viability'].update(prefill_plus_first_token_seconds=first_seconds,prefill_input_tokens_per_second_approx=16384/first_seconds)
        emit(state)
        start = time.monotonic()
        full = llm.generate([{'prompt_token_ids':prefix}],SamplingParams(**sampling_base,max_tokens=1024,min_tokens=1024,ignore_eos=True),use_tqdm=False)[0]
        full_seconds = time.monotonic()-start
        count = len(full.outputs[0].token_ids)
        decode_rate = 1023/(full_seconds-first_seconds) if full_seconds>first_seconds else None
        state['viability'].update(status='PASS' if count==1024 else 'INCOMPLETE',actual_output_tokens=count,total_seconds=full_seconds,end_to_end_output_tokens_per_second=count/full_seconds,decode_1023_tokens_per_second_subtraction_estimate=decode_rate,rate_limitations='Two uncached same-prefix requests. Prefill includes first decode/API overhead; decode by elapsed-time subtraction, not kernel timing.',output_text_sha256=hashlib.sha256(full.outputs[0].text.encode()).hexdigest(),maximum_context='UNMEASURED; readiness context and actual 16k/1k workload only')
        if decode_rate:
            state['episode_estimate']={'turns':40,'thinking_tokens_per_turn':4096,'assumed_answer_tokens_per_turn':1024,'assumed_input_tokens_per_turn':16384,'thinking_only_decode_seconds':163840/decode_rate,'prefill_thinking_and_answer_seconds':40*first_seconds+204800/decode_rate,'exclusions':'Tool time, context growth, sampling differences; no episode run','context_requirement_for_assumed_turn':21504,'context_fits':args.context>=21504}
        assert count == 1024
        state.update(stage='ALL_WORK_COMPLETE',finished_utc=now()); emit(state)
        return 0
    except BaseException as error:
        state.update(stage='LOAD_EXCEPTION' if llm is None else 'RUNTIME_EXCEPTION',error_type=type(error).__name__,error=str(error),traceback=traceback.format_exc(),finished_utc=now())
        emit(state); traceback.print_exc(); return 1
    finally:
        if llm is not None:
            engine = getattr(llm.llm_engine,'engine_core',None)
            if engine is not None and hasattr(engine,'shutdown'): engine.shutdown()


if __name__ == '__main__':
    raise SystemExit(main())
